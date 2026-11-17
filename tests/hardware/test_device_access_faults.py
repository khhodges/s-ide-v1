"""Device rejection uses existing instruction faults and never commits a write/read."""
import pytest
from amaranth import Module
from amaranth.sim import Simulator
from hardware.dread import ChurchDRead
from hardware.dwrite import ChurchDWrite
from hardware.hw_types import make_gt, GT_TYPE_INFORM, PERM_MASK_R, PERM_MASK_W, FaultType


@pytest.mark.parametrize("write", [False, True])
@pytest.mark.parametrize("device,deny", [(True, True), (True, False), (False, True)])
def test_admission_probe_is_not_the_faulted_request(write, device, deny):
    d = ChurchDWrite() if write else ChurchDRead()
    top = Module()
    top.submodules.unit = d
    # Like a decoder: derive rejection from the pre-admission probe.
    # Using the accepted bus-enable here would create a combinational loop.
    top.d.comb += d.device_fault.eq(d.device_request & deny)
    base = 0x40001000 if device else 0x1000
    cap = make_gt(GT_TYPE_INFORM, PERM_MASK_W if write else PERM_MASK_R, 5)
    cap |= base << 32 | 3 << 64
    async def bench(ctx):
        ctx.set(d.cr_src, 1)
        ctx.set(d.cr_rd_data.as_value(), cap)
        ctx.set(d.imm, 0)
        if write:
            ctx.set(d.dr_src, 2)
            ctx.set(d.dr_rd_data, 0x12345678)
        else:
            ctx.set(d.dr_dst, 2)
            ctx.set(d.dmem_rd_data, 0x87654321)
        ctx.set(d.start, 1)
        await ctx.tick()
        ctx.set(d.start, 0)
        accesses, results, faults, done, probes = [], [], [], 0, 0
        for _ in range(12):
            if ctx.get(d.device_request):
                probes += 1
                assert ctx.get(d.dmem_addr) == base
            if ctx.get(d.dmem_wr_en if write else d.dmem_rd_en):
                accesses.append(ctx.get(d.dmem_addr))
            if not write and ctx.get(d.dr_wr_en):
                results.append(ctx.get(d.dr_wr_data))
            if ctx.get(d.fault):
                faults.append(ctx.get(d.fault_type))
            done += ctx.get(d.done)
            await ctx.tick()
        rejected = device and deny
        assert probes == int(device)
        assert accesses == ([] if rejected else [base])
        assert faults == ([int(FaultType.PERM_W if write else FaultType.PERM_R)] if rejected else [])
        assert done == int(not rejected)
        if not write:
            assert results == ([] if rejected else [0x87654321])
    sim = Simulator(top)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
