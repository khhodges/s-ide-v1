"""V2 descriptor addresses follow the live header, including smaller extents."""
import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.hw_types import FaultType
from hardware.integrity32 import integrity32
from hardware.ns_gate import ChurchNSGate
from shared.namespace_header import encode_namespace_header
from candidate_test_support import module


@pytest.mark.parametrize("case", [
    "extent_8192", "extent_16384", "extent_32768", "slot_zero",
    "bad_seal", "bad_version", "bad_slot", "bad_header",
])
def test_v2_gate_uses_current_namespace_extent(case):
    memory = module("candidate_memory")
    extent = {"extent_8192": 8192, "extent_16384": 16384}.get(case, 32768)
    slots, version = 64, 73
    slot = 0 if case == "slot_zero" else 3
    requested_slot = slots if case == "bad_slot" else slot
    location, authority = 1024, (version << 21) | 255
    words = [0] * (memory.ALLOCATION_BYTES // 4)
    words[:16] = encode_namespace_header(0, extent, slots, 64)
    offset = extent - (slot + 1) * 4
    words[offset:offset + 4] = [
        location, authority, integrity32(location, authority), 0x12345678]
    if case == "bad_seal":
        words[offset + 2] ^= 1
    if case == "bad_header":
        words[0] ^= 1 << 27
    gt_version = version ^ 1 if case == "bad_version" else version
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.gate = gate = ChurchNSGate(
        enable_seal_check=True, namespace_v2=True,
        capacity_words=memory.ALLOCATION_BYTES // 4)
    p = mem.ns
    m.d.comb += [
        mem.cpu_enabled.eq(1), p.read.eq(gate.mem_rd_en),
        p.address.eq(gate.mem_addr), gate.mem_rd_data.eq(p.rdata),
        gate.mem_rd_valid.eq(p.rvalid & ~p.rerror),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        reads = []
        namespace = (0x02000000 | (301 << 16)) | (
            ((301 << 21) | (slots * 4 - 1)) << 64)
        ctx.set(gate.cr15_namespace.as_value(), namespace)
        ctx.set(gate.gt_word0, 0x02000000 | (gt_version << 16) | requested_slot)
        ctx.set(gate.ns_gate_start, 1)
        await ctx.tick()
        ctx.set(gate.ns_gate_start, 0)
        # Addressing must use the Namespace accepted at transaction start,
        # not a changing sideband or the whole fabric's maximum capacity.
        ctx.set(gate.cr15_namespace.as_value(), 0)
        for _ in range(70):
            if ctx.get(gate.ns_gate_done) or ctx.get(gate.ns_gate_fault):
                break
            assert not ctx.get(mem.commit)
            if ctx.get(p.read):
                assert ctx.get(p.ready) and not ctx.get(p.error)
                reads.append(ctx.get(p.address))
            await ctx.tick()
        else:
            pytest.fail("V2 descriptor gate timed out")
        expected_fault = {
            "bad_seal": FaultType.SEAL, "bad_version": FaultType.VERSION,
            "bad_slot": FaultType.BOUNDS, "bad_header": FaultType.BOUNDS,
        }.get(case)
        if expected_fault is not None:
            assert ctx.get(gate.ns_gate_fault)
            assert ctx.get(gate.ns_gate_fault_type) == expected_fault
            if case in ("bad_slot", "bad_header"):
                assert set(reads) == {0}, "bad geometry must not read a descriptor"
            return
        assert ctx.get(gate.ns_gate_done) and not ctx.get(gate.ns_gate_fault)
        assert ctx.get(gate.ns_entry_addr_out) == offset * 4
        assert ctx.get(gate.raw_base) == location
        assert ctx.get(gate.raw_w2) == authority
        assert ctx.get(gate.ns_cache_token32) == 0x12345678
        assert set(reads) == {0, *[offset * 4 + i * 4 for i in range(4)]}

    sim.add_testbench(bench)
    sim.run()
