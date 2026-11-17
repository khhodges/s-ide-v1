"""Legacy boot must load a real Namespace reference, never location data."""
import pytest
from amaranth.sim import Simulator
from hardware.boot_rom import BOOT_PROGRAM, BOOT_NAMESPACE_ROW, BOOT_NAMESPACE_GT
from hardware.test_boot_rom_no_false_halt import BootRomHarness, _DMEM_INIT


@pytest.mark.parametrize("missing", [False, True])
def test_namespace_authority_before_change(missing):
    memory = list(_DMEM_INIT)
    assert memory[0] == 0  # actual Namespace location, not a GT
    assert BOOT_PROGRAM[0] & 0x7fff == BOOT_NAMESPACE_ROW << 4
    assert memory[256+BOOT_NAMESPACE_ROW] == BOOT_NAMESPACE_GT
    if missing:
        memory[256+BOOT_NAMESPACE_ROW] = 0
    dut = BootRomHarness(memory)
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    async def bench(ctx):
        saw_load = False
        for _ in range(1500):
            if ctx.get(dut.core.retire_valid):
                pc = ctx.get(dut.core.retire_nia)
                if pc == 0:
                    assert not ctx.get(dut.core.retire_fault_valid)
                    saw_load = True
                elif pc == 4:
                    assert saw_load
                    # The retire pulse precedes the LOAD register write edge;
                    # observe the committed root at the following instruction.
                    cap = [ctx.get(word) for word in dut.core.debug_cr_words[15]]
                    if missing:
                        assert cap == [0, 0, 0]
                    else:
                        assert cap == [BOOT_NAMESPACE_GT, 0, memory[1]]
                    assert bool(ctx.get(dut.core.retire_fault_valid)) == missing
                    return
            await ctx.tick()
        pytest.fail("legacy boot did not reach CHANGE")
    sim.add_testbench(bench)
    sim.run()
