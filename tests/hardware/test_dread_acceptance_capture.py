"""Ordinary DREAD keeps accepted authority despite hostile live-input changes.

Unit capability views are injected here; descriptor LOAD/seal admission and
physical memory timing are separate integration qualifications.
"""

import pytest
from amaranth.sim import Simulator

from hardware.dread import ChurchDRead
from hardware.hw_types import (
    FaultType, GT_TYPE_ABSTRACT, GT_TYPE_INFORM, M_BIT_PORT,
    PERM_MASK_R, make_gt,
)


def cap(*, base=0x1000, limit=7, rights=PERM_MASK_R, typ=GT_TYPE_INFORM):
    return make_gt(typ, rights, 3) | (base << 32) | (limit << 64)


RAM_WORD = 0x13579BDF


def read_after_mutation(accepted, *, index=0, imm=0, destination=7,
                        later_cap=0, expected_address=None):
    dut = ChurchDRead()
    result = dict(faults=[], done=0, memory=[], registers=[], devices=[])

    async def bench(ctx):
        ctx.set(dut.cr_src, 3)
        ctx.set(dut.cr_rd_data.as_value(), accepted)
        ctx.set(dut.dr_dst, destination)
        ctx.set(dut.dr_rd_data, index)
        ctx.set(dut.imm, imm)
        ctx.set(dut.namespace_authorized, 0)
        ctx.set(dut.m_bit_rd_word, 0xA55A)
        ctx.set(dut.start, 1)
        await ctx.tick()
        ctx.set(dut.start, 0)
        # Replace every live instruction operand before permission checking.
        # Authorization becomes permissive so a later M view is tempting.
        ctx.set(dut.cr_src, 9)
        ctx.set(dut.cr_rd_data.as_value(), later_cap)
        ctx.set(dut.dr_dst, 8)
        ctx.set(dut.dr_rd_data, 0)
        ctx.set(dut.imm, 0)
        ctx.set(dut.namespace_authorized, 1)
        response = 0xDEADBEEF
        for _ in range(9):
            ctx.set(dut.dmem_rd_data, response)
            if ctx.get(dut.busy):
                assert ctx.get(dut.cr_rd_addr) == 3
            if ctx.get(dut.fault):
                result["faults"].append(ctx.get(dut.fault_type))
            result["done"] += ctx.get(dut.done)
            if ctx.get(dut.device_request):
                result["devices"].append(ctx.get(dut.dmem_addr))
            if ctx.get(dut.dmem_rd_en):
                address = ctx.get(dut.dmem_addr)
                result["memory"].append(address)
                # Model a one-cycle RAM response; a redirected request cannot
                # accidentally receive the expected value.
                response = RAM_WORD if address == expected_address else 0xBAD
            if ctx.get(dut.dr_wr_en):
                result["registers"].append(
                    (ctx.get(dut.dr_wr_addr), ctx.get(dut.dr_wr_data)))
            await ctx.tick()

    sim = Simulator(dut)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
    return result


@pytest.mark.parametrize("later_cap", [
    pytest.param(0, id="null"),
    pytest.param(cap(base=0x2000), id="redirected-base"),
    pytest.param(cap(rights=0), id="revoked-read"),
    pytest.param(cap(limit=0), id="reduced-extent"),
    pytest.param(cap(typ=GT_TYPE_ABSTRACT), id="abstract"),
    pytest.param(cap(base=M_BIT_PORT, limit=0), id="m-device"),
])
@pytest.mark.parametrize("index,imm,destination,address", [
    pytest.param(3, (2 << 4) | 2, 7, 0x1014, id="indexed-add"),
    pytest.param(5, (1 << 14) | (2 << 4) | 2, 7, 0x100C,
                 id="indexed-subtract"),
    pytest.param(0xFFFFFFFF, 0, 7, 0x1000, id="dr0-is-zero"),
    pytest.param(3, 2, 0, 0x100C, id="destination-dr0"),
])
def test_valid_ram_read_survives_live_mutation(later_cap, index, imm,
                                             destination, address):
    result = read_after_mutation(
        cap(), index=index, imm=imm, destination=destination,
        later_cap=later_cap, expected_address=address)
    assert result == dict(
        faults=[], done=1, memory=[address], devices=[],
        registers=[(destination, RAM_WORD)] if destination else [],
    )


@pytest.mark.parametrize("later_cap", [
    pytest.param(cap(base=0x2000), id="valid-ram"),
    pytest.param(cap(base=M_BIT_PORT, limit=0), id="authorized-m-device"),
])
@pytest.mark.parametrize("accepted,index,imm,fault", [
    pytest.param(0, 0, 0, FaultType.NULL_CAP, id="null"),
    pytest.param(cap(rights=0), 0, 0, FaultType.PERM_R, id="missing-read"),
    pytest.param(cap(typ=GT_TYPE_ABSTRACT), 0, 0, FaultType.INVALID_OP,
                 id="abstract"),
    pytest.param(cap(), 8, 2, FaultType.BOUNDS, id="past-extent"),
    pytest.param(cap(), 0, (1 << 14) | (1 << 4) | 2, FaultType.BOUNDS,
                 id="negative-offset"),
    pytest.param(cap(base=0xFFFFFFFC), 1, 2, FaultType.BOUNDS,
                 id="byte-address-overflow"),
    pytest.param(cap(), 0xFFFFFFFF, (1 << 4) | 2, FaultType.BOUNDS,
                 id="index-add-overflow"),
    pytest.param(cap(), 0x40000000, 2, FaultType.BOUNDS,
                 id="shifted-index-overflow"),
])
def test_invalid_ram_read_cannot_be_repaired(accepted, index, imm, fault,
                                            later_cap):
    result = read_after_mutation(
        accepted, index=index, imm=imm, later_cap=later_cap)
    assert result == dict(
        faults=[int(fault)], done=0, memory=[], registers=[], devices=[],
    )
