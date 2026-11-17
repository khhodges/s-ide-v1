"""Execute SR's scratch SAVE/readback pattern through a guarded full core.

Only disposable reset-admitted bytes; no debug register installation or live
artifacts. This qualifies the instruction path, not the whole SR API.
"""
from amaranth.sim import Simulator
from hardware.core import ChurchCore
from hardware.integrity32 import integrity32
from hardware.test_phase2_guarded_llr import guarded_fixture, GUARD


def test_guarded_core_sr_cr11_scratch_save_and_readback():
    mem = guarded_fixture()
    # Full source object at 0x5000; both S and RW imports name that object,
    # rather than fabricating different descriptor bases for its c-list.
    authority = 63 | (5 << 21)
    mem.update({112: 0x1400, 116: authority, 120: integrity32(0x1400, authority), 124: 0})
    mem[0x5000] = 0xf8000003
    mem[0x50f8] = 0xdeadbeef
    mem[0x2000] = 0xf8001803
    mem[0x2000 + 61 * 4] = 0x4a490003
    mem[0x2000 + 62 * 4] = 0x2a050007  # S, B=0, nonzero version
    mem[0x2000 + 63 * 4] = 0x32050007  # RW, same identity/version
    # LOAD CR11,CR6,1; SAVE CR1,CR11,1; LOAD CR11,CR6,2;
    # DREAD DR2,CR11,62; BRANCH -1. First dispatch word remains 2.
    words = [0x075b0010, 0x0f0d8010, 0x075b0020, 0x871583e0, 0xbf040001]
    for i, word in enumerate(words):
        mem[0x2008 + i * 4] = word
    core = ChurchCore(expected_boot_guard=GUARD)
    sim = Simulator(core)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(core.defer_fault_reset, 1)
        ctx.set(core.boot_start, 1)
        expected = None
        saved = []
        for cycle in range(6000):
            pc = ctx.get(core.imem_addr)
            ctx.set(core.imem_fetch_address, pc)
            ctx.set(core.imem_from_reset_rom, pc < 12)
            ctx.set(core.imem_data, {4: 0x27000001, 8: 0x17000001}.get(pc, mem.get(pc, 0)))
            ctx.set(core.imem_valid, 1)
            assert not ctx.get(core.fault_valid), (cycle, hex(pc), ctx.get(core.fault))
            if ctx.get(core.retire_valid):
                instruction = ctx.get(core.retire_instr)
                if instruction == words[1]:
                    expected = ctx.get(core.debug_cr_words[1][0]) & 0x7fffffff
                if instruction == words[-1]:
                    assert expected is not None
                    assert saved == [expected]
                    assert ctx.get(core.debug_dr_words[2]) == expected
                    assert mem[0x50f4] == 0  # protected SELF unchanged
                    return
            address = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) else None
            data = mem.get(address, 0)
            if ctx.get(core.dmem_wr_en):
                a, v = ctx.get(core.dmem_addr), ctx.get(core.dmem_wr_data)
                mem[a] = v
                if a == 0x50f8:
                    saved.append(v)
            await ctx.tick()
            ctx.set(core.boot_start, 0)
            ctx.set(core.dmem_rd_valid, address is not None)
            ctx.set(core.dmem_rd_data, data)
        raise AssertionError("guarded SR scratch sequence did not complete")

    # Explicit zero SELF sentinel; this fixture does not CALL the data object.
    mem[0x50f4] = 0
    sim.add_testbench(bench)
    sim.run()
