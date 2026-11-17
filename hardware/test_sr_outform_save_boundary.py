"""SAVE A.3 conformance through the real wrapper; no live provisioning."""
import pytest
from amaranth.sim import Simulator
from hardware.hw_types import FaultType, make_gt, GT_TYPE_INFORM, PERM_MASK_S, PERM_MASK_E
from hardware.integrity32 import integrity32
from hardware.save import ChurchSave


def run_save(*, token=0, destination_register=11, source_register=1,
             source_m=0, destination_m=0, rights=PERM_MASK_S, index=1,
             bad_seal=False, stale=False, far=False, null_destination=False,
             malformed=False, delay=1):
    dut = ChurchSave()
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    base, ns = 0x2000, 0x4000
    authority = 63 | (int(stale) << 21) | (int(far) << 31)
    memory = {
        ns + 32: base, ns + 36: authority,
        ns + 40: integrity32(base, authority) ^ int(bad_seal),
        base: 0 if malformed else 0xf8000003,
    }
    dest_gt = 0 if null_destination else make_gt(GT_TYPE_INFORM, rights, slot_id=2)
    cached_base = base + 244 if destination_register == 6 else base
    cached_limit = 2 if destination_register == 6 else 63
    destination = dest_gt | (cached_base << 32) | (cached_limit << 64)
    result = {"writes": [], "reads": [], "fault": None, "done": False}

    async def bench(ctx):
        ctx.set(dut.cr_src, destination_register)
        ctx.set(dut.cr_dst, source_register)
        ctx.set(dut.source_m, source_m)
        ctx.set(dut.destination_m, destination_m)
        ctx.set(dut.index, index)
        ctx.set(dut.cr15_namespace.as_value(), (ns << 32) | (127 << 64))
        ctx.set(dut.save_start, 1)
        result["consumed"] = ctx.get(dut.m_consume_mask)
        await ctx.tick()
        ctx.set(dut.save_start, 0)
        ctx.set(dut.cr_src, 0)
        ctx.set(dut.cr_dst, 0)
        ctx.set(dut.index, 0)
        ctx.set(dut.source_m, 0)
        ctx.set(dut.destination_m, 0)
        ctx.set(dut.cr15_namespace.as_value(), (0x6000 << 32) | (127 << 64))
        pending, remaining = None, 0
        write_wait = 0
        for _ in range(200):
            ctx.set(dut.cr_rd_data.as_value(),
                    destination if ctx.get(dut.cr_rd_addr) == destination_register else token)
            responding = pending is not None and remaining == 0
            ctx.set(dut.mem_rd_valid, responding)
            ctx.set(dut.mem_rd_data, memory[pending] if responding else 0)
            writing = ctx.get(dut.mem_wr_en)
            ctx.set(dut.mem_wr_done, writing and write_wait >= delay)
            if writing:
                if write_wait >= delay:
                    result["writes"].append((ctx.get(dut.mem_wr_addr), ctx.get(dut.mem_wr_data)))
                write_wait += 1
            else:
                write_wait = 0
            if ctx.get(dut.save_fault):
                result["fault"] = ctx.get(dut.fault_type)
                return
            if ctx.get(dut.save_complete):
                result["done"] = True
                return
            if responding:
                pending = None
            elif pending is not None:
                remaining -= 1
            elif ctx.get(dut.mem_rd_en):
                pending = ctx.get(dut.mem_rd_addr)
                assert pending in memory, f"unexpected/source lookup: {pending:#x}"
                result["reads"].append(pending)
                remaining = delay
            await ctx.tick()
        pytest.fail("SAVE did not finish")

    sim.add_testbench(bench)
    sim.run()
    return result


@pytest.mark.parametrize("token", [0, 0x02000003, 0x14000003, 0x94ffffff, 0x82070003])
@pytest.mark.parametrize("destination_register", [6, 11])
def test_source_is_value_and_destination_home_is_canonical(token, destination_register):
    r = run_save(token=token, destination_register=destination_register, delay=2)
    assert r["done"] and r["fault"] is None
    assert r["writes"] == [(0x20f8, token & 0x7fffffff)]
    assert r["consumed"] == 0
    assert r["reads"] == [0x4020, 0x4024, 0x4028, 0x2000]


@pytest.mark.parametrize("kwargs,fault", [
    ({"rights": 0}, FaultType.PERM_S),
    ({"rights": PERM_MASK_S | PERM_MASK_E}, FaultType.DOMAIN_PURITY),
    ({"null_destination": True}, FaultType.NULL_CAP),
    ({"bad_seal": True}, FaultType.SEAL),
    ({"stale": True}, FaultType.VERSION),
    ({"far": True}, FaultType.F_BIT),
    ({"index": 0}, FaultType.IMMUTABLE_SELF_CAP),
    ({"index": 3}, FaultType.BOUNDS),
    ({"index": 0xffffffff}, FaultType.BOUNDS),
    ({"malformed": True}, FaultType.BOUNDS),
    ({"destination_register": 12}, FaultType.PERM_S),
    ({"source_register": 12}, FaultType.PERM_L),
])
def test_destination_and_operand_failures_never_write(kwargs, fault):
    r = run_save(**kwargs)
    assert r["fault"] == fault and not r["done"] and not r["writes"]


@pytest.mark.parametrize("source_register", range(12, 16))
@pytest.mark.parametrize("index", [0, 1, 3])
def test_used_m_consumed_at_acceptance_on_success_or_failure(source_register, index):
    r = run_save(token=0x14000003, source_register=source_register, source_m=1,
                 destination_m=1, rights=0, index=index)
    assert r["consumed"] == (1 << source_register) | (1 << 11)
    assert r["done"] == (index == 1)
    assert bool(r["writes"]) == (index == 1)


def test_cr6_implicit_m_never_grants_save_permission():
    r = run_save(destination_register=6, rights=0, destination_m=1)
    assert r["fault"] == FaultType.PERM_S and r["consumed"] == 0


def test_destination_m_never_bypasses_integrity():
    r = run_save(destination_m=1, rights=0, bad_seal=True)
    assert r["fault"] == FaultType.SEAL and r["consumed"] == (1 << 11)
    assert not r["writes"]
