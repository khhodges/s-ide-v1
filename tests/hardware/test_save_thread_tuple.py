"""CR5.M may save into one canonical, current-Thread reserved word only."""
import pytest
from amaranth.sim import Simulator
from hardware.save import ChurchSave
from hardware.hw_types import make_gt, GT_TYPE_INFORM, FaultType
from hardware.integrity32 import integrity32


@pytest.mark.parametrize("case", ["ok", "no_m", "other_cr", "other_word",
    "wrong_thread", "bad_base", "bad_limit", "bad_header", "bad_seal",
    "stale", "far", "null_value"])
def test_tuple_save(case):
    dut = ChurchSave()
    seq = 7
    token = make_gt(GT_TYPE_INFORM, 3, 2, seq, 0)
    authority = 255 | (seq << 21)
    memory = {32: 0x1000, 36: authority, 40: integrity32(0x1000, authority),
              0x1000: 0xf900820c}
    source = 0 if case == "null_value" else 0x8409002a
    base, limit = 0x1048, 193
    if case == "bad_base": base += 4
    if case == "bad_limit": limit += 1
    if case == "bad_header": memory[0x1000] = 0xf8000001
    if case == "bad_seal": memory[40] ^= 1
    if case == "far":
        memory[36] |= 1 << 31  # F is excluded from integrity
    if case == "stale": token ^= 1 << 16
    destination = token | (base << 32) | ((limit | (seq << 21)) << 64)
    thread = make_gt(GT_TYPE_INFORM, 0, 3 if case == "wrong_thread" else 2, seq, 0)
    thread |= 0x1000 << 32 | authority << 64
    expected = {
        "no_m": FaultType.IMMUTABLE_SELF_CAP,
        "other_cr": FaultType.IMMUTABLE_SELF_CAP,
        "other_word": FaultType.BOUNDS, "wrong_thread": FaultType.BOUNDS,
        "bad_base": FaultType.BOUNDS, "bad_limit": FaultType.BOUNDS,
        "bad_header": FaultType.BOUNDS, "bad_seal": FaultType.SEAL,
        "stale": FaultType.VERSION, "far": FaultType.F_BIT,
    }.get(case)
    async def bench(ctx):
        ctx.set(dut.cr_src, 7 if case == "other_cr" else 5)
        ctx.set(dut.cr_dst, 1)
        ctx.set(dut.index, 1 if case == "other_word" else 0)
        ctx.set(dut.destination_m, case != "no_m")
        ctx.set(dut.cr12_thread.as_value(), thread)
        ctx.set(dut.cr15_namespace.as_value(), 255 << 64)
        ctx.set(dut.save_start, 1)
        await ctx.tick()
        ctx.set(dut.save_start, 0)
        ctx.set(dut.destination_m, 0)
        ctx.set(dut.cr12_thread.as_value(), 0)  # must use accepted context
        writes = []
        for _ in range(200):
            ctx.set(dut.cr_rd_data.as_value(),
                    source if ctx.get(dut.cr_rd_addr) == 1 else destination)
            rd = ctx.get(dut.mem_rd_en)
            ctx.set(dut.mem_rd_valid, rd)
            ctx.set(dut.mem_rd_data, memory.get(ctx.get(dut.mem_rd_addr), 0))
            wr = ctx.get(dut.mem_wr_en)
            ctx.set(dut.mem_wr_done, wr)
            if wr: writes.append((ctx.get(dut.mem_wr_addr), ctx.get(dut.mem_wr_data)))
            if ctx.get(dut.save_fault):
                assert ctx.get(dut.fault_type) == expected
                assert not writes
                return
            if ctx.get(dut.save_complete):
                assert expected is None
                assert writes == [(0x1048, source & 0x7fffffff)]
                return
            await ctx.tick()
        pytest.fail("tuple SAVE timed out")
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
