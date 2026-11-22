"""Read-only V2 SWITCH admission over RAM, not a full Thread handoff."""
import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.hw_types import FaultType
from hardware.integrity32 import integrity32
from hardware.switch import ChurchSwitch
from shared.namespace_header import encode_namespace_header
from candidate_test_support import module


@pytest.mark.parametrize("case", [
    "valid_high_slot", "valid_small_destination", "valid_l_source", "valid_slot_zero",
    "missing_m", "late_m", "source_without_m", "bad_target_encoding", "bad_source_register",
    "bad_seal", "bad_version", "bad_slot", "free_target", "bad_magic", "bad_type",
    "bad_tag", "bad_base", "bad_table_offset", "relative_entry", "header_entry",
    "table_entry", "unaligned_entry", "bad_seal_boundary", "reserved_first",
    "reserved_last", "bad_extent", "table_overlap", "slot_count_mismatch", "missing_system_slot",
])
def test_v2_switch_read_only_admission(case):
    memory = module("candidate_memory")
    words = [0] * (memory.ALLOCATION_BYTES // 4)
    source_extent, source_slots = 16384, 256
    base = 0x10000
    extent = 8192 if case == "valid_small_destination" else 16384
    slots, source_slot, target_slot, version = 64, 200, 201, 91
    if case == "table_overlap":
        slots = 4096
    if case == "missing_system_slot":
        slots = 2
    words[:16] = encode_namespace_header(0, source_extent, source_slots, 64)
    # Start with encodable geometry, then introduce the overlap deliberately.
    words[base // 4:base // 4 + 16] = encode_namespace_header(base, extent, 64, base + 64)
    if slots != 64:
        words[base // 4] = (words[base // 4] & ~(0x1fff << 10)) | (slots << 10)

    def descriptor(slot, location, authority, corrupt=False):
        at = source_extent - (slot + 1) * 4
        words[at:at + 4] = [
            location // 4, authority, integrity32(location // 4, authority) ^ int(corrupt), 0,
        ]
        return at * 4

    root_authority = (301 << 21) | (source_slots * 4 - 1)
    descriptor(0, 0, root_authority)
    source_address, row = 0x7e0, 3
    descriptor(source_slot, 0x400, (73 << 21) | 247)
    authority = (version << 21) | (slots * 4 - 1)
    if case == "free_target":
        authority |= 1 << 31
    target_descriptor = descriptor(target_slot, base, authority, case == "bad_seal")
    target_gt = 0x02000000 | ((version ^ int(case == "bad_version")) << 16) | target_slot
    if case == "bad_slot":
        target_gt = 0x02000000 | (version << 16) | source_slots
    if case == "valid_slot_zero":
        target_gt, base, extent, slots, authority = (
            0x02000000 | (301 << 16), 0, source_extent, source_slots, root_authority)
        target_descriptor = (source_extent - 4) * 4
    words[source_address // 4 + row] = target_gt
    h = base // 4
    mutations = {
        "bad_magic": (0, words[h] ^ (1 << 27)),
        "bad_type": (0, words[h] & ~(3 << 8)),
        "bad_tag": (1, 0),
        "bad_base": (2, base + 4),
        "bad_table_offset": (3, extent - slots * 4 - 1),
        "relative_entry": (4, 64),
        "header_entry": (4, base + 60),
        "table_entry": (4, base + (extent - slots * 4) * 4),
        "unaligned_entry": (4, base + 66),
        "bad_seal_boundary": (5, 5),
        "reserved_first": (6, 1),
        "reserved_last": (15, 1),
        "bad_extent": (0, (words[h] & ~(15 << 23)) | (2 << 23)),
        "slot_count_mismatch": (0, (words[h] & ~(0x1fff << 10)) | (65 << 10)),
    }
    if case in mutations:
        index, value = mutations[case]
        words[h + index] = value

    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.switch = dut = ChurchSwitch(
        namespace_v2=True, resident_word_locations=True,
        capacity_words=memory.ALLOCATION_BYTES // 4)
    port = mem.data
    m.d.comb += [
        mem.cpu_enabled.eq(1), port.address.eq(dut.mem_addr), port.read.eq(dut.mem_rd_en),
        dut.mem_rd_data.eq(port.rdata),
        dut.mem_rd_valid.eq(port.rvalid & ~port.rerror),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        reads = []

        async def tick():
            assert not ctx.get(mem.commit)
            assert not ctx.get(dut.model_load.mem_wr_en)
            assert not ctx.get(dut.cr_wr_en)
            assert not ctx.get(dut.thread_wr_en)
            assert not ctx.get(dut.m_consume_en)
            assert not ctx.get(dut.switch_complete)
            if ctx.get(port.read):
                assert ctx.get(port.ready) and not ctx.get(port.error)
                reads.append(ctx.get(port.address))
            await ctx.tick()

        source_gt = 0x4a000000 | (73 << 16) | source_slot
        source_register, source_m = 6, 1
        if case == "valid_l_source":
            source_gt = 0x1a000000 | (73 << 16) | source_slot
            source_register, source_m = 7, 0
        if case == "source_without_m":
            source_m = 0
        if case == "bad_source_register":
            source_register = 12
        root = (0x02000000 | (301 << 16)) | (root_authority << 64)
        ctx.set(dut.cr15_namespace.as_value(), root)
        ctx.set(dut.cr_rd_data.as_value(),
                source_gt | (source_address << 32) | (((73 << 21) | 7) << 64))
        ctx.set(dut.cr_src, source_register)
        ctx.set(dut.cr6_m, source_m)
        ctx.set(dut.target_m, case not in ("missing_m", "late_m"))
        ctx.set(dut.target, int(case == "bad_target_encoding"))
        ctx.set(dut.index, row)
        ctx.set(dut.nia_current, 0x4d0)
        ctx.set(dut.flags_in.as_value(), 9)
        ctx.set(dut.switch_start, 1)
        await tick()
        ctx.set(dut.switch_start, 0)
        # Acceptance owns the exact read view and M decision; later inputs
        # cannot grant permission or redirect the admitted Namespace.
        ctx.set(dut.cr15_namespace.as_value(), 0)
        ctx.set(dut.cr_rd_data.as_value(), 0)
        ctx.set(dut.cr6_m, not source_m)
        ctx.set(dut.target_m, case in ("missing_m", "late_m"))
        ctx.set(dut.index, 0xffffffff)
        ctx.set(dut.nia_current, 0xdeadbeec)
        ctx.set(dut.flags_in.as_value(), 0)
        fault = {
            "missing_m": FaultType.PERM_L, "late_m": FaultType.PERM_L,
            "source_without_m": FaultType.PERM_L,
            "bad_target_encoding": FaultType.INVALID_OP,
            "bad_source_register": FaultType.INVALID_OP,
            "bad_seal": FaultType.SEAL, "bad_version": FaultType.VERSION,
        }.get(case, None if case.startswith("valid_") else FaultType.BOUNDS)
        for _ in range(400):
            if ctx.get(dut.switch_fault):
                assert fault is not None, (case, ctx.get(dut.fault_type), reads)
                assert ctx.get(dut.fault_type) == fault, case
                assert not ctx.get(dut.handoff_start)
                if case in ("missing_m", "late_m", "bad_target_encoding", "bad_source_register"):
                    assert reads == []
                await tick()
                return
            if ctx.get(dut.handoff_start):
                assert fault is None, case
                assert ctx.get(dut.incoming_namespace.as_value()) == (
                    target_gt | (base << 32) | (authority << 64))
                assert ctx.get(dut.accepted_nia) == 0x4d0
                assert ctx.get(dut.accepted_flags.as_value()) == 9
                assert source_address + row * 4 in reads
                assert target_descriptor in reads
                assert all(base + index * 4 in reads for index in range(16))
                assert not any(base + extent * 4 - slots * 16 <= address <
                               base + extent * 4 for address in reads
                               if base != 0)
                # No CHANGE unit is attached and no completion is injected.
                # Waiting for it must not consume M or publish capabilities.
                for _ in range(3):
                    await tick()
                    assert ctx.get(dut.switch_busy)
                    assert not ctx.get(dut.handoff_start)
                return
            await tick()
        pytest.fail(("V2 SWITCH admission timed out", case, reads))

    sim.add_testbench(bench)
    sim.run()
