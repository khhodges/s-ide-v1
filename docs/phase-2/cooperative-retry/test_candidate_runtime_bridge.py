"""Runtime bridge, checked RAM and native retained-continuation recovery.

Verification/custody preconditions are fixture-supplied. The rejection case
models one request-local backend read error, suppressing that RAM operation
and returning an error response, never successful zero data. No native PC,
activation completion, fault code or architectural register is injected.
"""
from types import SimpleNamespace

import pytest
from amaranth import Module, Mux, Signal
from amaranth.sim import Simulator

from hardware.boot_rom import encode_turing
from hardware.hw_types import BootState, FaultType, TuringOpcode
from hardware.integrity32 import integrity32
from candidate_test_support import module
from test_candidate_runtime_core_boot import _runtime_core_image


@pytest.mark.parametrize("case", ["relocated_32k", "full_128k", "rejected_read"])
def test_runtime_bridge_start_and_recovery(case):
    memory = module("candidate_memory")
    (words, root, thread, ns_base, boot_base, boot_words,
     nv, tv, ev, ns_auth, thread_auth, entry_base, egt) = _runtime_core_image(case)
    source_base, source_code, source_words = 0x14000, 0x1d000, 256
    sv, cv, dv = 37, 91, 55
    source_gt, source_egt = 0x02000004 | sv << 16, 0x4a000015 | cv << 16
    source_auth = sv << 21 | (source_words - 1)
    data_base, data_gt = 0x12000, 0x12000007 | dv << 16
    caps, source_caps = boot_words - 12, source_words - 12

    def descriptor(slot, base, authority):
        i = ns_base // 4 + slot * 4
        words[i:i + 4] = [base // 4, authority, integrity32(base // 4, authority), 0]

    descriptor(4, source_base, source_auth)
    descriptor(21, source_code, cv << 21 | 255)
    descriptor(7, data_base, dv << 21 | 63)
    body = encode_turing(TuringOpcode.IADD, dr_dst=7, dr_src=0, imm=91)
    words[entry_base // 4:entry_base // 4 + 6] = [
        (31 << 27) | (2 << 23) | (5 << 10) | 2, 2,
        0x070b0010, 0x27008000, body,
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    words[entry_base // 4 + 254:entry_base // 4 + 256] = [egt, source_gt]
    s = source_base // 4
    words[s] = (31 << 27) | (2 << 23) | (32 << 10) | 0x20c
    words[s + 17] = 0x1000 | (source_caps - 3)
    words[s + source_caps - 2:s + source_caps + 1] = [
        source_egt, 0x1000 | (source_caps - 1), source_egt]
    source_instruction = (
        encode_turing(TuringOpcode.DREAD, dr_dst=9, dr_src=3)
        if case == "rejected_read" else 0xf7000000)
    if case == "rejected_read":
        words[s + source_caps + 3] = data_gt
    words[source_code // 4:source_code // 4 + 2] = [
        (31 << 27) | (2 << 23) | (1 << 10) | 1, source_instruction]
    words[source_code // 4 + 255] = source_egt
    words[data_base // 4] = 0x89abcdef
    original = tuple(words)

    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = module("candidate_boot_metadata").CandidateBootMetadata()
    # Preserve the real fabric except for one explicitly rejected data beat.
    data = memory.Port("rejection_fixture")
    fabric = SimpleNamespace(
        ns=mem.ns, clist=mem.clist, data=data, fetch=mem.fetch,
        cpu_enabled=mem.cpu_enabled, maintenance=mem.maintenance,
        commit=mem.commit, commit_source=mem.commit_source)
    m.submodules.bridge = bridge = module("candidate_core").CandidateCoreBridge(
        fabric, runtime_metadata=metadata)
    core = bridge.core
    reject, rejected_response = Signal(), Signal()
    m.d.comb += reject.eq(
        (case == "rejected_read") & data.read & (data.address == data_base) &
        ~core.fault_entry_active)
    m.d.sync += rejected_response.eq(reject)
    p = mem.data
    m.d.comb += [
        p.address.eq(data.address), p.wdata.eq(data.wdata),
        p.read.eq(data.read & ~reject), p.write.eq(data.write & ~reject),
        data.ready.eq(Mux(reject, 1, p.ready)),
        data.error.eq(reject | p.error),
        data.rvalid.eq(rejected_response | p.rvalid),
        data.rerror.eq(rejected_response | p.rerror),
        data.rdata.eq(Mux(rejected_response, 0, p.rdata)),
        mem.cpu_enabled.eq(~bridge.held), mem.maintenance.eq(bridge.held),
    ]
    inspect_read, inspect_address = Signal(), Signal(32)
    inspect_owner = Signal()
    q, mp = mem.inspect, metadata.mem
    m.d.comb += [
        q.read.eq(Mux(inspect_owner, inspect_read, mp.read)),
        q.address.eq(Mux(inspect_owner, inspect_address, mp.address)),
        mp.ready.eq(q.ready & ~inspect_owner), mp.error.eq(q.error & ~inspect_owner),
        mp.rvalid.eq(q.rvalid & ~inspect_owner), mp.rerror.eq(q.rerror & ~inspect_owner),
        mp.rdata.eq(q.rdata),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        commits, retired, rejects = [], [], []
        fault_seen, recovery_done = False, False
        start_index, source_namespace = None, None
        frame_addresses, frozen_words = (), {}
        expected_fault = FaultType.BOUNDS if case == "rejected_read" else FaultType.INVALID_OP

        async def tick():
            assert not ctx.get(bridge.protocol_error)
            assert not ctx.get(bridge.unsupported_mmio)
            assert not ctx.get(core.ns_wr_en) and not ctx.get(core.clist_wr_en)
            if ctx.get(reject):
                assert ctx.get(core.imem_addr) == source_code + 4
                assert ctx.get(core.active_thread_slot) == 4
                assert ctx.get(data.ready) and ctx.get(data.error)
                assert not ctx.get(p.read) and not ctx.get(p.write)
                assert ctx.get(core.memory_reject)
                rejects.append(ctx.get(data.address))
            if ctx.get(mem.commit):
                assert ctx.get(mem.commit_source) == 2
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                if address == ns_base + 4 * 16 + 4:
                    assert not fault_seen and value == source_auth
                else:
                    assert (boot_base <= address < boot_base + boot_words * 4 or
                            source_base <= address < source_base + source_words * 4)
                commits.append((address, value))
            if fault_seen:
                assert ctx.get(core.boot_state) == BootState.COMPLETE
                assert not ctx.get(core.boot_marker_available)
            await ctx.tick()

        # START while reset-held is ineffective, even with valid metadata.
        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_verified, 1)
        ctx.set(metadata.image_epoch, 9)
        ctx.set(metadata.namespace, root)
        ctx.set(metadata.thread_gt, thread & 0xffffffff)
        ctx.set(metadata.start, 1)
        await tick()
        ctx.set(metadata.start, 0)
        for _ in range(100):
            if ctx.get(metadata.done):
                break
            await tick()
        else:
            pytest.fail("Runtime bridge metadata timed out")
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        ctx.set(bridge.start, 1)
        for _ in range(3):
            await tick()
            assert ctx.get(core.boot_state) == BootState.IDLE
            assert not ctx.get(core.retire_valid) and not commits
        ctx.set(bridge.start, 0)
        ctx.set(bridge.held, 0)
        ctx.set(metadata.held, 0)
        for _ in range(5):
            await tick()
            assert ctx.get(core.boot_state) == BootState.IDLE
            assert not ctx.get(core.retire_valid) and not commits
            assert not ctx.get(mem.data.read) and not ctx.get(mem.data.write)
        ctx.set(bridge.start, 1)
        await tick()
        ctx.set(bridge.start, 0)

        for cycle in range(6000):
            assert not ctx.get(core.fault_catastrophic), (
                case, cycle, ctx.get(core.nia), retired, commits[-5:])
            if ctx.get(core.retire_valid):
                pc = ctx.get(core.retire_nia)
                if ctx.get(core.retire_fault_valid):
                    assert not fault_seen, (case, cycle, pc, ctx.get(core.fault), retired)
                    assert pc == source_code + 4
                    assert ctx.get(core.fault) == expected_fault
                    assert ctx.get(core.active_thread_base) == source_base
                    assert ctx.get(core.debug_cr_words[12][0]) == source_gt
                    source_namespace = ctx.get(core.debug_cr_words[15][0])
                    fault_seen, start_index = True, len(commits)
                    frozen_words = dict(commits)
                    sto = frozen_words[boot_base + 68] & 0xfff
                    frame_addresses = (
                        boot_base + (sto + 1) * 4, boot_base + (sto + 2) * 4,
                        boot_base + caps * 4)
                    assert (frozen_words[frame_addresses[1]] >> 13) & 0x7fff == 3
                else:
                    assert pc != source_code + 4, "Rejected read retired as success"
                    retired.append(pc)
                    if pc == entry_base + 16:
                        assert fault_seen and recovery_done
                        assert retired.count(entry_base + 8) == 1
                        assert retired.count(entry_base + 12) == 1
                        assert ctx.get(core.active_thread_base) == boot_base
                        assert ctx.get(core.debug_cr_words[12][0]) == thread & 0xffffffff
                        assert ctx.get(core.debug_dr_words[1]) == expected_fault
                        assert ctx.get(core.debug_dr_words[2]) == source_code + 4
                        assert ctx.get(core.debug_dr_words[3]) == 1
                        assert ctx.get(core.debug_dr_words[4]) == source_instruction
                        assert ctx.get(core.debug_dr_words[5]) == 0
                        assert ctx.get(core.debug_cr_words[1][0]) == source_gt
                        assert ctx.get(core.debug_cr_words[2][0]) == source_namespace
                        await tick()
                        assert ctx.get(core.debug_dr_words[7]) == 91
                        break
            if ctx.get(core.fault_entry_done):
                assert fault_seen and ctx.get(core.imem_addr) == entry_base + 16
                recovery_done = True
            await tick()
        else:
            pytest.fail(("Runtime bridge recovery timed out", case, retired,
                         ctx.get(core.nia), ctx.get(core.fault)))
        assert rejects == ([data_base] if case == "rejected_read" else [])
        recovery = commits[start_index:]
        assert recovery[:2] == [
            (boot_base + (caps + 1) * 4, source_gt),
            (boot_base + (caps + 2) * 4, source_namespace)]
        assert not any(address in frame_addresses for address, _ in recovery)
        assert any(source_base <= address < source_base + source_words * 4
                   for address, _ in recovery)
        expected = dict(commits)
        locations = set(frame_addresses)
        locations.update(range(ns_base + 4 * 16, ns_base + 5 * 16, 4))
        locations.update(address for address, _ in recovery)
        locations.add(data_base)
        ctx.set(inspect_owner, 1)
        for address in sorted(locations):
            ctx.set(inspect_read, 1)
            ctx.set(inspect_address, address)
            await tick()
            assert ctx.get(q.rvalid) and not ctx.get(q.rerror)
            assert ctx.get(q.rdata) == expected.get(address, original[address // 4])
            if address in frame_addresses:
                assert ctx.get(q.rdata) == frozen_words.get(address, original[address // 4])
        ctx.set(inspect_read, 0)

    sim.add_testbench(bench)
    sim.run()
