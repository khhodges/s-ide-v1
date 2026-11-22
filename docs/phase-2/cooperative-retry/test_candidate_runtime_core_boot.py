"""Runtime cold-boot admission and incoming activation through ChurchCore.

The fixture acts as the verified controller: it supplies a stable binding and
keeps actual synchronous banked RAM immutable. Authentication, image reception,
fault recovery and execution of the final CALL are outside this test.
"""
import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.core import ChurchCore
from hardware.hw_types import BootState, FaultType
from hardware.integrity32 import integrity32
from candidate_test_support import module


@pytest.mark.parametrize("case", [
    "relocated_32k", "relocated_64k", "full_128k",
    "bad_namespace_seal", "bad_thread_binding", "bad_home_version",
    "cancel_activation",
])
def test_runtime_core_cold_boot(case):
    memory = module("candidate_memory")
    words = [0] * (memory.ALLOCATION_BYTES // 4)
    extent = {"relocated_64k": 16384, "full_128k": 32768}.get(case, 8192)
    ns_base = 0 if extent == 32768 else 0x1004
    thread_base = 0x18000
    thread_words = 512 if case == "relocated_64k" else 256
    nv, tv, ev = (7, 11, 23) if case == "relocated_64k" else (302, 419, 73)
    slots = 64
    ns_auth = (nv << 21) | (slots * 4 - 1)
    thread_auth = (tv << 21) | (thread_words - 1)
    root = (0x02000001 | nv << 16) | ns_base << 32 | ns_auth << 64
    thread = (0x02000002 | tv << 16) | thread_base << 32 | thread_auth << 64
    n, t = ns_base // 4, thread_base // 4
    words[n:n + 4] = [
        (31 << 27) | ((extent.bit_length() - 14) << 23) | (slots << 10) | 0x100,
        0, 3, 0,
    ]

    def descriptor(slot, base_word, authority):
        offset = n + slot * 4
        words[offset:offset + 4] = [
            base_word, authority, integrity32(base_word, authority), 0]

    descriptor(1, n, ns_auth)
    descriptor(2, t, thread_auth)
    entry_base = 0x1c000
    descriptor(20, entry_base // 4, (ev << 21) | 255)
    caps = thread_words - 12
    words[t] = ((31 << 27) | ((thread_words.bit_length() - 7) << 23) |
                (32 << 10) | 0x20c)
    words[t + 2] = 0x12345678
    words[t + 17] = (0xa << 28) | 0x1000 | (caps - 3)
    egt = 0x4a000014 | ev << 16
    words[t + caps - 2:t + caps + 2] = [
        egt, 0x1000 | (0x7fff << 13) | (caps - 1),
        egt, 0x02000002 | tv << 16,
    ]
    if case == "bad_namespace_seal":
        words[n + 6] ^= 1
    if case == "bad_thread_binding":
        thread ^= 1 << 34
    if case == "bad_home_version":
        words[t + caps + 1] ^= 1 << 16

    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.core = core = ChurchCore(
        runtime_boot=True, memory_bytes=memory.ALLOCATION_BYTES)
    q = mem.inspect
    m.d.comb += [
        q.read.eq(core.dmem_rd_en), q.address.eq(core.dmem_addr),
        core.dmem_rd_valid.eq(q.rvalid & ~q.rerror),
        core.dmem_rd_data.eq(q.rdata),
        core.memory_reject.eq(q.ready & q.error | q.rvalid & q.rerror),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        reads = []

        async def tick():
            assert not ctx.get(core.dmem_wr_en)
            assert not ctx.get(core.ns_wr_en)
            assert not ctx.get(core.clist_wr_en)
            assert not ctx.get(mem.commit)
            if ctx.get(q.read):
                assert ctx.get(q.ready) and not ctx.get(q.error)
                reads.append(ctx.get(q.address))
            await ctx.tick()

        ctx.set(core.runtime_boot_namespace, root)
        ctx.set(core.runtime_boot_thread, thread)
        ctx.set(core.runtime_boot_binding_epoch, 9)
        ctx.set(core.runtime_boot_image_epoch, 9)
        ctx.set(core.runtime_boot_binding_valid, 1)
        # Verified metadata and the legacy boot pulse do not authorize START.
        ctx.set(core.boot_start, 1)
        for _ in range(5):
            await tick()
            assert ctx.get(core.boot_state) == BootState.IDLE
            assert not reads
        ctx.set(core.boot_start, 0)
        ctx.set(core.runtime_boot_start, 1)
        await tick()
        ctx.set(core.runtime_boot_start, 0)
        # Identity inputs are sampled by START, not repeatedly rediscovered.
        ctx.set(core.runtime_boot_namespace, 0)
        ctx.set(core.runtime_boot_thread, 0)
        ctx.set(core.imem_data, 0x27000001)
        ctx.set(core.imem_fetch_address, 4)
        ctx.set(core.imem_from_reset_rom, 1)
        ctx.set(core.imem_valid, 1)
        cancelled = False
        for _ in range(650):
            if case == "cancel_activation" and not cancelled and ctx.get(
                    core.boot_thread_validated) and not ctx.get(core.boot_marker_available):
                ctx.set(core.runtime_boot_image_epoch, 10)
                cancelled = True
            if ctx.get(core.fault_valid) or ctx.get(core.boot_thread_activated):
                break
            await tick()
        else:
            pytest.fail("Runtime core admission/activation timed out")
        assert not ctx.get(core.boot_complete), "final CALL is outside this slice"
        assert reads[:2] == [ns_base, ns_base]
        if case.startswith("bad_") or case == "cancel_activation":
            assert ctx.get(core.fault_valid)
            assert not ctx.get(core.boot_thread_activated)
            if case == "bad_home_version":
                assert ctx.get(core.fault) == FaultType.VERSION
            if case == "cancel_activation":
                assert cancelled
                before = [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
                for _ in range(20):
                    await tick()
                assert before == [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
            return
        assert not ctx.get(core.fault_valid)
        assert ctx.get(core.boot_namespace_admitted)
        assert ctx.get(core.boot_thread_validated)
        assert ctx.get(core.active_thread_owned)
        assert ctx.get(core.imem_addr) == 8
        assert [ctx.get(w) for w in core.debug_cr_words[15]] == [
            0x1a000001 | nv << 16, ns_base, ns_auth]
        assert [ctx.get(w) for w in core.debug_cr_words[12]] == [
            0x02000002 | tv << 16, thread_base, thread_auth]
        assert [ctx.get(w) for w in core.debug_cr_words[5]] == [
            0x32000002 | tv << 16, thread_base + 72,
            (thread_words - 63) | tv << 21]
        assert [ctx.get(w) for w in core.debug_cr_words[0]] == [
            egt, entry_base, (ev << 21) | 255]
        assert ctx.get(core.debug_dr_words[1]) == 0x12345678
        assert ctx.get(core.flags.as_value()) == 0xa
        assert ns_base + 20 * 16 in reads
        assert not ctx.get(core.boot_marker_available)

    sim.add_testbench(bench)
    sim.run()
