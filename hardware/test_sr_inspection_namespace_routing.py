"""Offline routing evidence, not SR inspection or conversion acceptance.

A C-list's address does not select the Namespace for the GT fetched from it.
Even an M-authorized mLoad uses the active CR15 Namespace root. No RTL changes.
"""
import pytest
from amaranth.sim import Simulator

from hardware.mload import ChurchMLoad


@pytest.mark.parametrize("namespace_base", [0x4000, 0x6000])
@pytest.mark.parametrize("source_base", [0x1000, 0x2000])
def test_fetched_gt_routes_through_active_namespace(namespace_base, source_base):
    dut = ChurchMLoad()
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    slot = 3
    gt = slot | (7 << 16) | (1 << 25) | (2 << 27)
    source_address = source_base + 4
    expected_namespace_address = namespace_base + slot * 16

    async def bench(ctx):
        ctx.set(dut.sub_cr_src, 11)
        ctx.set(dut.sub_cr_dst, 1)
        ctx.set(dut.sub_index, 1)
        ctx.set(dut.sub_m_elevated, 1)
        ctx.set(dut.cr_rd_data.as_value(),
                (25 | (1 << 25) | (6 << 27)) | (source_base << 32) | (2 << 64))
        ctx.set(dut.cr15_namespace.as_value(),
                (1 | (1 << 25) | (2 << 27)) | (namespace_base << 32) | (63 << 64))
        ctx.set(dut.sub_start, 1)
        await ctx.tick()
        ctx.set(dut.sub_start, 0)
        pending = False
        source_seen = False
        for _ in range(100):
            ctx.set(dut.mem_rd_valid, pending)
            ctx.set(dut.mem_rd_data, gt)
            assert not ctx.get(dut.sub_fault), "routing must reach the Namespace lookup"
            assert not ctx.get(dut.cr_wr_en), "no capability is admitted by this probe"
            assert not ctx.get(dut.outform_start_out), "no Lazy Load"
            assert not ctx.get(dut.mem_wr_en), "probe must not publish or mutate bindings"
            pending = bool(ctx.get(dut.mem_rd_en))
            if pending:
                address = ctx.get(dut.mem_addr)
                if address == expected_namespace_address:
                    assert source_seen
                    return  # Deliberately stop before accepting any descriptor.
                assert address == source_address, hex(address)
                source_seen = True
            await ctx.tick()
        pytest.fail("mLoad did not issue the expected active-Namespace lookup")

    sim.add_testbench(bench)
    sim.run()
