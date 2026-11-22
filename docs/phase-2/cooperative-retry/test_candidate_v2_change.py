"""Native same-Namespace CHANGE/resumption, with no injected context writes."""
import pytest
from amaranth import Cat, Const, Module, Mux, Signal
from amaranth.sim import Simulator

from hardware.boot_rom import BOOT_PROGRAM, BootRom, encode_church, encode_turing
from hardware.core import ChurchCore
from hardware.hw_types import ChurchOpcode, FaultType, TuringOpcode
from hardware.integrity32 import integrity32
from candidate_test_support import module, v2_boot_image


@pytest.mark.parametrize("case", [
    "valid_256_512", "valid_512_256", "bad_entry_seal", "bad_entry_version",
    "bad_entry_limit", "bad_home_version", "bad_home_outform",
])
def test_v2_native_change_and_resume(case):
    negative = case.startswith("bad_")
    first_words = 512 if case == "valid_512_256" else 256
    second_words = 256 if case == "valid_512_256" else 512
    f = v2_boot_image(thread_words=first_words, root_version=301, thread_version=419)
    words = list(f["words"])
    first_base, second_base = f["thread_base"], 0x1000
    a, b = 0x1c000, 0x18000
    av, bv, sv = 73, 91, 123
    agt, bgt = 0x4a000014 | (av << 16), 0x4a000015 | (bv << 16)
    second_gt = 0x0200001e | (sv << 16)
    first_gt, root_gt = f["thread"] & 0xffffffff, f["root"] & 0xffffffff

    def descriptor(slot, address, authority, corrupt=False):
        at = len(words) - (slot + 1) * 4
        words[at:at + 4] = [
            address // 4, authority, integrity32(address // 4, authority) ^ int(corrupt), 0,
        ]
        return at * 4

    at = descriptor(20, a, (av << 21) | 253)
    bt = descriptor(21, b,
                    ((bv ^ int(case == "bad_entry_version")) << 21) |
                    (253 if case == "bad_entry_limit" else 254),
                    case == "bad_entry_seal")
    st = descriptor(30, second_base, (sv << 21) | (second_words - 1))
    words[4] = a
    for base, size in ((first_base, first_words), (second_base, second_words)):
        p, caps = base // 4, size - 12
        words[p] = (31 << 27) | ((size.bit_length() - 7) << 23) | (32 << 10) | 0x20c
        words[p + 17] = 0x1000 | (caps - 3)
    # Boot enters A through the ordinary startup CALL. The second Thread has
    # an explicit suspended B frame whose PC=1 resumes at B's first body word.
    p, caps = second_base // 4, second_words - 12
    words[p + caps - 2:p + caps + 3] = [
        bgt, 0x1000 | (1 << 13) | (caps - 1),
        bgt, first_gt, root_gt,
    ]
    words[p + 3] = 11  # Incoming DR2 differs from A's running DR2.
    if case == "bad_home_version":
        words[p + caps + 2] ^= 1 << 16
    if case == "bad_home_outform":
        words[p + caps + 2] = 0x14000000
    words[a // 4:a // 4 + 7] = [
        (31 << 27) | (2 << 23) | (6 << 10) | 2,
        2, encode_turing(TuringOpcode.IADD, dr_dst=2, dr_src=0, imm=37),
        encode_church(ChurchOpcode.LOAD, cr_dst=1, cr_src=6, imm=0x10),
        encode_church(ChurchOpcode.CHANGE, cr_src=1),
        encode_turing(TuringOpcode.IADD, dr_dst=3, dr_src=0, imm=41),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    words[a // 4 + 254:a // 4 + 256] = [agt, second_gt]
    words[b // 4:b // 4 + 5] = [
        (31 << 27) | (2 << 23) | (4 << 10) | 1,
        2, encode_turing(TuringOpcode.IADD, dr_dst=4, dr_src=0, imm=53),
        encode_church(ChurchOpcode.CHANGE, cr_src=1),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    words[b // 4 + 255] = bgt
    # Replace the original zero-filled Boot homes with A's entry identity.
    fp, fcaps = first_base // 4, first_words - 12
    words[fp + fcaps - 2:fp + fcaps + 1] = [
        agt, 0x1000 | (0x7fff << 13) | (fcaps - 1), agt,
    ]
    original = tuple(words)

    memory = module("candidate_memory")
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.core = core = ChurchCore(
        runtime_boot=True, runtime_namespace_v2=True, memory_bytes=memory.ALLOCATION_BYTES)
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
        core.imem_fetch_address.eq(previous), core.imem_from_reset_rom.eq(rom_selected),
        core.imem_valid.eq((previous == core.imem_addr) &
            (rom_selected | (mem.fetch.rvalid & ~mem.fetch.rerror))),
    ]
    for port, address, read, write, data in (
        (mem.ns, core.ns_addr, core.ns_rd_en, core.ns_wr_en, core.ns_wr_data[:32]),
        (mem.clist, core.clist_addr, core.clist_rd_en, core.clist_wr_en, core.clist_wr_data),
        (mem.data, core.dmem_addr, core.dmem_rd_en, core.dmem_wr_en, core.dmem_wr_data),
    ):
        m.d.comb += [
            port.address.eq(address), port.read.eq(read), port.write.eq(write), port.wdata.eq(data),
        ]
    m.d.comb += [
        core.ns_rd_data.eq(Cat(mem.ns.rdata, Const(0, 96))),
        core.clist_rd_data.eq(mem.clist.rdata), core.dmem_rd_data.eq(mem.data.rdata),
        core.dmem_rd_valid.eq(mem.data.rvalid & ~mem.data.rerror),
        core.dmem_write_granted.eq(mem.data.write & mem.data.ready & ~mem.data.error &
                                  mem.commit & (mem.commit_source == 2)),
        core.memory_reject.eq(
            (mem.ns.ready & mem.ns.error) | (mem.ns.rvalid & mem.ns.rerror) |
            (mem.clist.ready & mem.clist.error) | (mem.clist.rvalid & mem.clist.rerror) |
            (mem.data.ready & mem.data.error) | (mem.data.rvalid & mem.data.rerror) |
            (mem.fetch.ready & mem.fetch.error) | (mem.fetch.rvalid & mem.fetch.rerror)),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        retired, commits = [], []
        admission = False
        baseline = None

        def registers():
            return tuple(ctx.get(w) for cr in core.debug_cr_words for w in cr)

        async def tick():
            assert not ctx.get(core.fault_catastrophic)
            requests = 0
            for port in (mem.ns, mem.clist, mem.data):
                if ctx.get(port.read) or ctx.get(port.write):
                    requests += 1
                    assert ctx.get(port.ready) and not ctx.get(port.error)
            assert requests <= 1
            if ctx.get(mem.commit):
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                assert ctx.get(mem.commit_source) == 2
                assert not (negative and admission), "failed admission must not write any context"
                if address == st + 4:
                    assert value == original[address // 4]  # LOAD's idempotent G clear.
                else:
                    assert any(base <= address < base + size * 4 for base, size in (
                        (first_base, first_words), (second_base, second_words)))
                commits.append(address)
            if negative and admission:
                assert registers() == baseline, "failed admission must not publish capabilities"
            await ctx.tick()

        ctx.set(core.runtime_boot_namespace, f["root"])
        ctx.set(core.runtime_boot_thread, f["thread"])
        ctx.set(core.runtime_boot_binding_epoch, 9)
        ctx.set(core.runtime_boot_image_epoch, 9)
        ctx.set(core.runtime_boot_binding_valid, 1)
        for _ in range(5):
            await tick()
        ctx.set(core.runtime_boot_start, 1)
        await tick()
        ctx.set(core.runtime_boot_start, 0)
        ctx.set(core.runtime_boot_namespace, 0)
        ctx.set(core.runtime_boot_thread, 0)
        for _ in range(5000):
            if ctx.get(core.fault_valid):
                assert negative, (case, ctx.get(core.fault), retired)
                assert ctx.get(core.fault) == FaultType.THREAD_CONTEXT
                assert ctx.get(core.nia) == a + 16
                assert retired == [4, 8, a + 8, a + 12]
                assert ctx.get(core.active_thread_base) == first_base
                assert ctx.get(core.active_thread_slot) == 1
                return
            if ctx.get(core.retire_valid):
                assert not ctx.get(core.retire_fault_valid)
                pc = ctx.get(core.retire_nia)
                retired.append(pc)
                if pc == a + 12:
                    await tick()
                    assert ctx.get(core.debug_cr_words[1][0]) == second_gt
                    baseline, admission = registers(), True
                if pc == b + 8:
                    await tick()
                    assert ctx.get(core.active_thread_base) == second_base
                    assert ctx.get(core.active_thread_slot) == 30
                    assert ctx.get(core.debug_dr_words[2]) == 11
                    assert ctx.get(core.debug_dr_words[4]) == 53
                    assert ctx.get(core.debug_cr_words[2][0]) == root_gt
                    assert [ctx.get(w) for w in core.debug_cr_words[2]] == [
                        f["root"] & 0xffffffff, (f["root"] >> 32) & 0xffffffff,
                        f["root"] >> 64,
                    ]
                if pc == a + 20:
                    await tick()
                    assert not negative
                    assert retired == [4, 8, a + 8, a + 12, a + 16, b + 8, b + 12, a + 20]
                    assert ctx.get(core.active_thread_base) == first_base
                    assert ctx.get(core.active_thread_slot) == 1
                    assert ctx.get(core.debug_dr_words[2]) == 37
                    assert ctx.get(core.debug_dr_words[3]) == 41
                    assert ctx.get(core.debug_dr_words[4]) == 0
                    assert any(second_base <= address < second_base + second_words * 4
                               for address in commits)
                    # Context writes must never alter either executable or the
                    # Namespace header/table; include the saved B DR4 as evidence.
                    for address in (0, at, at + 4, at + 8, bt, bt + 4, bt + 8,
                                    st, st + 4, st + 8, a, b, second_base + 20):
                        ctx.set(mem.inspect.address, address)
                        ctx.set(mem.inspect.read, 1)
                        await tick()
                        assert ctx.get(mem.inspect.rvalid) and not ctx.get(mem.inspect.rerror)
                        expected = 53 if address == second_base + 20 else original[address // 4]
                        assert ctx.get(mem.inspect.rdata) == expected
                    return
            await tick()
        pytest.fail(("V2 native CHANGE timed out", case, retired, ctx.get(core.nia)))

    sim.add_testbench(bench)
    sim.run()
