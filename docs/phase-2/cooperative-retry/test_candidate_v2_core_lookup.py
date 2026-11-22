"""Native V2 startup, LOAD/SAVE, nested CALL and RETURN over real RAM.

The fixture supplies an already-verified binding, not UART/hash approval. No
register writes, return targets or lookup-success signals are injected.
CHANGE, SWITCH, M-window/Mint and fault recovery are separate slices.
"""
import pytest
from amaranth import Cat, Const, Module, Mux, Signal
from amaranth.sim import Simulator

from hardware.boot_rom import BOOT_PROGRAM, BootRom, encode_church, encode_turing
from hardware.core import ChurchCore
from hardware.hw_types import ChurchOpcode, FaultType, TuringOpcode
from hardware.integrity32 import integrity32
from candidate_test_support import module, v2_boot_image


@pytest.mark.parametrize("case", [
    "valid_256", "valid_512", "private_method", "method_bounds", "bad_allocation",
    "save_256", "save_512", "save_row_zero", "save_no_s",
    "save_bounds", "save_bad_allocation",
])
def test_v2_native_lookup_and_call_return(case):
    saving = case.startswith("save_")
    f = v2_boot_image(thread_words=512 if case.endswith("_512") else 256,
                      root_version=301, thread_version=419)
    words = list(f["words"])
    t = f["thread_base"] // 4
    count, caps = f["thread_words"], f["thread_words"] - 12
    a, b = 0x1c000, 0x18000
    av, bv = 73, 91
    agt, bgt = 0x4a000014 | (av << 16), 0x4a000015 | (bv << 16)

    def descriptor(slot, base, auth):
        offset = len(words) - (slot + 1) * 4
        words[offset:offset + 4] = [
            base // 4, auth, integrity32(base // 4, auth), 0]
        return offset * 4

    at = descriptor(20, a, (av << 21) | (252 if case == "bad_allocation" else 253))
    bt = descriptor(21, b, (bv << 21) | 254)
    words[4] = a
    words[t] = ((31 << 27) | ((count.bit_length() - 7) << 23) |
                (32 << 10) | 0x20c)
    words[t + 17] = 0x1000 | (caps - 3)
    words[t + caps - 2:t + caps + 1] = [
        agt, 0x1000 | (0x7fff << 13) | (caps - 1), agt,
    ]
    first = encode_turing(TuringOpcode.IADD, dr_dst=2, dr_src=0, imm=37)
    after_return = encode_turing(TuringOpcode.IADD, dr_dst=3, dr_src=0, imm=41)
    in_b = encode_turing(TuringOpcode.IADD, dr_dst=4, dr_src=0, imm=53)
    method = {"private_method": 0, "method_bounds": 7}.get(case, 2)
    words[a // 4:a // 4 + 7] = [
        (31 << 27) | (2 << 23) | (6 << 10) | 2,
        method, first,
        encode_church(ChurchOpcode.LOAD, cr_dst=2, cr_src=6, imm=0x10),
        encode_church(ChurchOpcode.CALL, cr_dst=2, imm=1),
        after_return, encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    words[a // 4 + 254:a // 4 + 256] = [agt, bgt]
    words[b // 4:b // 4 + 4] = [
        (31 << 27) | (2 << 23) | (3 << 10) | 1,
        2, in_b, encode_church(ChurchOpcode.RETURN),
    ]
    words[b // 4 + 255] = bgt
    save_target = b + 255 * 4
    save_gt = (0x1a000015 if case == "save_no_s" else 0x3a000015) | (bv << 16)
    if saving:
        at = descriptor(20, a, (av << 21) | 252)
        bt = descriptor(21, b, (bv << 21) |
                        (252 if case == "save_bad_allocation" else 253))
        save_index = {"save_row_zero": 0, "save_bounds": 2}.get(case, 1)
        words[a // 4:a // 4 + 9] = [
            (31 << 27) | (2 << 23) | (8 << 10) | 3,
            2, first,
            encode_church(ChurchOpcode.LOAD, cr_dst=2, cr_src=6, imm=0x10),
            encode_church(ChurchOpcode.SAVE, cr_dst=0, cr_src=2, imm=save_index << 4),
            encode_church(ChurchOpcode.LOAD, cr_dst=3, cr_src=6, imm=0x20),
            encode_church(ChurchOpcode.CALL, cr_dst=3, imm=1),
            after_return, encode_turing(TuringOpcode.BRANCH, imm=-1),
        ]
        words[a // 4 + 253:a // 4 + 256] = [agt, save_gt, bgt]
        words[b // 4:b // 4 + 5] = [
            (31 << 27) | (2 << 23) | (4 << 10) | 2,
            2, encode_church(ChurchOpcode.LOAD, cr_dst=4, cr_src=6, imm=0x10),
            in_b, encode_church(ChurchOpcode.RETURN),
        ]
        words[b // 4 + 254:b // 4 + 256] = [bgt, 0]
    original = tuple(words)

    memory = module("candidate_memory")
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.core = core = ChurchCore(
        runtime_boot=True, runtime_namespace_v2=True,
        memory_bytes=memory.ALLOCATION_BYTES)
    rom_words = list(BOOT_PROGRAM[:3])
    rom_words[1] = 0x27000001
    m.submodules.rom = rom = BootRom(rom_words)
    previous, rom_selected = Signal(32, init=0xffffffff), Signal()
    source_rom = core.imem_addr < 16
    m.d.sync += [previous.eq(core.imem_addr), rom_selected.eq(source_rom)]
    m.d.comb += [
        mem.cpu_enabled.eq(1), rom.addr.eq(core.imem_addr[2:12]),
        mem.fetch.address.eq(core.imem_addr), mem.fetch.read.eq(~source_rom),
        core.imem_data.eq(Mux(rom_selected, rom.data, mem.fetch.rdata)),
        core.imem_fetch_address.eq(previous),
        core.imem_from_reset_rom.eq(rom_selected),
        core.imem_valid.eq((previous == core.imem_addr) &
            (rom_selected | (mem.fetch.rvalid & ~mem.fetch.rerror))),
    ]
    for port, address, read, write, data in (
        (mem.ns, core.ns_addr, core.ns_rd_en, core.ns_wr_en, core.ns_wr_data[:32]),
        (mem.clist, core.clist_addr, core.clist_rd_en, core.clist_wr_en, core.clist_wr_data),
        (mem.data, core.dmem_addr, core.dmem_rd_en, core.dmem_wr_en, core.dmem_wr_data),
    ):
        m.d.comb += [
            port.address.eq(address), port.read.eq(read), port.write.eq(write),
            port.wdata.eq(data),
        ]
    m.d.comb += [
        core.ns_rd_data.eq(Cat(mem.ns.rdata, Const(0, 96))),
        core.clist_rd_data.eq(mem.clist.rdata),
        core.dmem_rd_data.eq(mem.data.rdata),
        core.dmem_rd_valid.eq(mem.data.rvalid & ~mem.data.rerror),
        core.dmem_write_granted.eq(mem.data.write & mem.data.ready &
            ~mem.data.error & mem.commit & (mem.commit_source == 2)),
        core.memory_reject.eq(
            (mem.ns.ready & mem.ns.error) | (mem.ns.rvalid & mem.ns.rerror) |
            (mem.clist.ready & mem.clist.error) | (mem.clist.rvalid & mem.clist.rerror) |
            (mem.data.ready & mem.data.error) | (mem.data.rvalid & mem.data.rerror) |
            (mem.fetch.ready & mem.fetch.error) | (mem.fetch.rvalid & mem.fetch.rerror)),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        retired, commits, runtime_reads = [], [], []
        descriptor_gbit_clears = {
            address: original[address // 4] & ~(1 << 30)
            for address in (at + 4, bt + 4)
        }

        async def tick():
            assert not ctx.get(core.fault_catastrophic)
            requests = 0
            for port in (mem.ns, mem.clist, mem.data):
                if ctx.get(port.read) or ctx.get(port.write):
                    requests += 1
                    assert ctx.get(port.ready) and not ctx.get(port.error)
                if ctx.get(core.boot_thread_activated) and ctx.get(port.read):
                    runtime_reads.append(ctx.get(port.address))
            assert requests <= 1
            if ctx.get(mem.commit):
                address = ctx.get(mem.commit_address)
                value = ctx.get(mem.commit_data)
                if address in descriptor_gbit_clears:
                    # Ordinary mLoad clears G even when it is already zero.
                    # No other table field or authority value may be written.
                    assert value == descriptor_gbit_clears[address]
                elif saving and address == save_target:
                    assert case in ("save_256", "save_512")
                    assert value == agt
                else:
                    assert f["thread_base"] <= address < f["thread_base"] + count * 4
                assert ctx.get(mem.commit_source) == 2
                commits.append((address, value))
            await ctx.tick()

        ctx.set(core.runtime_boot_namespace, f["root"])
        ctx.set(core.runtime_boot_thread, f["thread"])
        ctx.set(core.runtime_boot_binding_epoch, 9)
        ctx.set(core.runtime_boot_image_epoch, 9)
        ctx.set(core.runtime_boot_binding_valid, 1)
        for _ in range(5):
            await tick()
            assert not ctx.get(core.retire_valid)
        ctx.set(core.runtime_boot_start, 1)
        await tick()
        ctx.set(core.runtime_boot_start, 0)
        ctx.set(core.runtime_boot_namespace, 0)
        ctx.set(core.runtime_boot_thread, 0)
        expected_fault = {"private_method": FaultType.PERM_E,
                          "method_bounds": FaultType.BOUNDS,
                          "bad_allocation": FaultType.BOUNDS,
                          "save_row_zero": FaultType.IMMUTABLE_SELF_CAP,
                          "save_no_s": FaultType.PERM_S,
                          "save_bounds": FaultType.BOUNDS,
                          "save_bad_allocation": FaultType.BOUNDS}.get(case)
        for _ in range(2600):
            if ctx.get(core.fault_valid):
                assert expected_fault is not None, (
                    case, ctx.get(core.fault), ctx.get(core.nia), retired)
                assert ctx.get(core.fault) == expected_fault
                if saving:
                    assert retired == [4, 8, a + 8, a + 12]
                    assert ctx.get(core.nia) == a + 16
                    assert not any(address == save_target for address, _ in commits)
                else:
                    assert retired == [4] and not commits
                    assert not ctx.get(core.boot_complete)
                assert at in runtime_reads
                if case == "bad_allocation":
                    assert a + 4 not in runtime_reads
                else:
                    assert a + 4 in runtime_reads, "method checks must reach the method table"
                return
            if ctx.get(core.retire_valid):
                assert not ctx.get(core.retire_fault_valid)
                pc = ctx.get(core.retire_nia)
                retired.append(pc)
                if pc == a + 12:
                    await tick()  # Commit LOAD's CR2 write before checking it.
                    assert ctx.get(core.debug_cr_words[2][0]) == (save_gt if saving else bgt), (
                        "LOAD must select B from C-list row 1")
                if saving and pc == b + 8:
                    await tick()
                    assert ctx.get(core.debug_cr_words[4][0]) == agt, (
                        "B must read back A's GT from the row written by native SAVE")
                if pc == a + (28 if saving else 20):
                    await tick()  # Commit the post-RETURN IADD.
                    assert expected_fault is None
                    expected_retired = (
                        [4, 8, a + 8, a + 12, a + 16, a + 20, a + 24,
                         b + 8, b + 12, b + 16, a + 28] if saving else
                        [4, 8, a + 8, a + 12, a + 16, b + 8, b + 12, a + 20])
                    assert retired == expected_retired
                    assert ctx.get(core.boot_complete)
                    assert ctx.get(core.debug_dr_words[3]) == 41
                    assert ctx.get(core.debug_dr_words[4]) == 53
                    assert ctx.get(core.active_thread_slot) == 1
                    assert ctx.get(core.active_thread_base) == f["thread_base"]
                    assert at in runtime_reads and bt in runtime_reads
                    assert 0 in runtime_reads, "lookups must derive extent from the V2 header"
                    # cLoad restores A's identity as a Turing R+X code view.
                    assert [ctx.get(w) for w in core.debug_cr_words[14]][:2] == [
                        0x52000014 | (av << 16), a + 4]
                    if saving:
                        assert [(address, value) for address, value in commits
                                if address == save_target] == [(save_target, agt)]
                    # These descriptors start with G clear, so the permitted
                    # clear stores are idempotent. Read back unchanged words;
                    # no table relocation or other authority update is allowed.
                    for address in (0, at, at + 4, at + 8, bt, bt + 4, bt + 8):
                        ctx.set(mem.inspect.address, address)
                        ctx.set(mem.inspect.read, 1)
                        await tick()
                        assert ctx.get(mem.inspect.rvalid) and not ctx.get(mem.inspect.rerror)
                        assert ctx.get(mem.inspect.rdata) == original[address // 4]
                    return
            await tick()
        pytest.fail(("V2 CALL/LOAD/RETURN timed out", case, retired, ctx.get(core.nia)))

    sim.add_testbench(bench)
    sim.run()
