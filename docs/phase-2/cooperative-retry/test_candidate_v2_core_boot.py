"""V2 cold bootstrap through real ChurchCore and synchronous banked RAM.

The fixture supplies an already-verified image binding and a trusted reset-ROM
marker. No core register write or activation acknowledgement is injected.
The final CALL, upload, ordinary execution lookups and fault recovery are not
claimed by these bootstrap-only checks.
"""
import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.core import ChurchCore
from hardware.hw_types import BootState, FaultType
from candidate_test_support import module, v2_boot_image


@pytest.mark.parametrize("case", [
    "valid_256", "valid_512", "bad_namespace_header", "bad_namespace_seal",
    "bad_thread_binding", "bad_thread_seal", "bad_home_version", "outform_home",
    "cancel_activation",
])
def test_v2_runtime_core_bootstrap(case):
    fixture = v2_boot_image(
        thread_words=512 if case == "valid_512" else 256,
        root_version=301, thread_version=419)
    words = list(fixture["words"])
    root, thread = fixture["root"], fixture["thread"]
    t = fixture["thread_base"] // 4
    count = fixture["thread_words"]
    caps = count - 12
    # A real prepared root frame and CR0 home, using the current V2 slot map.
    entry_gt = 0x4a000006
    words[t + 2] = 0x12345678
    words[t + 17] = 0xa0001000 | (caps - 3)
    words[t + caps - 2:t + caps + 5] = [
        entry_gt, 0x1000 | (0x7fff << 13) | (caps - 1),
        entry_gt, fixture["thread_gt"], root & 0xffffffff,
        0x06001234, 0x000abcde,
    ]
    if case == "bad_namespace_header":
        words[1] ^= 1
    if case == "bad_namespace_seal":
        words[fixture["root_descriptor"] // 4 + 2] ^= 1
    if case == "bad_thread_binding":
        thread ^= 1 << 34
    if case == "bad_thread_seal":
        words[fixture["thread_descriptor"] // 4 + 2] ^= 1
    if case == "bad_home_version":
        words[t + caps + 1] ^= 1 << 16
    if case == "outform_home":
        words[t + caps + 1] = 0x04000001

    memory = module("candidate_memory")
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.core = core = ChurchCore(
        runtime_boot=True, runtime_namespace_v2=True,
        memory_bytes=memory.ALLOCATION_BYTES)
    q = mem.inspect
    m.d.comb += [
        q.read.eq(core.dmem_rd_en), q.address.eq(core.dmem_addr),
        core.dmem_rd_valid.eq(q.rvalid & ~q.rerror),
        core.dmem_rd_data.eq(q.rdata),
        core.memory_reject.eq((q.ready & q.error) | (q.rvalid & q.rerror)),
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
        # Approval/binding alone is not START, nor is the old boot pulse.
        ctx.set(core.boot_start, 1)
        for _ in range(5):
            await tick()
            assert ctx.get(core.boot_state) == BootState.IDLE
            assert not reads
        ctx.set(core.boot_start, 0)
        ctx.set(core.runtime_boot_start, 1)
        await tick()
        ctx.set(core.runtime_boot_start, 0)
        ctx.set(core.runtime_boot_namespace, 0)
        ctx.set(core.runtime_boot_thread, 0)
        ctx.set(core.imem_data, 0x27000001)
        ctx.set(core.imem_fetch_address, 4)
        ctx.set(core.imem_from_reset_rom, 1)
        ctx.set(core.imem_valid, 1)
        cancelled = False
        for _ in range(900):
            if (case == "cancel_activation" and not cancelled and
                    ctx.get(core.boot_thread_validated)):
                ctx.set(core.runtime_boot_image_epoch, 10)
                cancelled = True
            if ctx.get(core.fault_valid) or ctx.get(core.boot_thread_activated):
                break
            await tick()
        else:
            pytest.fail("Namespace V2 core bootstrap timed out")
        assert not ctx.get(core.boot_complete), "final CALL is outside this slice"
        assert reads[:2] == [0, 0]
        expected_faults = {
            "bad_namespace_header": FaultType.BOUNDS,
            "bad_namespace_seal": FaultType.SEAL,
            "bad_thread_binding": FaultType.THREAD_CONTEXT,
            "bad_thread_seal": FaultType.SEAL,
            "bad_home_version": FaultType.VERSION,
            "outform_home": FaultType.OUTFORM_UNAUTH,
            "cancel_activation": FaultType.THREAD_CONTEXT,
        }
        if case in expected_faults:
            assert ctx.get(core.fault_valid)
            assert ctx.get(core.fault) == expected_faults[case]
            assert not ctx.get(core.boot_thread_activated)
            if case in ("bad_home_version", "outform_home"):
                # Buffered restoration must not publish a partial CR bank.
                assert all(ctx.get(w) == 0 for cr in core.debug_cr_words[:12] for w in cr)
            if case == "cancel_activation":
                assert cancelled
                before = [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
                for _ in range(10):
                    await tick()
                assert before == [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
            return
        assert not ctx.get(core.fault_valid)
        assert ctx.get(core.boot_namespace_admitted)
        assert ctx.get(core.boot_thread_validated)
        assert ctx.get(core.active_thread_owned)
        assert ctx.get(core.active_thread_slot) == 1
        assert ctx.get(core.active_thread_base) == fixture["thread_base"]
        assert ctx.get(core.imem_addr) == 8

        def cr(row):
            return [ctx.get(w) for w in core.debug_cr_words[row]]

        assert cr(15) == [0x1a000000 | (301 << 16), 0, root >> 64]
        assert cr(12) == [fixture["thread_gt"], fixture["thread_base"], thread >> 64]
        assert cr(5) == [
            0x32000001 | (419 << 16), fixture["thread_base"] + 72,
            (count - 47) | (419 << 21),
        ]
        assert cr(0) == [entry_gt, 512 * 4, 31]
        assert cr(1) == [fixture["thread_gt"], fixture["thread_base"], thread >> 64]
        assert cr(2) == [root & 0xffffffff, 0, root >> 64]
        assert cr(3) == [0x06001234, 0, 0]
        assert cr(4) == [0, 0, 0], "NULL must discard payload and cached authority"
        assert ctx.get(core.debug_dr_words[1]) == 0x12345678
        assert ctx.get(core.flags.as_value()) == 0xa
        assert fixture["root_descriptor"] in reads
        assert fixture["thread_descriptor"] in reads
        assert memory.ALLOCATION_BYTES - 7 * 16 in reads
        assert not ctx.get(core.boot_marker_available)

    sim.add_testbench(bench)
    sim.run()


def test_v2_mode_cannot_silently_enable_unadapted_fault_recovery():
    with pytest.raises(ValueError, match="cold bootstrap only"):
        ChurchCore(runtime_boot=True, runtime_namespace_v2=True,
                   runtime_fault_recovery=True)
