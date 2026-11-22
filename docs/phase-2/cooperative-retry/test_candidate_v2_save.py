"""V2 SAVE admission over real RAM; native issuance is tested in core_lookup."""
import pytest
from amaranth import Const, Module, Mux
from amaranth.sim import Simulator

from hardware.hw_types import FaultType
from hardware.integrity32 import integrity32
from hardware.save import ChurchSave
from shared.namespace_header import encode_namespace_header
from candidate_test_support import module


@pytest.mark.parametrize("case", [
    "extent_8192", "extent_32768", "bad_seal", "bad_version", "bad_slot", "bad_header",
])
def test_v2_save_destination_gate(case):
    memory = module("candidate_memory")
    extent = 8192 if case == "extent_8192" else 32768
    slots, slot, version = 64, 3, 73
    requested_slot = slots if case == "bad_slot" else slot
    gt_version = version ^ 1 if case == "bad_version" else version
    base = 1024
    authority = (version << 21) | 253
    destination_gt = 0x3a000000 | (gt_version << 16) | requested_slot
    destination = destination_gt | ((base * 4) << 32) | (
        ((gt_version << 21) | 253) << 64)
    namespace = (0x02000000 | (301 << 16)) | (
        ((301 << 21) | (slots * 4 - 1)) << 64)
    source = 0xca490014
    words = [0] * (memory.ALLOCATION_BYTES // 4)
    words[:16] = encode_namespace_header(0, extent, slots, 64)
    descriptor = extent - (slot + 1) * 4
    words[descriptor:descriptor + 4] = [
        base, authority, integrity32(base, authority) ^ int(case == "bad_seal"), 0,
    ]
    words[base] = (31 << 27) | (2 << 23) | (3 << 10) | 2
    if case == "bad_header":
        words[0] ^= 1 << 27
    target = (base + 255) * 4
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.save = dut = ChurchSave(
        resident_word_locations=True, namespace_v2=True,
        capacity_words=memory.ALLOCATION_BYTES // 4)
    port = mem.data
    m.d.comb += [
        mem.cpu_enabled.eq(1), port.address.eq(Mux(
            dut.mem_wr_en, dut.mem_wr_addr, dut.mem_rd_addr)),
        port.read.eq(dut.mem_rd_en), port.write.eq(dut.mem_wr_en),
        port.wdata.eq(dut.mem_wr_data),
        dut.mem_rd_data.eq(port.rdata),
        dut.mem_rd_valid.eq(port.rvalid & ~port.rerror),
        dut.mem_wr_done.eq(mem.commit & (mem.commit_source == 2)),
        dut.cr_rd_data.eq(Mux(dut.cr_rd_addr == 2,
                             Const(destination, 96), Const(source, 96))),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        writes = []
        ctx.set(dut.cr15_namespace.as_value(), namespace)
        ctx.set(dut.cr_src, 2)
        ctx.set(dut.cr_dst, 0)
        ctx.set(dut.index, 1)
        ctx.set(dut.save_start, 1)
        await ctx.tick()
        ctx.set(dut.save_start, 0)
        ctx.set(dut.cr15_namespace.as_value(), 0)
        for _ in range(180):
            if ctx.get(mem.commit):
                writes.append((ctx.get(mem.commit_address), ctx.get(mem.commit_data)))
            if ctx.get(dut.save_complete) or ctx.get(dut.save_fault):
                break
            if ctx.get(port.read) or ctx.get(port.write):
                assert ctx.get(port.ready) and not ctx.get(port.error)
            await ctx.tick()
        else:
            pytest.fail("V2 SAVE timed out")
        expected = {
            "bad_seal": FaultType.SEAL, "bad_version": FaultType.VERSION,
            "bad_slot": FaultType.BOUNDS, "bad_header": FaultType.BOUNDS,
        }.get(case)
        if expected is not None:
            assert ctx.get(dut.save_fault)
            assert ctx.get(dut.fault_type) == expected
            assert writes == []
        else:
            assert ctx.get(dut.save_complete) and not ctx.get(dut.save_fault)
            assert writes == [(target, source & 0x7fffffff)]
        # Both success and failure leave all Namespace descriptor words intact.
        for address in (0, *range(descriptor * 4, descriptor * 4 + 16, 4), target):
            ctx.set(mem.inspect.address, address)
            ctx.set(mem.inspect.read, 1)
            await ctx.tick()
            assert ctx.get(mem.inspect.rvalid) and not ctx.get(mem.inspect.rerror)
            value = source & 0x7fffffff if expected is None and address == target else words[address // 4]
            assert ctx.get(mem.inspect.rdata) == value

    sim.add_testbench(bench)
    sim.run()
