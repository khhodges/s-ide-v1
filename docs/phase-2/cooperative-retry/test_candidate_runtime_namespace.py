"""Runtime Namespace geometry through real banked RAM and Thread admission.

The fixture supplies the controller's verified binding and holds memory stable
while readers run. It does not authenticate the controller, integrate ChurchCore,
or prove disjoint multi-Namespace allocation.
"""
from amaranth import Module, Mux, Signal
from amaranth.sim import Simulator

from hardware.ascending_namespace import AscendingNamespaceBootstrap
from hardware.boot_thread_validation import BootThreadValidation
from hardware.integrity32 import integrity32
from hardware.hw_types import FaultType
from candidate_test_support import module


def test_runtime_namespace_extent_binding_and_thread_admission():
    memory = module("candidate_memory")
    image = [0] * (memory.ALLOCATION_BYTES // 4)
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=image)
    m.submodules.metadata = metadata = module("candidate_boot_metadata").CandidateBootMetadata()
    m.submodules.namespace = ns = AscendingNamespaceBootstrap(
        memory.ALLOCATION_BYTES // 4, namespace_only=True, runtime_binding=True)
    m.submodules.thread = thread = BootThreadValidation(
        expected_guard=None, capacity_words=memory.ALLOCATION_BYTES // 4,
        runtime_binding=True)

    owner = Signal(2)  # 0 idle, 1 metadata validator, 2 Namespace reader, 3 Thread reader
    bad_namespace_binding = Signal()
    namespace_binding_override = Signal(96)
    revoke_namespace = Signal()
    epoch_skew = Signal()
    namespace_read_error = Signal()
    epoch = 1
    q = mem.inspect
    mp, np, tp = metadata.mem, ns, thread
    m.d.comb += [
        q.read.eq(Mux(owner == 1, mp.read, Mux(owner == 2, np.mem_rd_en,
                                               Mux(owner == 3, tp.mem_en, 0)))),
        q.address.eq(Mux(owner == 1, mp.address, Mux(owner == 2, np.mem_addr,
                                                     Mux(owner == 3, tp.mem_addr, 0)))),
        mp.ready.eq(q.ready & (owner == 1)), mp.error.eq(q.error & (owner == 1)),
        mp.rvalid.eq(q.rvalid & (owner == 1)),
        mp.rerror.eq(q.rerror & (owner == 1)), mp.rdata.eq(q.rdata),
        np.mem_valid.eq(q.rvalid & ~q.rerror & (owner == 2)),
        np.mem_data.eq(q.rdata),
        np.mem_error.eq(namespace_read_error |
                        ((q.ready & q.error) & (owner == 2)) |
                        ((q.rvalid & q.rerror) & (owner == 2))),
        np.binding_valid.eq(metadata.valid & ~revoke_namespace),
        np.binding_namespace.eq(Mux(bad_namespace_binding,
                                    namespace_binding_override,
                                    metadata.bound_namespace)),
        np.binding_epoch.eq(metadata.bound_epoch),
        np.image_epoch.eq(metadata.image_epoch + epoch_skew),
        tp.mem_valid.eq(q.rvalid & ~q.rerror & (owner == 3)),
        tp.mem_data.eq(q.rdata),
        tp.mem_error.eq((owner == 3) & (q.ready & q.error | q.rvalid & q.rerror)),
        tp.binding_valid.eq(ns.valid & ~revoke_namespace),
        tp.binding_namespace.eq(metadata.bound_namespace),
        tp.binding_thread.eq(metadata.bound_thread),
        tp.binding_epoch.eq(metadata.bound_epoch),
        tp.namespace_slots.eq(ns.slots),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        installed = {}
        reads = {1: [], 2: [], 3: []}

        def profile(base, extent_words, thread_base, thread_words, slots,
                    ns_version, thread_version, suspended=False,
                    header_override=None):
            root_gt = 0x02000001 | (ns_version << 16)
            thread_gt = 0x02000002 | (thread_version << 16)
            root_auth = (ns_version << 21) | (slots * 4 - 1)
            thread_auth = (thread_version << 21) | (thread_words - 1)
            root = root_gt | (base << 32) | (root_auth << 64)
            exponent = extent_words.bit_length() - 1 - 13
            header = ((31 << 27) | (exponent << 23) | (slots << 10) |
                      (1 << 8))
            if header_override is not None:
                header = header_override(header)
            thread_header = ((31 << 27) |
                             ((thread_words.bit_length() - 7) << 23) |
                             (32 << 10) | (2 << 8) | 12)
            caps = thread_words - 12
            root_egt, suspended_egt = 0x4a050003, 0x4a090004
            base_word = base // 4
            thread_word = thread_base // 4
            values = {
                base_word: header, base_word + 1: 0,
                base_word + 2: min(17, slots - 2), base_word + 3: 0,
                base_word + 4: base_word,
                base_word + 5: root_auth,
                base_word + 6: integrity32(base_word, root_auth),
                base_word + 7: 0,
                base_word + 8: thread_word,
                base_word + 9: thread_auth,
                base_word + 10: integrity32(thread_word, thread_auth),
                base_word + 11: 0,
                thread_word: thread_header,
                thread_word + 17: 0x1000 | (caps - (5 if suspended else 3)),
                thread_word + caps - 4: suspended_egt,
                thread_word + caps - 3: 0x1000 | (caps - 3),
                thread_word + caps - 2: root_egt,
                thread_word + caps - 1: 0x1000 | (0x7fff << 13) | (caps - 1),
                thread_word + caps: 0 if suspended else root_egt,
            }
            return dict(base=base, extent=extent_words, thread_base=thread_base,
                        thread_words=thread_words, slots=slots,
                        ns_version=ns_version, thread_version=thread_version,
                        root=root, thread_gt=thread_gt, root_auth=root_auth,
                        thread_auth=thread_auth, header=header,
                        thread_header=thread_header, caps=caps,
                        root_egt=root_egt, suspended_egt=suspended_egt,
                        suspended=suspended, values=values)

        async def tick():
            if ctx.get(q.read) and ctx.get(q.ready):
                selected = ctx.get(owner)
                address = ctx.get(q.address)
                assert selected in reads
                assert address % 4 == 0 and address < memory.ALLOCATION_BYTES
                reads[selected].append(address)
            assert not ctx.get(mp.write)
            assert not ctx.get(mem.cpu_enabled)
            if ctx.get(mem.commit):
                assert ctx.get(mem.maintenance)
            await ctx.tick()

        async def install(selected):
            nonlocal epoch, installed
            ctx.set(owner, 0)
            ctx.set(metadata.held, 1)
            ctx.set(metadata.image_verified, 0)
            epoch += 1
            ctx.set(metadata.image_epoch, epoch)
            ctx.set(mem.maintenance, 1)
            updated = selected["values"]
            addresses = set(installed) | set(updated)
            for address in sorted(addresses):
                value = updated.get(address, 0)
                if installed.get(address, 0) == value:
                    continue
                ctx.set(mem.image.address, address * 4)
                ctx.set(mem.image.wdata, value)
                ctx.set(mem.image.write, 1)
                assert ctx.get(mem.image.ready) and not ctx.get(mem.image.error)
                await tick()
            ctx.set(mem.image.write, 0)
            ctx.set(mem.maintenance, 0)
            installed = dict(updated)
            ctx.set(metadata.image_verified, 1)
            await tick()

        async def bind_metadata(selected):
            ctx.set(owner, 1)
            ctx.set(metadata.namespace, selected["root"])
            ctx.set(metadata.thread_gt, selected["thread_gt"])
            ctx.set(metadata.start, 1)
            await tick()
            ctx.set(metadata.start, 0)
            for _ in range(100):
                if ctx.get(metadata.done):
                    break
                await tick()
            else:
                raise AssertionError("Runtime identity binding timed out")
            assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
            assert ctx.get(metadata.bound_epoch) == epoch
            await tick()

        async def run_namespace(selected, error=0, *, mismatch=False, cancel=False,
                                read_error=False):
            ctx.set(owner, 2)
            ctx.set(np.start, 1)
            if mismatch:
                ctx.set(bad_namespace_binding, 1)
                ctx.set(namespace_binding_override, selected["root"] ^ (1 << 64))
            else:
                ctx.set(bad_namespace_binding, 0)
            ctx.set(revoke_namespace, 0)
            ctx.set(epoch_skew, 0)
            ctx.set(namespace_read_error, int(read_error))
            first = len(reads[2])
            await tick()
            ctx.set(np.start, 0)
            if cancel:
                for _ in range(100):
                    if ctx.get(np.mem_rd_en):
                        await tick()  # RAM response is now outstanding
                        break
                    await tick()
                else:
                    raise AssertionError("Namespace reader did not issue a RAM request")
                ctx.set(epoch_skew, 1)
            for _ in range(100):
                if ctx.get(np.done) or ctx.get(np.fault):
                    break
                await tick()
            else:
                raise AssertionError("Runtime Namespace admission timed out")
            assert ctx.get(np.error) == error
            assert bool(ctx.get(np.done)) == (error == 0)
            assert bool(ctx.get(np.fault)) == (error != 0)
            if error:
                assert not ctx.get(np.valid)
                assert ctx.get(np.slots) == 0
                assert ctx.get(np.namespace_base_byte) == 0
                assert ctx.get(np.namespace_extent_words) == 0
                assert ctx.get(np.bound_epoch) == 0
            else:
                assert ctx.get(np.valid)
                assert ctx.get(np.slots) == selected["slots"]
                assert ctx.get(np.namespace_base_byte) == selected["base"]
                assert ctx.get(np.namespace_extent_words) == selected["extent"]
                assert ctx.get(np.bound_epoch) == epoch
                assert reads[2][first:] == [
                    selected["base"] + offset
                    for offset in range(0, 32, 4)
                    for _ in range(2)
                ]
            await tick()
            assert not ctx.get(np.done)
            ctx.set(bad_namespace_binding, 0)
            ctx.set(epoch_skew, 0)
            ctx.set(namespace_read_error, 0)
            return not error

        async def run_thread(selected, suspended):
            ctx.set(owner, 3)
            ctx.set(thread.start, 1)
            await tick()
            ctx.set(thread.start, 0)
            first = len(reads[3])
            for _ in range(150):
                if ctx.get(thread.done) or ctx.get(thread.fault):
                    break
                await tick()
            else:
                raise AssertionError("Runtime Thread admission timed out")
            assert ctx.get(thread.done) and not ctx.get(thread.fault)
            assert ctx.get(thread.base_word) == selected["thread_base"] // 4
            assert ctx.get(thread.authority) == selected["thread_auth"]
            assert ctx.get(thread.header) == selected["thread_header"]
            assert bool(ctx.get(thread.resume)) == suspended
            expected_egt = selected["suspended_egt"] if suspended else selected["root_egt"]
            assert ctx.get(thread.entry_gt) == expected_egt
            stack = selected["caps"] - (5 if suspended else 3)
            assert ctx.get(thread.indicator) == 0x1000 | stack
            assert reads[3][first:first + 8] == [
                selected["base"] + 32 + offset
                for offset in range(0, 16, 4)
                for _ in range(2)
            ]
            await tick()

        # A 32 KiB extent starts at a base not aligned to its own size. This
        # intentionally proves that no unapproved power-of-two base alignment
        # rule was added.
        profiles = [
            profile(0x1800, 8192, 0x3000, 256, 64, 7, 11),
            profile(0x9000, 16384, 0xA000, 512, 96, 23, 37, True),
            profile(0, 32768, 0x4000, 1024, 128, 41, 53),
        ]
        ctx.set(metadata.image_epoch, epoch)
        for selected in profiles:
            await install(selected)
            await bind_metadata(selected)
            assert await run_namespace(selected)
            await run_thread(selected, selected["suspended"])

        # Malformed geometry remains rejected after a valid controller binding.
        geometry_profiles = [
            (lambda h: h ^ (1 << 27), 1),  # marker
            (lambda h: (h & ~(15 << 23)) | (3 << 23), 2),  # exceeds RAM
            (lambda h: (h & ~(8191 << 10)) | (32 << 10), 2),  # authority mismatch
        ]
        for mutate, error in geometry_profiles:
            bad = profile(0x1800, 8192, 0x3000, 256, 64, 7, 11,
                          header_override=mutate)
            await install(bad)
            await bind_metadata(bad)
            assert not await run_namespace(bad, error)

        # The sealed self-descriptor and header agree on this table, but the
        # declared table footprint exceeds the Namespace's 32 KiB extent.
        too_many_slots = profile(0x1800, 8192, 0x3000, 256, 2050, 7, 11)
        await install(too_many_slots)
        await bind_metadata(too_many_slots)
        assert not await run_namespace(too_many_slots, 2)

        # The Namespace reader independently matches its frozen root identity.
        valid = profiles[0]
        await install(valid)
        await bind_metadata(valid)
        assert not await run_namespace(valid, 2, mismatch=True)

        # A read error and a generation change while a banked read is pending
        # both fail closed without publishing partial metadata.
        await install(valid)
        await bind_metadata(valid)
        assert not await run_namespace(valid, 7, read_error=True)
        await bind_metadata(valid)
        assert not await run_namespace(valid, 6, cancel=True)

    sim.add_testbench(bench)
    sim.run()
