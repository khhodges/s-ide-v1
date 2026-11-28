"""Offline M-control admission: ordinary slot numbers confer no device role."""

import pytest
from amaranth.sim import Simulator

from hardware.dread import ChurchDRead
from hardware.dwrite import ChurchDWrite
from hardware.hw_types import (
    GT_TYPE_ABSTRACT, GT_TYPE_INFORM, GT_TYPE_OUTFORM, M_BIT_PORT,
    PERM_MASK_E, PERM_MASK_R, PERM_MASK_W, FaultType, make_gt,
)


def capability(*, slot=14, rights=PERM_MASK_R | PERM_MASK_W,
               typ=GT_TYPE_INFORM, base=M_BIT_PORT, limit=0, sequence=0):
    return (make_gt(typ, rights, slot, sequence) |
            (base << 32) | ((limit | sequence << 21) << 64))


def access(kind, accepted, *, imm=0, index=0, authorized=True,
           later_cap=None, later_authorized=None, private=False):
    """Mutate live inputs after acceptance; collect every observable effect."""
    dut = ChurchDRead() if kind == "read" else ChurchDWrite()
    result = dict(faults=[], done=0, memory=[], registers=[], m_writes=[])

    async def bench(ctx):
        ctx.set(dut.cr_src, 3)
        ctx.set(dut.cr_rd_data.as_value(), accepted)
        ctx.set(dut.imm, imm)
        if kind == "read":
            ctx.set(dut.dr_dst, 7)
            ctx.set(dut.dr_rd_data, index)
            ctx.set(dut.m_bit_rd_word, 0xA55A)
            ctx.set(dut.namespace_authorized, authorized)
        else:
            ctx.set(dut.dr_src, 4)
            ctx.set(dut.dr_rd_data, 0xDEADA55A)
            ctx.set(dut.dr_rd_data2, index)
            ctx.set(dut.private_m_start, private)
            ctx.set(dut.private_m_word, 0x1234)
        ctx.set(dut.start, not private)
        await ctx.tick()
        ctx.set(dut.start, 0)
        ctx.set(dut.cr_src, 9)
        ctx.set(dut.imm, 0x7FFF)
        if later_cap is not None:
            ctx.set(dut.cr_rd_data.as_value(), later_cap)
        if kind == "read":
            ctx.set(dut.dr_dst, 8)
            ctx.set(dut.dr_rd_data, 0xFFFFFFFF)
            if later_authorized is not None:
                ctx.set(dut.namespace_authorized, later_authorized)
        else:
            ctx.set(dut.private_m_start, 0)
            ctx.set(dut.private_m_word, 0xFFFF)
            ctx.set(dut.dr_rd_data, 0xFFFFFFFF)
            ctx.set(dut.dr_rd_data2, 0xFFFFFFFF)
        for _ in range(9):
            if ctx.get(dut.fault):
                result["faults"].append(ctx.get(dut.fault_type))
            result["done"] += ctx.get(dut.done)
            if kind == "read":
                if ctx.get(dut.dmem_rd_en):
                    result["memory"].append(ctx.get(dut.dmem_addr))
                if ctx.get(dut.dr_wr_en):
                    result["registers"].append(
                        (ctx.get(dut.dr_wr_addr), ctx.get(dut.dr_wr_data)))
            else:
                if ctx.get(dut.dmem_wr_en):
                    result["memory"].append(ctx.get(dut.dmem_addr))
                if ctx.get(dut.m_bit_wr_en):
                    result["m_writes"].append(ctx.get(dut.m_bit_wr_word))
            await ctx.tick()

    sim = Simulator(dut)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
    return result


def assert_success(result, kind, *, word=0xA55A):
    assert result == dict(
        faults=[], done=1, memory=[],
        registers=[(7, word)] if kind == "read" else [],
        m_writes=[word] if kind == "write" else [],
    )


def assert_denied(result, expected_fault):
    assert result["faults"] == [int(expected_fault)]
    assert result["done"] == 0
    assert result["memory"] == result["registers"] == result["m_writes"] == []


@pytest.mark.parametrize("kind", ["read", "write"])
@pytest.mark.parametrize("slot", [3, 4, 8, 12, 13, 14, 31, 63, 255])
@pytest.mark.parametrize("sequence", [0, 7])
def test_valid_device_view_is_independent_of_ordinary_slot(kind, slot, sequence):
    # Unit inputs are already-loaded views. Descriptor seal/version admission
    # remains the responsibility of the unchanged capability load/ns_gate path.
    rights = PERM_MASK_R if kind == "read" else PERM_MASK_W
    result = access(kind, capability(slot=slot, rights=rights, sequence=sequence),
                    later_cap=0, later_authorized=False)
    assert_success(result, kind)


@pytest.mark.parametrize("kind", ["read", "write"])
@pytest.mark.parametrize("bad", [
    dict(rights=0),
    dict(rights=PERM_MASK_E),
    dict(typ=GT_TYPE_OUTFORM),
    dict(typ=GT_TYPE_ABSTRACT),
    dict(typ=0),
    dict(limit=1),
    dict(limit=0x1FFFFF),
])
def test_invalid_device_view_cannot_be_repaired_after_acceptance(kind, bad):
    result = access(kind, capability(**bad), later_cap=capability())
    # These malformed views still compute the M-port address. The dedicated
    # device-alias gate precedes ordinary NULL/type/permission checks.
    assert_denied(result, FaultType.PERM_S)


@pytest.mark.parametrize("kind", ["read", "write"])
def test_opposite_permission_is_not_device_authority(kind):
    rights = PERM_MASK_W if kind == "read" else PERM_MASK_R
    assert_denied(access(kind, capability(rights=rights)), FaultType.PERM_S)


@pytest.mark.parametrize("kind", ["read", "write"])
@pytest.mark.parametrize("index,magnitude", [
    (1, 0), (0, 1), (0xFFFFFFFF, 1), (0xFFFFFFFF, 0),
])
def test_nonzero_or_wrapped_offset_has_no_side_effect(kind, index, magnitude):
    # Nonzero/wide offsets no longer name M; the one-word bound rejects them.
    assert_denied(access(kind, capability(), imm=(magnitude << 4) | 2,
                         index=index), FaultType.BOUNDS)


@pytest.mark.parametrize("kind", ["read", "write"])
def test_neighboring_range_cannot_alias_the_device(kind):
    assert_denied(access(kind, capability(base=M_BIT_PORT - 4, limit=1),
                         imm=1 << 4), FaultType.PERM_S)


@pytest.mark.parametrize("slot", [3, 13, 14, 63])
def test_read_requires_authorization_at_acceptance(slot):
    assert_denied(access("read", capability(slot=slot), authorized=False,
                         later_authorized=True), FaultType.PERM_S)


@pytest.mark.parametrize("kind", ["read", "write"])
def test_null_cannot_gain_authority_from_later_inputs(kind):
    assert_denied(access(kind, 0, later_cap=capability()), FaultType.NULL_CAP)


def test_private_initialization_ignores_untrusted_live_capability():
    assert_success(access("write", 0, private=True, later_cap=capability(limit=99)),
                   "write", word=0x1234)
