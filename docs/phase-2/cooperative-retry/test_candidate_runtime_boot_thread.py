"""Runtime binding into the existing Thread reader, not ChurchCore activation.

The fixture supplies controller approval/verification, arbitrates inspection,
and may deliberately corrupt RAM after binding for negative tests. RAM reads
are always synchronous CandidateMemory responses, never harness-supplied data.
Namespace-header admission, write custody and controller authentication are
outside this composition, as are executing or restoring a Thread.
"""
from amaranth import Module, Mux, Signal
from amaranth.sim import Simulator

from hardware.boot_thread_validation import BootThreadValidation
from hardware.hw_types import FaultType
from hardware.integrity32 import integrity32
from candidate_test_support import module


def test_runtime_boot_thread_frames_relocation_binding_and_cancellation():
    memory = module("candidate_memory")
    image = [0] * (memory.ALLOCATION_BYTES // 4)

    def profile(base, thread_base, count, slots, ns_version, thread_version, suspended):
        auth = (ns_version << 21) | (slots * 4 - 1)
        thread_auth = (thread_version << 21) | (count - 1)
        root = (0x02000001 | ns_version << 16) | base << 32 | auth << 64
        entry = 0x02000002 | thread_version << 16
        header = (31 << 27) | ((count.bit_length() - 7) << 23) | (32 << 10) | (2 << 8) | 12
        caps = count - 12
        root_egt, suspended_egt = 0x4a050003, 0x4a090004
        descriptor = [
            base // 4, auth, integrity32(base // 4, auth), 0,
            thread_base // 4, thread_auth, integrity32(thread_base // 4, thread_auth), 0,
        ]
        image[base // 4 + 4:base // 4 + 12] = descriptor
        t = thread_base // 4
        image[t] = header
        image[t + 17] = 0x1000 | (caps - (5 if suspended else 3))
        image[t + caps - 4] = suspended_egt
        image[t + caps - 3] = 0x1000 | (caps - 3)
        image[t + caps - 2] = root_egt
        image[t + caps - 1] = 0x1000 | (0x7fff << 13) | (caps - 1)
        image[t + caps] = 0 if suspended else root_egt
        return dict(base=base, thread_base=thread_base, count=count, caps=caps,
                    root=root, entry=entry, thread_auth=thread_auth,
                    header=header, root_egt=root_egt, suspended_egt=suspended_egt)

    a = profile(0x1000, 0x3000, 256, 64, 7, 11, False)
    b = profile(0x18000, 0x1c000, 512, 128, 23, 37, True)
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=image)
    m.submodules.metadata = metadata = module("candidate_boot_metadata").CandidateBootMetadata()
    m.submodules.thread = u = BootThreadValidation(
        expected_guard=None, capacity_words=memory.ALLOCATION_BYTES // 4, runtime_binding=True)
    thread_owner, poison_inputs, revoke, epoch_skew, read_error = (
        Signal(name=n) for n in
        ("thread_owner", "poison_inputs", "revoke", "epoch_skew", "read_error"))
    p, q = metadata.mem, mem.inspect
    m.d.comb += [
        q.read.eq(Mux(thread_owner, u.mem_en, p.read)),
        q.address.eq(Mux(thread_owner, u.mem_addr, p.address)),
        p.ready.eq(q.ready & ~thread_owner), p.error.eq(q.error & ~thread_owner),
        p.rvalid.eq(q.rvalid & ~thread_owner), p.rerror.eq(q.rerror & ~thread_owner),
        p.rdata.eq(q.rdata),
        u.mem_valid.eq(q.rvalid & ~q.rerror & thread_owner),
        u.mem_data.eq(q.rdata),
        u.mem_error.eq(thread_owner & ((q.ready & q.error) |
                                      (q.rvalid & q.rerror) | read_error)),
        u.binding_valid.eq(metadata.valid & ~revoke),
        u.binding_namespace.eq(Mux(poison_inputs, 0, metadata.bound_namespace)),
        u.binding_thread.eq(Mux(poison_inputs, 0, metadata.bound_thread)),
        u.binding_epoch.eq(metadata.bound_epoch + epoch_skew),
        # The upstream Namespace reader will supply this in core integration.
        # Here derive table slots from the validated self-descriptor authority;
        # this is not a claim to have admitted the Namespace metadata header.
        u.namespace_slots.eq(Mux(
            poison_inputs, 0, (metadata.bound_namespace[64:85] + 1) >> 2)),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        epoch = 1
        reads = []

        async def tick():
            if ctx.get(q.read):
                assert ctx.get(q.ready) and not ctx.get(q.error)
                address = ctx.get(q.address)
                assert address % 4 == 0 and address < memory.ALLOCATION_BYTES
                if ctx.get(thread_owner):
                    reads.append(address)
            assert not ctx.get(mem.cpu_enabled)
            assert not ctx.get(p.write) and not ctx.get(q.write)
            assert not ctx.get(mem.commit) or ctx.get(mem.maintenance)
            await ctx.tick()

        async def bind(selected):
            ctx.set(thread_owner, 0)
            ctx.set(poison_inputs, 0)
            ctx.set(revoke, 0)
            ctx.set(epoch_skew, 0)
            ctx.set(read_error, 0)
            ctx.set(metadata.image_verified, 1)
            ctx.set(metadata.namespace, selected["root"])
            ctx.set(metadata.thread_gt, selected["entry"])
            ctx.set(metadata.start, 1)
            await tick()
            ctx.set(metadata.start, 0)
            for _ in range(100):
                if ctx.get(metadata.done):
                    break
                await tick()
            else:
                raise AssertionError("Metadata binding timed out")
            assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
            assert ctx.get(metadata.bound_epoch) == epoch
            await tick()
            ctx.set(thread_owner, 1)

        async def start():
            ctx.set(u.start, 1)
            await tick()
            ctx.set(u.start, 0)

        async def finish(error=0):
            for _ in range(150):
                if ctx.get(u.done) or ctx.get(u.fault):
                    break
                await tick()
            else:
                raise AssertionError("Runtime Thread admission timed out")
            assert ctx.get(u.fault_type) == error
            assert bool(ctx.get(u.done)) == (error == 0)
            assert bool(ctx.get(u.fault)) == (error != 0)
            if error:
                assert ctx.get(u.base_word) == ctx.get(u.authority) == 0
                assert ctx.get(u.header) == ctx.get(u.indicator) == ctx.get(u.entry_gt) == 0
                assert not ctx.get(u.resume)
            await tick()
            assert not ctx.get(u.done) and not ctx.get(u.fault)

        async def accept(selected, suspended):
            await bind(selected)
            first = len(reads)
            await start()
            # Live sideband changes after acceptance are not a new binding.
            ctx.set(poison_inputs, 1)
            await finish()
            ctx.set(poison_inputs, 0)
            assert ctx.get(u.base_word) == selected["thread_base"] // 4
            assert ctx.get(u.authority) == selected["thread_auth"]
            assert ctx.get(u.header) == selected["header"]
            assert bool(ctx.get(u.resume)) == suspended
            egt = selected["suspended_egt" if suspended else "root_egt"]
            assert ctx.get(u.entry_gt) == egt
            sto = selected["caps"] - (5 if suspended else 3)
            assert ctx.get(u.indicator) == 0x1000 | sto
            base, thread_base = selected["base"], selected["thread_base"]
            expected = [base + 32 + i * 4 for i in range(4)] + [
                thread_base, thread_base + 17 * 4,
                thread_base + (sto + 1) * 4, thread_base + (sto + 2) * 4,
            ]
            if not suspended:
                expected.append(thread_base + selected["caps"] * 4)
            # The existing reader offers each address until its armed response.
            assert list(dict.fromkeys(reads[first:])) == expected

        async def write_words(changes, *, new_image=True):
            nonlocal epoch
            ctx.set(thread_owner, 0)
            if new_image:
                ctx.set(metadata.image_verified, 0)
                epoch += 1
                ctx.set(metadata.image_epoch, epoch)
            # new_image=False is deliberate post-binding RAM corruption for a
            # negative probe, NOT an approved way to mutate verified images.
            ctx.set(mem.maintenance, 1)
            for address, value in changes:
                ctx.set(mem.image.address, address)
                ctx.set(mem.image.wdata, value)
                ctx.set(mem.image.write, 1)
                assert ctx.get(mem.image.ready) and not ctx.get(mem.image.error)
                await tick()
            ctx.set(mem.image.write, 0)
            ctx.set(mem.maintenance, 0)
            if new_image:
                ctx.set(metadata.image_verified, 1)
            await tick()

        def frame_changes(selected, suspended):
            base, caps = selected["thread_base"], selected["caps"]
            return [
                (base + 17 * 4, 0x1000 | (caps - (5 if suspended else 3))),
                (base + caps * 4, 0 if suspended else selected["root_egt"]),
            ]

        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_epoch, epoch)
        await accept(a, False)
        await accept(b, True)
        await write_words(frame_changes(a, True))
        await accept(a, True)  # CR0 is NULL; suspended executable is the frame GT
        await write_words(frame_changes(b, False))
        await accept(b, False)
        await write_words(frame_changes(a, False))

        # Explicit cancellation before admission must read nothing.
        await bind(a)
        ctx.set(revoke, 1)
        first = len(reads)
        await start()
        await finish(FaultType.THREAD_CONTEXT)
        assert len(reads) == first
        ctx.set(revoke, 0)

        # Detect sealed descriptor drift against the already captured binding.
        descriptor = a["base"] + 32
        auth = a["thread_auth"]
        raw = a["thread_base"] // 4
        faults = [
            ([(descriptor + 8, integrity32(raw, auth) ^ 1)], FaultType.SEAL),
            ([(descriptor + 4, auth ^ (1 << 21)),
              (descriptor + 8, integrity32(raw, auth ^ (1 << 21)))], FaultType.VERSION),
            ([(descriptor, raw + 256),
              (descriptor + 8, integrity32(raw + 256, auth))], FaultType.THREAD_CONTEXT),
            ([(descriptor + 4, auth ^ 1),
              (descriptor + 8, integrity32(raw, auth ^ 1))], FaultType.THREAD_CONTEXT),
            ([(a["thread_base"], a["header"] ^ 1)], FaultType.BOUNDS),
        ]
        for changes, error in faults:
            await bind(a)
            await write_words(changes, new_image=False)
            ctx.set(thread_owner, 1)
            await start()
            await finish(error)
            await write_words([(address, image[address // 4]) for address, _ in changes])

        # Geometry can pass metadata validation while retained frames are bad.
        base, caps = a["thread_base"], a["caps"]
        frame_faults = [
            [(base + 17 * 4, 0x1001)],
            [(base + 17 * 4, (0x1000 | (caps - 3)) | (1 << 13))],
            [(base + (caps - 2) * 4, 0)],
            [(base + (caps - 1) * 4, image[base // 4 + caps - 1] ^ 1)],
            [(base + caps * 4, a["root_egt"] ^ (1 << 16))],
        ]
        for changes in frame_faults:
            await write_words(changes)
            await bind(a)
            await start()
            await finish(FaultType.STACK_CORRUPT)
            await write_words([(address, image[address // 4]) for address, _ in changes])

        # Suspended-frame link checks remain intact too.
        changes = frame_changes(a, True) + [(base + (caps - 3) * 4, 0x1000 | (caps - 2))]
        await write_words(changes)
        await bind(a)
        await start()
        await finish(FaultType.STACK_CORRUPT)
        await write_words([(address, image[address // 4]) for address, _ in changes])

        # Revocation and epoch changes must beat in-flight data and the final
        # success-sampling edge. No stale done pulse or automatic retry follows.
        for cancellation in ("verification", "epoch", "success_edge"):
            await bind(a)
            await start()
            for _ in range(150):
                if cancellation == "success_edge":
                    if ctx.get(u.done):
                        break  # combinational DONE, before its sampling edge
                elif ctx.get(u.mem_en):
                    await tick()
                    break  # a real synchronous RAM response is outstanding
                await tick()
            else:
                raise AssertionError("Did not reach cancellation point")
            if cancellation == "verification":
                ctx.set(metadata.image_verified, 0)
            else:
                ctx.set(epoch_skew, 1)
            assert not ctx.get(u.done)
            await finish(FaultType.THREAD_CONTEXT)
            ctx.set(metadata.image_verified, 1)
            ctx.set(epoch_skew, 0)
            for _ in range(3):
                await tick()
                assert not ctx.get(u.done)

        await bind(a)
        ctx.set(read_error, 1)
        await start()
        await finish(FaultType.THREAD_CONTEXT)
        ctx.set(read_error, 0)
        await accept(b, False)

    sim.add_testbench(bench)
    sim.run()
