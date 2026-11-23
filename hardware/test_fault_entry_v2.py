"""V2 recovery checks with synchronous RAM; activation is acknowledged here.

The native CHANGE/continuation proof is in test_candidate_runtime_core_fault.
This fixture provides trusted metadata directly, not an image authorization.
"""
import struct

import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.fault_entry import FaultEntry
from hardware.genesis_runtime import runtime_module
from hardware.integrity32 import integrity32
from hardware.test_genesis_runtime_image import image
from shared.genesis_image import image_metadata


@pytest.mark.parametrize("case", [
    "low", "high", "corrupt_descriptor", "wrong_identity", "boot_overlap",
    "header_overlap", "table_overlap", "epoch_loss", "denied_write", "bad_extent",
])
@pytest.mark.parametrize("ns_base,ns_words", [(0, 32768), (0, 8192), (32768, 8192)])
def test_v2_fault_entry_uses_tail_descriptors_and_preserves_continuation(case, ns_base, ns_words):
    raw = image(thread_words=512 if case == "high" else 256,
                namespace_base=ns_base, namespace_words=ns_words)
    words = list(struct.unpack("<32768I", raw))
    end = ns_base // 4 + ns_words
    count = 512 if case == "high" else 256
    base = (ns_base + ns_words * 2 if case in ("high", "header_overlap")
            else ns_base + 64)
    if base != ns_base + 64:
        start = ns_base // 4 + 16
        words[base // 4:base // 4 + count] = words[start:start + count]
        words[end - 8] = base // 4
        words[end - 6] = integrity32(words[end - 8], words[end - 7])
    prepared = image_metadata(struct.pack("<32768I", *words), namespace_base=ns_base)
    root = int(prepared["boot_namespace"], 16)
    target = prepared["boot_thread_gt"] | base << 32 | words[end - 7] << 64
    binding_words = [*words[end - 4:end], *words[end - 8:end - 4], words[base // 4]]
    source, source_count, source_gt = 0x12000, 256, 0x020b0004
    source_caps = source_count - 12
    caps = count - 12
    words[source // 4] = 31 << 27 | 2 << 23 | 32 << 10 | 0x20c
    words[source // 4 + 17] = 0x1000 | (source_caps - 3)
    original = tuple(words)
    # Post-admission corruption, never endorsed as a normal memory writer.
    if case == "corrupt_descriptor":
        words[end - 2] ^= 1

    m = Module()
    memory = runtime_module("candidate_memory")
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.recovery = ctl = FaultEntry(
        runtime_binding=True, memory_bytes=131072, namespace_v2=True)
    p = mem.data
    m.d.comb += [
        mem.cpu_enabled.eq(1), p.read.eq(ctl.read_en), p.write.eq(ctl.write_en),
        p.address.eq(ctl.address), p.wdata.eq(ctl.write_data),
        ctl.read_data.eq(p.rdata), ctl.read_valid.eq(p.rvalid & ~p.rerror),
        ctl.evidence_captured.eq(ctl.evidence_ready),
    ]
    # Denial removes the physical store as well as its acknowledgement.
    denied = case == "denied_write"
    if denied:
        m.d.comb += [p.write.eq(0), ctl.write_granted.eq(0)]
    else:
        m.d.comb += ctl.write_granted.eq(
            p.write & p.ready & ~p.error & mem.commit & (mem.commit_source == 2))
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        commits, reads = [], []
        ctx.set(ctl.binding_valid, 1)
        ctx.set(ctl.binding_namespace, root)
        ctx.set(ctl.binding_thread, target ^ (1 if case == "wrong_identity" else 0))
        ctx.set(ctl.binding_thread_words, count)
        ctx.set(ctl.binding_namespace_extent_words, ns_words + (case == "bad_extent"))
        ctx.set(ctl.binding_epoch, 9)
        ctx.set(ctl.image_epoch, 9)
        for signal, value in zip(ctl.binding_words, binding_words):
            ctx.set(signal, value)
        source_base = {
            "boot_overlap": base, "header_overlap": ns_base,
            "table_overlap": end * 4 - 4096,
        }.get(case, source)
        ctx.set(ctl.thread, source_gt | source_base << 32 | (
            11 << 21 | (source_count - 1)) << 64)
        ctx.set(ctl.namespace, root)
        ctx.set(ctl.safe, 1)
        ctx.set(ctl.owned, 1)
        ctx.set(ctl.code_gt, 0x4a090015)
        ctx.set(ctl.code_base, 0x1c000)
        ctx.set(ctl.fault_address, 0x1c004)
        ctx.set(ctl.fault_instruction, 0xf7000000)
        ctx.set(ctl.fault_code, 7)
        ctx.set(ctl.start, 1)
        await ctx.tick()
        ctx.set(ctl.start, 0)
        # Accepted metadata must not follow later changes of its data inputs.
        ctx.set(ctl.binding_namespace, 0)
        ctx.set(ctl.binding_thread, 0)
        ctx.set(ctl.binding_namespace_extent_words, 0)
        for signal in ctl.binding_words:
            ctx.set(signal, 0)
        for _ in range(260):
            if ctx.get(ctl.read_en) and not commits:
                reads.append(ctx.get(ctl.address))
            if case == "epoch_loss" and ctx.get(ctl.write_en):
                ctx.set(ctl.image_epoch, 10)
                assert not ctx.get(ctl.write_en)
            if ctx.get(mem.commit):
                address = ctx.get(mem.commit_address)
                assert (base <= address < base + count * 4 or
                        source <= address < source + source_count * 4)
                commits.append((address, ctx.get(mem.commit_data)))
            if ctx.get(ctl.activate):
                ctx.set(ctl.activated, 1)  # Controller-only handshake fixture.
            if ctx.get(ctl.done) or ctx.get(ctl.catastrophic):
                break
            await ctx.tick()
        else:
            pytest.fail("V2 fault-entry controller timed out")
        success = case in ("low", "high")
        assert bool(ctx.get(ctl.done)) == success
        assert bool(ctx.get(ctl.catastrophic)) != success
        if success:
            assert reads[:9] == [
                *range(end * 4 - 16, end * 4, 4),
                *range(end * 4 - 32, end * 4 - 16, 4), base]
            assert commits[0] == (base + (caps + 1) * 4, source_gt)
            assert commits[1] == (base + (caps + 2) * 4, root & 0xffffffff)
            assert ctx.get(ctl.bound_namespace) == root
            assert ctx.get(ctl.bound_thread) == target
        else:
            assert not commits
            await ctx.tick()
            ctx.set(ctl.image_epoch, 9)
            for _ in range(4):
                assert ctx.get(ctl.catastrophic)
                assert not ctx.get(ctl.read_en) and not ctx.get(ctl.write_en)
                assert not ctx.get(ctl.activate) and not ctx.get(ctl.done)
                await ctx.tick()
        # Inspect actual RAM rather than inferring preservation from read logs.
        changed = dict(commits)
        for address in [base + 68, *range(base + (caps - 2) * 4,
                                        base + (caps + 1) * 4, 4),
                        *range(end * 4 - 32, end * 4, 4)]:
            ctx.set(mem.inspect.read, 1)
            ctx.set(mem.inspect.address, address)
            await ctx.tick()
            assert ctx.get(mem.inspect.rvalid) and not ctx.get(mem.inspect.rerror)
            expected = original[address // 4]
            if case == "corrupt_descriptor" and address == end * 4 - 8:
                expected ^= 1
            assert address not in changed
            assert ctx.get(mem.inspect.rdata) == expected

    sim.add_testbench(bench)
    sim.run()
