"""Runtime cold-boot admission, activation and final CALL through ChurchCore.

The fixture acts as the verified controller: it supplies a stable binding and
keeps image inputs stable. CALL tests permit only the core's real Thread writes
through synchronous banked RAM. Authentication, image reception and runtime
fault recovery remain outside this test.
"""
import pytest
from amaranth import Cat, Const, Module, Mux, Signal
from amaranth.sim import Simulator

from hardware.boot_rom import BOOT_PROGRAM, BootRom, encode_turing
from hardware.core import ChurchCore
from hardware.hw_types import BootState, FaultType, TuringOpcode
from hardware.integrity32 import integrity32
from candidate_test_support import module


def _runtime_core_image(case):
    memory = module("candidate_memory")
    words = [0] * (memory.ALLOCATION_BYTES // 4)
    extent = {"relocated_64k": 16384, "full_128k": 32768}.get(case, 8192)
    ns_base = 0 if extent == 32768 else 0x1004
    thread_base = 0x18000
    thread_words = 512 if case == "relocated_64k" else 256
    nv, tv, ev = (7, 11, 23) if case == "relocated_64k" else (302, 419, 73)
    slots = 64
    ns_auth = (nv << 21) | (slots * 4 - 1)
    thread_auth = (tv << 21) | (thread_words - 1)
    root = (0x02000001 | nv << 16) | ns_base << 32 | ns_auth << 64
    thread = (0x02000002 | tv << 16) | thread_base << 32 | thread_auth << 64
    n, t = ns_base // 4, thread_base // 4
    words[n:n + 4] = [
        (31 << 27) | ((extent.bit_length() - 14) << 23) | (slots << 10) | 0x100,
        0, 3, 0,
    ]

    def descriptor(slot, base_word, authority):
        offset = n + slot * 4
        words[offset:offset + 4] = [
            base_word, authority, integrity32(base_word, authority), 0]

    descriptor(1, n, ns_auth)
    descriptor(2, t, thread_auth)
    entry_base = 0x1c000
    descriptor(20, entry_base // 4, (ev << 21) | 255)
    caps = thread_words - 12
    words[t] = ((31 << 27) | ((thread_words.bit_length() - 7) << 23) |
                (32 << 10) | 0x20c)
    words[t + 2] = 0x12345678
    words[t + 17] = (0xa << 28) | 0x1000 | (caps - 3)
    egt = 0x4a000014 | ev << 16
    words[t + caps - 2:t + caps + 2] = [
        egt, 0x1000 | (0x7fff << 13) | (caps - 1),
        egt, 0x02000002 | tv << 16,
    ]
    if case == "bad_namespace_seal":
        words[n + 6] ^= 1
    if case == "bad_thread_binding":
        thread ^= 1 << 34
    if case == "bad_home_version":
        words[t + caps + 1] ^= 1 << 16

    return (words, root, thread, ns_base, thread_base, thread_words,
            nv, tv, ev, ns_auth, thread_auth, entry_base, egt)


@pytest.mark.parametrize("case", [
    "relocated_32k", "relocated_64k", "full_128k",
    "bad_namespace_seal", "bad_thread_binding", "bad_home_version",
    "cancel_activation",
])
def test_runtime_core_cold_boot(case):
    memory = module("candidate_memory")
    (words, root, thread, ns_base, thread_base, thread_words,
     nv, tv, ev, ns_auth, thread_auth, entry_base, egt) = _runtime_core_image(case)
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.core = core = ChurchCore(
        runtime_boot=True, memory_bytes=memory.ALLOCATION_BYTES)
    q = mem.inspect
    m.d.comb += [
        q.read.eq(core.dmem_rd_en), q.address.eq(core.dmem_addr),
        core.dmem_rd_valid.eq(q.rvalid & ~q.rerror),
        core.dmem_rd_data.eq(q.rdata),
        core.memory_reject.eq(q.ready & q.error | q.rvalid & q.rerror),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        reads = []

        async def tick():
            assert not ctx.get(core.dmem_wr_en)
            assert not ctx.get(core.ns_wr_en)
            assert not ctx.get(core.clist_wr_en)
            assert not ctx.get(mem.commit)
            if ctx.get(q.read):
                assert ctx.get(q.ready) and not ctx.get(q.error)
                reads.append(ctx.get(q.address))
            await ctx.tick()

        ctx.set(core.runtime_boot_namespace, root)
        ctx.set(core.runtime_boot_thread, thread)
        ctx.set(core.runtime_boot_binding_epoch, 9)
        ctx.set(core.runtime_boot_image_epoch, 9)
        ctx.set(core.runtime_boot_binding_valid, 1)
        # Verified metadata and the legacy boot pulse do not authorize START.
        ctx.set(core.boot_start, 1)
        for _ in range(5):
            await tick()
            assert ctx.get(core.boot_state) == BootState.IDLE
            assert not reads
        ctx.set(core.boot_start, 0)
        ctx.set(core.runtime_boot_start, 1)
        await tick()
        ctx.set(core.runtime_boot_start, 0)
        # Identity inputs are sampled by START, not repeatedly rediscovered.
        ctx.set(core.runtime_boot_namespace, 0)
        ctx.set(core.runtime_boot_thread, 0)
        ctx.set(core.imem_data, 0x27000001)
        ctx.set(core.imem_fetch_address, 4)
        ctx.set(core.imem_from_reset_rom, 1)
        ctx.set(core.imem_valid, 1)
        cancelled = False
        for _ in range(650):
            if case == "cancel_activation" and not cancelled and ctx.get(
                    core.boot_thread_validated) and not ctx.get(core.boot_marker_available):
                ctx.set(core.runtime_boot_image_epoch, 10)
                cancelled = True
            if ctx.get(core.fault_valid) or ctx.get(core.boot_thread_activated):
                break
            await tick()
        else:
            pytest.fail("Runtime core admission/activation timed out")
        assert not ctx.get(core.boot_complete), "final CALL is outside this slice"
        assert reads[:2] == [ns_base, ns_base]
        if case.startswith("bad_") or case == "cancel_activation":
            assert ctx.get(core.fault_valid)
            assert not ctx.get(core.boot_thread_activated)
            if case == "bad_home_version":
                assert ctx.get(core.fault) == FaultType.VERSION
            if case == "cancel_activation":
                assert cancelled
                before = [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
                for _ in range(20):
                    await tick()
                assert before == [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
            return
        assert not ctx.get(core.fault_valid)
        assert ctx.get(core.boot_namespace_admitted)
        assert ctx.get(core.boot_thread_validated)
        assert ctx.get(core.active_thread_owned)
        assert ctx.get(core.imem_addr) == 8
        assert [ctx.get(w) for w in core.debug_cr_words[15]] == [
            0x1a000001 | nv << 16, ns_base, ns_auth]
        assert [ctx.get(w) for w in core.debug_cr_words[12]] == [
            0x02000002 | tv << 16, thread_base, thread_auth]
        assert [ctx.get(w) for w in core.debug_cr_words[5]] == [
            0x32000002 | tv << 16, thread_base + 72,
            (thread_words - 63) | tv << 21]
        assert [ctx.get(w) for w in core.debug_cr_words[0]] == [
            egt, entry_base, (ev << 21) | 255]
        assert ctx.get(core.debug_dr_words[1]) == 0x12345678
        assert ctx.get(core.flags.as_value()) == 0xa
        assert ns_base + 20 * 16 in reads
        assert not ctx.get(core.boot_marker_available)

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("case,expected_fault", [
    ("relocated_32k", None), ("relocated_64k", None), ("full_128k", None),
    ("private_method", FaultType.PERM_E),
    ("method_bounds", FaultType.BOUNDS),
    ("untrusted_rom", FaultType.INVALID_OP),
])
def test_runtime_core_final_call_handoff(case, expected_fault):
    memory = module("candidate_memory")
    (words, root, thread, ns_base, thread_base, thread_words,
     nv, tv, ev, ns_auth, thread_auth, entry_base, egt) = _runtime_core_image(case)
    # Current CALL selector one reads a numeric LUMP-relative method offset.
    # Keep a real C-list so CR6 retains the entry identity after handoff.
    body = encode_turing(TuringOpcode.IADD, dr_dst=2, dr_src=0, imm=37)
    method = {"private_method": 0, "method_bounds": 3}.get(case, 2)
    words[entry_base // 4:entry_base // 4 + 3] = [
        (31 << 27) | (2 << 23) | (2 << 10) | 1, method, body,
    ]
    words[entry_base // 4 + 255] = egt
    original = tuple(words)
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.core = core = ChurchCore(
        runtime_boot=True, memory_bytes=memory.ALLOCATION_BYTES)
    rom_words = list(BOOT_PROGRAM[:3])
    rom_words[1] = 0x27000001
    m.submodules.rom = rom = BootRom(rom_words)
    previous_fetch = Signal(32, init=0xffffffff)
    rom_selected = Signal()
    fetch_enabled = Signal(init=1)
    source_rom = core.imem_addr < 16
    m.d.sync += [
        previous_fetch.eq(core.imem_addr),
        rom_selected.eq(source_rom),
    ]
    m.d.comb += [
        mem.cpu_enabled.eq(1),
        rom.addr.eq(core.imem_addr[2:12]),
        mem.fetch.address.eq(core.imem_addr),
        mem.fetch.read.eq(fetch_enabled & ~source_rom),
        core.imem_data.eq(Mux(rom_selected, rom.data, mem.fetch.rdata)),
        core.imem_fetch_address.eq(previous_fetch),
        core.imem_from_reset_rom.eq(
            rom_selected & ~(Const(case == "untrusted_rom") & (previous_fetch == 8))),
        core.imem_valid.eq(fetch_enabled & (previous_fetch == core.imem_addr) &
                           (rom_selected | (mem.fetch.rvalid & ~mem.fetch.rerror))),
    ]
    for port, address, read, write, data in (
        (mem.ns, core.ns_addr, core.ns_rd_en, core.ns_wr_en, core.ns_wr_data[:32]),
        (mem.clist, core.clist_addr, core.clist_rd_en,
         core.clist_wr_en, core.clist_wr_data),
        (mem.data, core.dmem_addr, core.dmem_rd_en,
         core.dmem_wr_en, core.dmem_wr_data),
    ):
        m.d.comb += [
            port.address.eq(address), port.read.eq(read),
            port.write.eq(write), port.wdata.eq(data),
        ]
    m.d.comb += [
        core.ns_rd_data.eq(Cat(mem.ns.rdata, Const(0, 96))),
        core.clist_rd_data.eq(mem.clist.rdata),
        core.dmem_rd_data.eq(mem.data.rdata),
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
        retired, commits, reads, fetched = [], [], [], []
        caps = thread_words - 12
        allowed_writes = {
            thread_base + 17 * 4,
            thread_base + (caps - 2) * 4,
            thread_base + (caps - 1) * 4,
        }

        async def tick():
            assert not ctx.get(core.ns_wr_en)
            assert not ctx.get(core.clist_wr_en)
            requests = 0
            for port in (mem.ns, mem.clist, mem.data):
                if ctx.get(port.read) or ctx.get(port.write):
                    requests += 1
                    assert ctx.get(port.ready) and not ctx.get(port.error)
            assert requests <= 1, "fixture must not lose simultaneous CPU requests"
            if ctx.get(mem.data.read):
                reads.append(ctx.get(mem.data.address))
            if ctx.get(mem.fetch.read) and ctx.get(mem.fetch.ready):
                assert not ctx.get(mem.fetch.error)
                fetched.append(ctx.get(mem.fetch.address))
            if ctx.get(core.dmem_wr_en):
                assert ctx.get(core.boot_thread_activated)
                assert ctx.get(core.dmem_addr) in allowed_writes
                assert ctx.get(core.dmem_write_granted)
            if ctx.get(mem.commit):
                assert ctx.get(mem.commit_source) == 2
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                assert address in allowed_writes
                commits.append((address, value))
            await ctx.tick()

        ctx.set(core.runtime_boot_namespace, root)
        ctx.set(core.runtime_boot_thread, thread)
        ctx.set(core.runtime_boot_binding_epoch, 9)
        ctx.set(core.runtime_boot_image_epoch, 9)
        ctx.set(core.runtime_boot_binding_valid, 1)
        for _ in range(5):
            await tick()
            assert ctx.get(core.boot_state) == BootState.IDLE
        ctx.set(core.runtime_boot_start, 1)
        await tick()
        ctx.set(core.runtime_boot_start, 0)
        # Later metadata inputs must not substitute another startup identity.
        ctx.set(core.runtime_boot_namespace, 0)
        ctx.set(core.runtime_boot_thread, 0)
        for _ in range(1400):
            if ctx.get(core.fault_valid):
                assert expected_fault is not None, (
                    case, ctx.get(core.fault), ctx.get(core.nia), retired)
                assert ctx.get(core.fault) == expected_fault
                assert not ctx.get(core.boot_complete)
                assert ctx.get(core.boot_thread_activated)
                assert not ctx.get(core.boot_marker_available)
                assert ctx.get(core.nia) == 8
                assert retired == [(4, 0x27000001)]
                assert not commits and not fetched
                # Keep the rejecting fetch stable until the core latches
                # its guarded-CALL error at this edge.
                await tick()
                ctx.set(fetch_enabled, 0)
                before = [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
                for _ in range(4):
                    await tick()
                    assert ctx.get(core.fault_valid)
                    assert ctx.get(core.fault) == expected_fault
                    assert not ctx.get(core.boot_complete)
                assert before == [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
                return
            if ctx.get(core.retire_valid):
                assert not ctx.get(core.retire_fault_valid)
                retired.append((ctx.get(core.retire_nia), ctx.get(core.retire_instr)))
                if ctx.get(core.retire_nia) == entry_base + 8:
                    assert expected_fault is None
                    assert ctx.get(core.boot_complete)
                    assert retired == [(4, 0x27000001), (8, 0x17000001),
                                       (entry_base + 8, body)]
                    # Retirement describes the upcoming commit edge. Removing
                    # valid before that edge would cancel the IADD write.
                    await tick()
                    ctx.set(fetch_enabled, 0)
                    assert ctx.get(core.debug_dr_words[2]) == 37
                    assert [ctx.get(w) for w in core.debug_cr_words[15]] == [
                        0x1a000001 | nv << 16, ns_base, ns_auth]
                    assert [ctx.get(w) for w in core.debug_cr_words[12]] == [
                        0x02000002 | tv << 16, thread_base, thread_auth]
                    assert [ctx.get(w) for w in core.debug_cr_words[6]] == [
                        egt, entry_base + 255 * 4, (ev << 21)]
                    assert [ctx.get(w) for w in core.debug_cr_words[14]] == [
                        0x42000014 | ev << 16, entry_base + 4, (ev << 21) | 1]
                    assert ctx.get(core.active_thread_base) == thread_base
                    assert ctx.get(core.active_thread_owned)
                    assert not ctx.get(core.boot_marker_available)
                    assert [address for address, _ in commits] == [
                        thread_base + (caps - 2) * 4,
                        thread_base + (caps - 1) * 4,
                        thread_base + 17 * 4,
                    ]
                    assert commits[0][1] == egt
                    # Read back physical RAM, not the unchanged initialization list.
                    expected_words = {
                        ns_base + offset: original[(ns_base + offset) // 4]
                        for offset in range(0, 48, 4)
                    }
                    expected_words.update({
                        entry_base + offset: original[(entry_base + offset) // 4]
                        for offset in (0, 4, 8, 255 * 4)
                    })
                    expected_words.update(dict(commits))
                    for address, value in expected_words.items():
                        ctx.set(mem.inspect.address, address)
                        ctx.set(mem.inspect.read, 1)
                        await tick()
                        assert ctx.get(mem.inspect.rvalid)
                        assert not ctx.get(mem.inspect.rerror)
                        assert ctx.get(mem.inspect.rdata) == value
                    ctx.set(mem.inspect.read, 0)
                    assert ns_base + 20 * 16 in reads
                    assert entry_base + 4 in reads
                    assert entry_base + 8 in fetched
                    return
            await tick()
        pytest.fail(("Runtime final CALL timed out", case, retired, ctx.get(core.nia)))

    sim.add_testbench(bench)
    sim.run()
