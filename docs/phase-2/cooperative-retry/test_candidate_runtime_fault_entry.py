"""Runtime recovery controller plus metadata validator and synchronous RAM.

The fixture supplies frozen fault inputs/exclusive custody and acknowledges
evidence and activation. No ChurchCore/CHANGE executes here: activation request
and protocol completion are not proof of native continuation resumption.
Post-binding RAM corruption is deliberate negative-test injection only.
"""
import pytest
from amaranth import Module, Mux, Signal
from amaranth.sim import Simulator

from hardware.fault_entry import FaultEntry
from hardware.hw_types import FaultType
from hardware.integrity32 import integrity32
from candidate_test_support import module


@pytest.mark.parametrize("case", [
    "low", "high", "bad_binding", "boot_overlap", "metadata_overlap",
    "invalid_start", "epoch_before_write", "epoch_mid_save", "epoch_activation",
    "revoke_binding", "denied_stash", "denied_save", "denied_status",
    "read_failure", "activation_fault", "lose_custody",
])
def test_runtime_recovery_controller(case):
    memory = module("candidate_memory")
    base, root_base, count = ((0x18000, 0x10004, 512) if case == "high"
                              else (0x3004, 0x1004, 256))
    source, source_count, source_version = 0x12000, 256, 11
    if case == "high":
        source = 0x8000
    nv, tv = 301, 419
    root_auth, boot_auth = (nv << 21) | 255, (tv << 21) | (count - 1)
    root = (0x02000001 | nv << 16) | root_base << 32 | root_auth << 64
    target = (0x02000002 | tv << 16) | base << 32 | boot_auth << 64
    source_gt, source_ns = 0x02000004 | source_version << 16, 0x020d0001
    source_auth = (source_version << 21) | (source_count - 1)
    caps, source_caps = count - 12, source_count - 12
    words = [0x51000000 | i for i in range(memory.ALLOCATION_BYTES // 4)]
    for slot, location, authority in [(1, root_base, root_auth), (2, base, boot_auth)]:
        a = root_base // 4 + slot * 4
        words[a:a + 4] = [location // 4, authority,
                          integrity32(location // 4, authority), 0]
    for location, size in [(base, count), (source, source_count)]:
        words[location // 4] = ((31 << 27) | ((size.bit_length() - 7) << 23) |
                                (32 << 10) | 0x20c)
    words[base // 4 + 17] = 0x50001000 | (caps - 7)
    words[base // 4 + caps - 6] = 0x4a090003
    words[base // 4 + caps - 5] = 0x50003000 | (caps - 5)
    words[base // 4 + caps] = 0x4a090003
    source_sto = source_caps - 3
    source_indicator = 0x50001000 | source_sto
    words[source // 4 + 17] = source_indicator
    initial = list(words)
    code_gt, code_base, pc, flags = 0x4a090003, 0x1c004, 0x1c010, 0xa
    crs = [0x02000010 + i for i in range(12)]
    drs = [0] + [0x12340000 + i for i in range(1, 16)]

    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = module("candidate_boot_metadata").CandidateBootMetadata()
    m.submodules.controller = ctl = FaultEntry(
        runtime_binding=True, memory_bytes=memory.ALLOCATION_BYTES)
    metadata_owner = Signal(init=1)
    inspect_read, poison, revoke, deny, drop = (Signal(name=n) for n in (
        "inspect_read", "poison_binding", "revoke_binding", "deny_write", "drop_response"))
    inspect_address = Signal(32)
    p, q, mp = mem.data, mem.inspect, metadata.mem
    m.d.comb += [
        mem.cpu_enabled.eq(~metadata_owner),
        q.read.eq(Mux(metadata_owner, mp.read, inspect_read)),
        q.address.eq(Mux(metadata_owner, mp.address, inspect_address)),
        mp.ready.eq(q.ready & metadata_owner), mp.error.eq(q.error & metadata_owner),
        mp.rvalid.eq(q.rvalid & metadata_owner), mp.rerror.eq(q.rerror & metadata_owner),
        mp.rdata.eq(q.rdata),
        ctl.binding_valid.eq(metadata.valid & ~revoke),
        ctl.binding_namespace.eq(Mux(poison, 0, metadata.bound_namespace)),
        ctl.binding_thread.eq(Mux(poison, 0, metadata.bound_thread)),
        ctl.binding_thread_words.eq(Mux(poison, 0, metadata.bound_thread_words)),
        ctl.binding_epoch.eq(metadata.bound_epoch), ctl.image_epoch.eq(metadata.image_epoch),
        p.address.eq(ctl.address), p.read.eq(ctl.read_en),
        p.write.eq(ctl.write_en & ~deny), p.wdata.eq(ctl.write_data),
        ctl.read_data.eq(p.rdata), ctl.read_valid.eq(p.rvalid & ~p.rerror & ~drop),
        ctl.write_granted.eq(p.write & p.ready & ~p.error &
                             mem.commit & (mem.commit_source == 2)),
        # This acknowledgement is fixture-driven, not external evidence storage.
        ctl.evidence_captured.eq(ctl.evidence_ready),
    ]
    for i in range(9):
        m.d.comb += ctl.binding_words[i].eq(Mux(poison, 0, metadata.bound_words[i]))
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        commits, checked = [], []
        requests = 0
        started = False
        stash = [(base + (caps + 1) * 4, source_gt),
                 (base + (caps + 2) * 4, source_ns),
                 (base + 8, 7), (base + 12, pc), (base + 20, 0xf7000000),
                 (base + 16, 0), (base + 24, 0)]
        save = [(source + (source_caps + i) * 4, value) for i, value in enumerate(crs)]
        save += [
            (source + (source_sto - 1) * 4, code_gt),
            (source + source_sto * 4,
             (source_indicator & 0x1fff) | (3 << 13) | (flags << 28)),
            (source + 68, (source_sto - 2) | 0x1000 | flags << 28),
        ]
        save += [(source + (i + 1) * 4, value) for i, value in enumerate(drs)]
        status = [(base + 16, 1), (base + 24, 0)]
        expected = (stash + [(base + 16, 2), (base + 24, int(FaultType.THREAD_CONTEXT))]
                    if case == "denied_save" else stash + save + status)

        async def tick():
            nonlocal requests
            if ctx.get(p.read) or ctx.get(p.write):
                assert ctx.get(p.ready) and not ctx.get(p.error)
            if started and ctx.get(mem.commit):
                assert ctx.get(mem.commit_source) == 2
                event = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                assert event == expected[len(commits)]
                commits.append(event)
            if started and ctx.get(ctl.read_en) and not commits:
                checked.append(ctx.get(ctl.address))
            if started and ctx.get(ctl.activate):
                requests += 1
                assert ctx.get(ctl.bound_namespace) == root
                assert ctx.get(ctl.bound_thread) == target
            assert not ctx.get(mem.ns.write) and not ctx.get(mem.clist.write)
            await ctx.tick()

        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_verified, 1)
        ctx.set(metadata.image_epoch, 9)
        ctx.set(metadata.namespace, root)
        ctx.set(metadata.thread_gt, target & 0xffffffff)
        ctx.set(metadata.start, 1)
        await tick()
        ctx.set(metadata.start, 0)
        for _ in range(100):
            if ctx.get(metadata.done):
                break
            await tick()
        else:
            pytest.fail("Metadata binding timed out")
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        assert ctx.get(metadata.bound_thread) == target
        await tick()
        if case == "bad_binding":
            # Deliberately corrupt a seal after binding, without endorsing
            # mutation of a verified image in normal operation.
            address = root_base + 24
            initial[address // 4] ^= 1
            ctx.set(mem.maintenance, 1)
            ctx.set(mem.image.address, address)
            ctx.set(mem.image.wdata, initial[address // 4])
            ctx.set(mem.image.write, 1)
            await tick()
            ctx.set(mem.image.write, 0)
            ctx.set(mem.maintenance, 0)
        ctx.set(metadata_owner, 0)
        live_source = (base if case == "boot_overlap" else
                       root_base + 16 if case == "metadata_overlap" else source)
        ctx.set(ctl.thread, source_gt | live_source << 32 | source_auth << 64)
        ctx.set(ctl.namespace, source_ns | 0x5000 << 32 | (255 | 13 << 21) << 64)
        ctx.set(ctl.owned, 1)
        ctx.set(ctl.safe, 1)
        ctx.set(ctl.code_base, code_base)
        ctx.set(ctl.code_gt, code_gt)
        ctx.set(ctl.fault_code, 7)
        ctx.set(ctl.fault_address, pc)
        ctx.set(ctl.fault_instruction, 0xf7000000)
        ctx.set(ctl.flags, flags)
        for signal, value in zip(ctl.crs, crs):
            ctx.set(signal, value)
        for signal, value in zip(ctl.drs, drs):
            ctx.set(signal, value)
        if case == "invalid_start":
            ctx.set(revoke, 1)
        started = True
        ctx.set(ctl.start, 1)
        await tick()
        ctx.set(ctl.start, 0)
        ctx.set(poison, 1)  # Accepted binding must not follow changing data inputs.
        injected = False
        for _ in range(230):
            if not injected:
                cancel = (
                    case == "epoch_before_write" and ctx.get(ctl.write_en) and not commits or
                    case == "epoch_mid_save" and len(commits) == 10 or
                    case == "epoch_activation" and ctx.get(ctl.activate))
                if cancel:
                    ctx.set(metadata.image_epoch, 10)
                    injected = True
                elif case == "revoke_binding" and len(commits) == 3:
                    ctx.set(revoke, 1)
                    injected = True
                elif case == "lose_custody" and len(commits) == 3:
                    ctx.set(ctl.safe, 0)
                    injected = True
                elif case == "read_failure" and ctx.get(ctl.read_en):
                    ctx.set(drop, 1)
                    injected = True
                elif ctx.get(ctl.write_en):
                    address = ctx.get(ctl.address)
                    if ((case == "denied_stash" and len(commits) == 3) or
                        (case == "denied_save" and address == source + source_caps * 4) or
                        (case == "denied_status" and address == base + 16 and
                         ctx.get(ctl.write_data) == 1)):
                        ctx.set(deny, 1)
                        injected = True
            # A denied outgoing save still reports the existing save-error ABI.
            if case == "denied_save" and ctx.get(ctl.address) != source + source_caps * 4:
                ctx.set(deny, 0)
            if ctx.get(ctl.catastrophic) or ctx.get(ctl.done):
                break
            if ctx.get(ctl.activate):
                if case == "activation_fault":
                    ctx.set(ctl.activation_fault, 1)
                else:
                    ctx.set(ctl.activated, 1)  # Protocol fixture, not native CHANGE.
            await tick()
        else:
            pytest.fail("Recovery controller did not terminate")
        success = case in {"low", "high", "denied_save"}
        assert bool(ctx.get(ctl.done)) == success
        assert bool(ctx.get(ctl.catastrophic)) != success
        if success or case == "activation_fault":
            assert commits == expected
            assert requests == 1
            assert ctx.get(ctl.save_error) == (
                FaultType.THREAD_CONTEXT if case == "denied_save" else 0)
        else:
            assert requests == 0
            if case in {"bad_binding", "boot_overlap", "metadata_overlap",
                        "invalid_start", "epoch_before_write", "read_failure"}:
                assert not commits
            assert commits == expected[:len(commits)]
        if case not in {"bad_binding", "boot_overlap", "metadata_overlap", "invalid_start",
                        "read_failure"}:
            assert checked[:9] == [root_base + 16 + i * 4 for i in range(8)] + [base]
        # Commit the abort latch before trying to restore external conditions.
        if not success:
            await tick()
            ctx.set(ctl.safe, 1)
            ctx.set(revoke, 0)
            ctx.set(deny, 0)
            ctx.set(drop, 0)
            for _ in range(4):
                assert not ctx.get(ctl.read_en) and not ctx.get(ctl.write_en)
                assert not ctx.get(ctl.activate) and not ctx.get(ctl.done)
                assert ctx.get(ctl.catastrophic)
                await tick()

        # Actual RAM must contain exactly the accepted stores. In particular,
        # Boot CR0, retained frame, protected indicator and other homes survive.
        locations = set(range(base, base + count * 4, 4))
        locations.update(range(source, source + source_count * 4, 4))
        locations.update(range(root_base + 16, root_base + 48, 4))
        changes = dict(commits)
        for address in sorted(locations):
            ctx.set(inspect_address, address)
            ctx.set(inspect_read, 1)
            await tick()
            assert ctx.get(q.rvalid) and not ctx.get(q.rerror)
            assert ctx.get(q.rdata) == changes.get(address, initial[address // 4])
        ctx.set(inspect_read, 0)

    sim.add_testbench(bench)
    sim.run()
