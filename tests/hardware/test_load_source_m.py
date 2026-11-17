"""Ordinary source M is a bounded reference read, never boot elevation."""
import pytest
from amaranth.sim import Simulator
from hardware.mload import ChurchMLoad
from hardware.load import ChurchLoad
from hardware.hw_types import make_gt, GT_TYPE_INFORM, GT_TYPE_OUTFORM, FaultType
from hardware.integrity32 import integrity32


@pytest.mark.parametrize("source", [1, 5, 11])
@pytest.mark.parametrize("destination", [1, 8, 10])
@pytest.mark.parametrize("case", [
    "inform", "outform", "null", "no_m", "null_source", "bounds",
    "source_seal", "source_version", "target_seal", "target_version", "malformed",
])
def test_source_m_reference_read(source, destination, case):
    dut = ChurchMLoad(enable_seal_check=True)
    src_gt = make_gt(GT_TYPE_INFORM, 3, 2, 7, 0)
    target = make_gt(GT_TYPE_INFORM, 3, 3, 9, 1)
    source_authority, target_authority = 3 | (7 << 21), 7 | (9 << 21)
    memory = {
        32: 0x1000, 36: source_authority,
        40: integrity32(0x1000, source_authority), 44: 0,
        48: 0x2000, 52: target_authority,
        56: integrity32(0x2000, target_authority), 60: 0,
    }
    expected = {
        "no_m": FaultType.PERM_L, "null_source": FaultType.NULL_CAP,
        "bounds": FaultType.BOUNDS, "source_seal": FaultType.SEAL,
        "source_version": FaultType.VERSION, "target_seal": FaultType.SEAL,
        "target_version": FaultType.VERSION,
        "malformed": FaultType.DOMAIN_PURITY,
    }.get(case)
    if case == "outform":
        target = make_gt(GT_TYPE_OUTFORM, 3, 42, 9, 1)
    if case == "malformed":
        target = 0x5c09002a  # Church E|L, invalid mixed executable domain
    if case == "null":
        target = 0
    if case == "source_seal":
        memory[40] ^= 1
    if case == "target_seal":
        memory[56] ^= 1
    if case == "source_version":
        src_gt ^= 1 << 16
    if case == "target_version":
        target ^= 1 << 16
    memory[0x1008] = target

    async def bench(ctx):
        ctx.set(dut.sub_cr_src, source)
        ctx.set(dut.sub_cr_dst, destination)
        ctx.set(dut.sub_index, 4 if case == "bounds" else 2)
        ctx.set(dut.sub_source_m, case != "no_m")
        ctx.set(dut.cr_rd_data.as_value(), (
            0 if case == "null_source" else
            src_gt | (0x1000 << 32) | (source_authority << 64)))
        ctx.set(dut.cr15_namespace.as_value(), 255 << 64)
        ctx.set(dut.sub_start, 1)
        await ctx.tick()
        ctx.set(dut.sub_start, 0)
        ctx.set(dut.sub_source_m, case == "no_m")  # accepted, not live
        pending = None
        writes = []
        homes = []
        for _ in range(200):
            ctx.set(dut.mem_rd_valid, pending is not None)
            ctx.set(dut.mem_rd_data, memory.get(pending, 0))
            await ctx.delay(1e-9)
            pending = ctx.get(dut.mem_addr) if ctx.get(dut.mem_rd_en) else None
            assert not ctx.get(dut.outform_start_out)
            if ctx.get(dut.mem_wr_en):
                writes.append(ctx.get(dut.mem_addr))
            if ctx.get(dut.thread_wr_en):
                homes.append((ctx.get(dut.thread_wr_idx), ctx.get(dut.thread_wr_data)))
            if ctx.get(dut.sub_fault):
                assert ctx.get(dut.sub_fault_type) == expected
                assert not writes
                assert not homes
                assert not ctx.get(dut.cr_wr_en)
                return
            if ctx.get(dut.sub_done):
                assert expected is None
                result = ctx.get(dut.cr_wr_data.as_value())
                assert result & 0xFFFFFFFF == target
                assert homes == [(destination, target)]
                if case in ("outform", "null"):
                    assert result >> 32 == 0
                    assert not writes
                else:
                    assert (result >> 32) & 0xFFFFFFFF == 0x2000
                return
            await ctx.tick()
        pytest.fail("source-M LOAD did not terminate")

    sim = Simulator(dut)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("src,dst,null", [(1, 1, False), (5, 1, False),
    (11, 6, False), (6, 1, False), (5, 1, True)])
def test_load_consumes_accepted_m_even_on_structural_fault(src, dst, null):
    dut = ChurchLoad()

    async def bench(ctx):
        ctx.set(dut.cr_src, src)
        ctx.set(dut.cr_dst, dst)
        ctx.set(dut.source_m, 1)
        ctx.set(dut.null_clear, null)
        ctx.set(dut.load_start, 1)
        expected = src != 6 and not null
        assert ctx.get(dut.m_consume_mask) == ((1 << src) if expected else 0)
        await ctx.tick()
        ctx.set(dut.load_start, 0)
        ctx.set(dut.source_m, 0)
        assert ctx.get(dut.m_consume_mask) == 0
        assert ctx.get(dut.mload_source_m) == expected
        assert ctx.get(dut.mload_m_elevated) == 0
        if dst == 6:
            await ctx.tick()
            assert ctx.get(dut.load_fault)

    sim = Simulator(dut)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
