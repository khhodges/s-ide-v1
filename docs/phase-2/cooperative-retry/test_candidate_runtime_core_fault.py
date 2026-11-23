"""Native runtime Boot -> CHANGE -> fault -> retained Boot continuation.

Metadata admission and every context write use synchronous CandidateMemory.
Only image-verification/custody preconditions and evidence acknowledgement are
fixture-supplied. Neither activation completion nor recovery PCs are injected.
This is architecture evidence, not installer, checked-wrapper or board proof.
"""
import pytest
from amaranth import Cat, Const, Module, Mux, Signal
from amaranth.sim import Simulator

from hardware.boot_rom import BOOT_PROGRAM, BootRom, encode_turing
from hardware.core import ChurchCore
from hardware.hw_types import BootState, FaultType, TuringOpcode
from hardware.integrity32 import integrity32
from candidate_test_support import module
from test_candidate_runtime_core_boot import _runtime_core_image


@pytest.mark.parametrize("case", [
    "relocated_32k", "full_128k", "cancel_activation",
    "v2_256", "v2_512", "v2_cancel_activation",
    "v2_small", "v2_relocated", "v2_relocated_cancel_activation",
])
def test_runtime_core_fault_continuation(case):
    memory = module("candidate_memory")
    v2 = case.startswith("v2_")
    cancel_activation = case.endswith("cancel_activation")
    if v2:
        import struct
        from hardware.test_genesis_runtime_image import image
        from shared.genesis_image import image_metadata

        boot_words = 512 if case == "v2_512" else 256
        ns_base = 32768 if "relocated" in case else 0
        ns_words = 8192 if ("relocated" in case or case == "v2_small") else 32768
        raw = image(thread_words=boot_words, namespace_base=ns_base,
                    namespace_words=ns_words)
        words = list(struct.unpack("<32768I", raw))
        prepared = image_metadata(raw, namespace_base=ns_base)
        root = int(prepared["boot_namespace"], 16)
        boot_base, entry_base = ns_base + 64, words[ns_base // 4 + 4]
        thread = (prepared["boot_thread_gt"] | boot_base << 32 |
                  words[ns_base // 4 + ns_words - 7] << 64)
        egt = words[entry_base // 4 + 255]
    else:
        (words, root, thread, ns_base, boot_base, boot_words,
         nv, tv, ev, ns_auth, thread_auth, entry_base, egt) = _runtime_core_image(case)
    source_base, source_code, source_words = 0x14000, 0x1d000, 256
    sv, cv = 37, 91
    source_gt, source_egt = 0x02000004 | sv << 16, 0x4a000015 | cv << 16
    source_auth = sv << 21 | (source_words - 1)
    caps, source_caps = boot_words - 12, source_words - 12

    def descriptor(slot, base, authority):
        i = (ns_base // 4 + ns_words - (slot + 1) * 4 if v2
             else ns_base // 4 + slot * 4)
        words[i:i + 4] = [base // 4, authority, integrity32(base // 4, authority), 0]

    descriptor(4, source_base, source_auth)
    descriptor(21, source_code, cv << 21 | 255)
    body = encode_turing(TuringOpcode.IADD, dr_dst=7, dr_src=0, imm=91)
    # The retained continuation is created by native CHANGE, not preselected
    # by fault recovery. Restarting the method repeats LOAD/CHANGE and cannot
    # accidentally count as executing this continuation.
    words[entry_base // 4:entry_base // 4 + 5] = [
        (31 << 27) | (2 << 23) | (4 << 10) | 2,
        2, 0x070b0010, 0x27008000, body,
    ]
    words[entry_base // 4 + 254:entry_base // 4 + 256] = [egt, source_gt]
    s = source_base // 4
    words[s] = (31 << 27) | (2 << 23) | (32 << 10) | 0x20c
    words[s + 17] = 0x1000 | (source_caps - 3)
    words[s + source_caps - 2:s + source_caps + 1] = [
        source_egt, 0x1000 | (source_caps - 1), source_egt,
    ]
    words[source_code // 4] = (31 << 27) | (2 << 23) | (1 << 10) | 1
    words[source_code // 4 + 1] = 0xf7000000  # Deliberate real invalid opcode.
    words[source_code // 4 + 255] = source_egt
    original = tuple(words)

    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = module("candidate_boot_metadata").CandidateBootMetadata()
    m.submodules.core = core = ChurchCore(
        runtime_boot=True, runtime_fault_recovery=True,
        runtime_namespace_v2=v2,
        memory_bytes=memory.ALLOCATION_BYTES)
    rom_words = list(BOOT_PROGRAM[:3])
    rom_words[1] = 0x27000001
    m.submodules.rom = rom = BootRom(rom_words)
    metadata_owner = Signal(init=1)
    poison, fetch_enabled, inspect_read = Signal(), Signal(init=1), Signal()
    inspect_address = Signal(32)
    previous_fetch = Signal(32, init=0xffffffff)
    rom_selected = Signal()
    source_rom = core.imem_addr < 16
    m.d.sync += [
        previous_fetch.eq(core.imem_addr), rom_selected.eq(source_rom),
    ]
    q, mp = mem.inspect, metadata.mem
    m.d.comb += [
        q.read.eq(Mux(metadata_owner, mp.read, inspect_read)),
        q.address.eq(Mux(metadata_owner, mp.address, inspect_address)),
        mp.ready.eq(q.ready & metadata_owner), mp.error.eq(q.error & metadata_owner),
        mp.rvalid.eq(q.rvalid & metadata_owner), mp.rerror.eq(q.rerror & metadata_owner),
        mp.rdata.eq(q.rdata),
        core.runtime_boot_binding_valid.eq(metadata.valid),
        core.runtime_boot_namespace.eq(Mux(poison, 0, metadata.bound_namespace)),
        core.runtime_boot_thread.eq(Mux(poison, 0, metadata.bound_thread)),
        core.runtime_boot_binding_epoch.eq(metadata.bound_epoch),
        core.runtime_boot_image_epoch.eq(metadata.image_epoch),
        mem.cpu_enabled.eq(~metadata_owner),
        rom.addr.eq(core.imem_addr[2:12]),
        mem.fetch.address.eq(core.imem_addr),
        mem.fetch.read.eq(fetch_enabled & ~metadata_owner & ~source_rom),
        core.imem_data.eq(Mux(rom_selected, rom.data, mem.fetch.rdata)),
        core.imem_fetch_address.eq(previous_fetch),
        core.imem_from_reset_rom.eq(rom_selected),
        core.imem_valid.eq(
            fetch_enabled & ~core.fault_entry_active & ~metadata_owner &
            (previous_fetch == core.imem_addr) &
            (rom_selected | (mem.fetch.rvalid & ~mem.fetch.rerror))),
        core.fault_memory_safe.eq(1),
        core.fault_evidence_captured.eq(core.fault_evidence_ready),
    ]
    for i in range(9):
        m.d.comb += core.runtime_boot_binding_words[i].eq(
            Mux(poison, 0, metadata.bound_words[i]))
    for port, address, read, write, data in (
        (mem.ns, core.ns_addr, core.ns_rd_en, core.ns_wr_en, core.ns_wr_data[:32]),
        (mem.clist, core.clist_addr, core.clist_rd_en, core.clist_wr_en, core.clist_wr_data),
        (mem.data, core.dmem_addr, core.dmem_rd_en, core.dmem_wr_en, core.dmem_wr_data),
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
        core.dmem_write_granted.eq(
            mem.data.write & mem.data.ready & ~mem.data.error &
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
        commits, retired, recovery_reads = [], [], []
        fault_seen, completed, cancelled = False, False, False
        snapshot, frame_addresses = {}, ()
        recovery_start = None
        source_namespace = None
        source_descriptor = (ns_base + ns_words * 4 - 5 * 16 if v2
                             else ns_base + 4 * 16)
        source_authority_address = source_descriptor + 4

        async def tick():
            assert not ctx.get(core.ns_wr_en) and not ctx.get(core.clist_wr_en)
            requests = 0
            for port in (mem.ns, mem.clist, mem.data):
                if ctx.get(port.read) or ctx.get(port.write):
                    requests += 1
                    assert ctx.get(port.ready) and not ctx.get(port.error)
            assert requests <= 1
            if ctx.get(mem.commit):
                assert ctx.get(mem.commit_source) == 2
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                if address == source_authority_address:
                    # Normal startup LOAD performs this G-bit writeback even
                    # when G is already clear. Permit only the exact word and
                    # value before the deliberate fault, not arbitrary NS writes.
                    assert not fault_seen
                    assert value == source_auth
                else:
                    assert (boot_base <= address < boot_base + boot_words * 4 or
                            source_base <= address < source_base + source_words * 4)
                commits.append((address, value))
            if (fault_seen and ctx.get(core.fault_entry_active) and
                    not ctx.get(core.fault_source_frozen) and ctx.get(core.dmem_rd_en)):
                recovery_reads.append(ctx.get(core.dmem_addr))
            if fault_seen:
                assert ctx.get(core.boot_state) == BootState.COMPLETE
                assert not ctx.get(core.boot_marker_available)
            await ctx.tick()

        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_verified, 1)
        ctx.set(metadata.image_epoch, 9)
        ctx.set(metadata.namespace, root)
        ctx.set(metadata.thread_gt, thread & 0xffffffff)
        ctx.set(metadata.start, 1)
        await tick()
        ctx.set(metadata.start, 0)
        for _ in range(100):
            if ctx.get(metadata.done):
                break
            await tick()
        else:
            pytest.fail("Metadata admission timed out")
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        ctx.set(metadata_owner, 0)
        ctx.set(core.runtime_boot_start, 1)
        await tick()
        ctx.set(core.runtime_boot_start, 0)
        ctx.set(metadata.held, 0)
        ctx.set(poison, 1)  # No later live identity/word substitution.

        for cycle in range(6000):
            if ctx.get(core.retire_valid):
                pc = ctx.get(core.retire_nia)
                if ctx.get(core.retire_fault_valid):
                    assert not fault_seen, (case, cycle, ctx.get(core.fault), retired)
                    assert pc == source_code + 4, {
                        "case": case, "cycle": cycle, "pc": hex(pc),
                        "fault": ctx.get(core.fault),
                        "boot_state": ctx.get(core.boot_state),
                        "namespace_stage": ctx.get(core.boot_namespace_admitted),
                        "thread_stage": ctx.get(core.boot_thread_validated),
                        "activation_stage": ctx.get(core.boot_thread_activated),
                        "boot_fault_slot": ctx.get(core.boot_fault_slot),
                        "cr15": [hex(ctx.get(w)) for w in core.debug_cr_words[15]],
                        "cr12": [hex(ctx.get(w)) for w in core.debug_cr_words[12]],
                        "retired": retired,
                    }
                    assert ctx.get(core.fault) == FaultType.INVALID_OP
                    assert ctx.get(core.active_thread_slot) == 4
                    assert ctx.get(core.active_thread_base) == source_base
                    assert ctx.get(core.debug_cr_words[12][0]) == source_gt
                    assert (ctx.get(core.debug_cr_words[6][0]) & 0x87ffffff
                            ) == (source_egt & 0x87ffffff)
                    assert ctx.get(core.debug_cr_words[6][1]) == source_code + 255 * 4
                    source_namespace = ctx.get(core.debug_cr_words[15][0])
                    fault_seen = True
                    recovery_start = len(commits)
                    snapshot = dict(commits)
                    indicator_address = boot_base + 68
                    indicator = snapshot.get(
                        indicator_address, original[indicator_address // 4])
                    sto = indicator & 0xfff
                    frame_addresses = (
                        boot_base + (sto + 1) * 4, boot_base + (sto + 2) * 4,
                        boot_base + caps * 4,
                    )
                    assert (snapshot[frame_addresses[1]] >> 13) & 0x7fff == 3
                else:
                    retired.append(pc)
                    if pc == entry_base + 16:
                        assert fault_seen and completed and not cancelled
                        assert retired.count(entry_base + 8) == 1
                        assert retired.count(entry_base + 12) == 1
                        assert ctx.get(core.debug_cr_words[12][0]) == thread & 0xffffffff
                        assert ctx.get(core.active_thread_base) == boot_base
                        assert ctx.get(core.active_thread_owned)
                        assert ctx.get(core.debug_cr_words[1][0]) == source_gt
                        assert ctx.get(core.debug_cr_words[1][1]) == source_base
                        assert ctx.get(core.debug_cr_words[2][0]) == source_namespace
                        assert ctx.get(core.debug_dr_words[1]) == FaultType.INVALID_OP
                        assert ctx.get(core.debug_dr_words[2]) == source_code + 4
                        assert ctx.get(core.debug_dr_words[3]) == 1
                        assert ctx.get(core.debug_dr_words[4]) == 0xf7000000
                        assert ctx.get(core.debug_dr_words[5]) == 0
                        await tick()  # Commit the actual IADD, then stop fetch.
                        ctx.set(fetch_enabled, 0)
                        assert ctx.get(core.debug_dr_words[7]) == 91
                        break
            if ctx.get(core.fault_entry_done):
                assert fault_seen
                assert ctx.get(core.imem_addr) == entry_base + 16
                completed = True  # From real CHANGE; no fixture completion input.
            if cancel_activation and len(recovery_reads) >= 2 and not cancelled:
                assert fault_seen and not completed
                ctx.set(metadata.image_epoch, 10)
                cancelled = True
            if ctx.get(core.fault_catastrophic):
                assert cancel_activation and cancelled
                assert not completed and entry_base + 16 not in retired
                await tick()  # Latch cancellation before checking stability.
                ctx.set(fetch_enabled, 0)
                registers = [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
                before = len(commits)
                for _ in range(12):
                    assert ctx.get(core.fault_catastrophic)
                    assert not ctx.get(core.fault_entry_done)
                    assert not ctx.get(core.retire_valid)
                    assert not ctx.get(core.dmem_rd_en) and not ctx.get(core.dmem_wr_en)
                    assert not ctx.get(core.ns_rd_en) and not ctx.get(core.clist_rd_en)
                    await tick()
                assert before == len(commits)
                assert registers == [[ctx.get(w) for w in cr] for cr in core.debug_cr_words]
                break
            await tick()
        else:
            pytest.fail(("Native runtime recovery timed out", case, retired,
                         ctx.get(core.nia), ctx.get(core.fault)))
        assert fault_seen and (completed != cancelled)
        assert [(address, value) for address, value in commits
                if address == source_authority_address] == [
                    (source_authority_address, source_auth)]
        recovery = commits[recovery_start:]
        assert recovery[0] == (boot_base + (caps + 1) * 4, source_gt)
        assert recovery[1] == (boot_base + (caps + 2) * 4, source_namespace)
        assert all(address not in frame_addresses for address, _ in recovery)
        assert any(source_base <= address < source_base + source_words * 4
                   for address, _ in recovery)
        changes = dict(commits)
        locations = set(frame_addresses)
        locations.update(range(ns_base, ns_base + (64 if v2 else 48), 4))
        if v2:
            locations.update(range(ns_base + ns_words * 4 - 32,
                                   ns_base + ns_words * 4, 4))
        locations.update(range(source_descriptor, source_descriptor + 16, 4))
        locations.update(address for address, _ in recovery)
        for address in sorted(locations):
            ctx.set(inspect_address, address)
            ctx.set(inspect_read, 1)
            await tick()
            assert ctx.get(q.rvalid) and not ctx.get(q.rerror)
            assert ctx.get(q.rdata) == changes.get(address, original[address // 4])
            if address in frame_addresses:
                assert ctx.get(q.rdata) == snapshot.get(address, original[address // 4])
        ctx.set(inspect_read, 0)

    sim.add_testbench(bench)
    sim.run()
