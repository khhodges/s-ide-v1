"""One RTL instance, real synchronous banked RAM, runtime-only Boot choices."""
from amaranth import Module, Signal
from amaranth.sim import Simulator

from hardware.integrity32 import integrity32
from candidate_test_support import module


def test_runtime_boot_binding_relocation_rejection_and_invalidation():
    memory = module("candidate_memory")
    validator = module("candidate_boot_metadata")
    image = [0] * (memory.ALLOCATION_BYTES // 4)

    def profile(root_base, thread_base, count, ns_version, thread_version, limit):
        root_gt = 0x02000001 | (ns_version << 16)
        entry = 0x02000002 | (thread_version << 16)
        root_auth = (ns_version << 21) | limit
        thread_auth = (thread_version << 21) | (count - 1)
        header = (31 << 27) | ((count.bit_length() - 7) << 23) | (16 << 10) | (2 << 8) | 12
        descriptor = [
            root_base // 4, root_auth, integrity32(root_base // 4, root_auth), 0x12345678,
            thread_base // 4, thread_auth, integrity32(thread_base // 4, thread_auth), 0x9abcdef0,
        ]
        image[root_base // 4 + 4:root_base // 4 + 12] = descriptor
        image[thread_base // 4] = header
        return dict(root=root_gt | (root_base << 32) | (root_auth << 64),
                    entry=entry, base=root_base, thread_base=thread_base,
                    count=count, thread=entry | (thread_base << 32) | (thread_auth << 64),
                    snapshot=descriptor + [header])

    a = profile(0x1000, 0x3000, 256, 7, 11, 4095)
    b = profile(0x18000, 0x1c000, 512, 23, 37, 8191)
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=image)
    m.submodules.validator = u = validator.CandidateBootMetadata()
    response_error = Signal()
    p, q = u.mem, mem.inspect
    m.d.comb += [
        q.read.eq(p.read), q.address.eq(p.address),
        p.ready.eq(q.ready), p.error.eq(q.error), p.rvalid.eq(q.rvalid),
        p.rerror.eq(q.rerror | response_error), p.rdata.eq(q.rdata),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        reads = []
        epoch = 1

        async def tick():
            if ctx.get(q.read) and ctx.get(q.ready):
                assert not ctx.get(q.error)
                address = ctx.get(q.address)
                assert address % 4 == 0 and address < memory.ALLOCATION_BYTES
                reads.append(address)
            # The validator cannot write, run the CPU or use staging.
            assert not ctx.get(p.write)
            assert not ctx.get(mem.commit) or ctx.get(mem.maintenance)
            assert not ctx.get(mem.cpu_enabled)
            await ctx.tick()

        def empty():
            assert not ctx.get(u.valid)
            assert ctx.get(u.bound_namespace) == ctx.get(u.bound_thread) == 0
            assert ctx.get(u.bound_thread_words) == ctx.get(u.bound_epoch) == 0
            assert all(ctx.get(w) == 0 for w in u.bound_words)

        def snapshot(expected):
            assert ctx.get(u.valid) and not ctx.get(u.fault)
            assert not ctx.get(u.busy)
            assert ctx.get(u.bound_namespace) == expected["root"]
            assert ctx.get(u.bound_thread) == expected["thread"]
            assert ctx.get(u.bound_thread_words) == expected["count"]
            assert ctx.get(u.bound_epoch) == epoch
            assert [ctx.get(w) for w in u.bound_words] == expected["snapshot"]

        async def start(expected, *, root=None, entry=None):
            ctx.set(u.namespace, expected["root"] if root is None else root)
            ctx.set(u.thread_gt, expected["entry"] if entry is None else entry)
            ctx.set(u.start, 1)
            assert not ctx.get(u.valid), "new request must immediately hide old binding"
            await tick()
            ctx.set(u.start, 0)

        async def finish(error=0):
            for _ in range(100):
                if ctx.get(u.done):
                    break
                empty()  # no partial publication
                await tick()
            else:
                raise AssertionError("Boot metadata validation did not finish")
            assert ctx.get(u.error) == error
            assert bool(ctx.get(u.fault)) == bool(error)
            if error:
                empty()
            await tick()
            assert not ctx.get(u.done), "done must be a pulse"

        async def accept(expected):
            first = len(reads)
            await start(expected)
            # Unaccepted sideband changes must not affect the pending snapshot.
            ctx.set(u.namespace, 0)
            ctx.set(u.thread_gt, 0xffffffff)
            await finish()
            snapshot(expected)
            assert reads[first:] == [
                expected["base"] + 16 + i * 4 for i in range(8)
            ] + [expected["thread_base"]]

        async def patch(changes):
            nonlocal epoch
            # Fixture stands in for the trusted verified-image controller; it
            # does not claim to authenticate or hash an image in this test.
            ctx.set(u.held, 1)
            ctx.set(u.image_verified, 0)
            epoch += 1
            ctx.set(u.image_epoch, epoch)
            assert not ctx.get(u.valid)
            ctx.set(mem.maintenance, 1)
            for address, value in changes:
                ctx.set(mem.image.address, address)
                ctx.set(mem.image.wdata, value)
                ctx.set(mem.image.write, 1)
                assert ctx.get(mem.image.ready) and not ctx.get(mem.image.error)
                await tick()
            ctx.set(mem.image.write, 0)
            ctx.set(mem.maintenance, 0)
            ctx.set(u.image_verified, 1)
            await tick()

        ctx.set(u.held, 1)
        ctx.set(u.image_verified, 1)
        ctx.set(u.image_epoch, epoch)
        await accept(a)
        # Accepted metadata survives unrelated sideband changes and stays frozen
        # after the separate execution hold is released; this block starts nothing.
        ctx.set(u.held, 0)
        for _ in range(3):
            await tick()
            snapshot(a)
        # A running configuration attempt discards rather than revives A.
        await start(b)
        await finish(u.STATE)
        ctx.set(u.held, 1)
        await accept(b)
        await accept(a)

        # Replacing the image invalidates an accepted binding immediately.
        epoch += 1
        ctx.set(u.image_epoch, epoch)
        assert not ctx.get(u.valid)
        await tick()
        empty()
        await tick()
        empty()
        ctx.set(u.image_verified, 0)
        first = len(reads)
        await start(a)
        await finish(u.STATE)
        assert len(reads) == first
        ctx.set(u.image_verified, 1)
        await tick()
        empty()  # restoring verification alone must never revive a binding

        # Invalid explicit identities, alignment, aperture and table coverage
        # fail before any RAM request (including wraparound and staging aliases).
        for bad_root, bad_entry, error in (
            (a["root"] ^ 1, a["entry"], u.IDENTITY),
            (a["root"], a["entry"] | (1 << 27), u.IDENTITY),
            ((a["root"] & ~0x1ff0000) | (511 << 16), a["entry"], u.IDENTITY),
            (a["root"], (a["entry"] & ~0x1ff0000) | (511 << 16), u.IDENTITY),
            (a["root"] | (1 << 32), a["entry"], u.BOUNDS),
            ((a["root"] & ~(0xffffffff << 32)) | (0xfffffffc << 32), a["entry"], u.BOUNDS),
            ((a["root"] & ~(0xffffffff << 32)) | (memory.ALLOCATION_BYTES << 32), a["entry"], u.BOUNDS),
            ((a["root"] & ~((1 << 21) - 1 << 64)) | (10 << 64), a["entry"], u.BOUNDS),
            (a["root"] | (1 << 95), a["entry"], u.BOUNDS),
        ):
            first = len(reads)
            await start(a, root=bad_root, entry=bad_entry)
            await finish(error)
            assert len(reads) == first

        # Sealed/versioned descriptor and Thread-header failures in actual RAM.
        r, t = a["base"] + 16, a["base"] + 32
        original = a["snapshot"]
        bad_location = 0x40000000  # would alias at zero after a truncated << 2
        bad_version_auth = original[5] ^ (1 << 21)
        failures = [
            ([(r + 8, original[2] ^ 1)], u.SEAL),
            ([(t + 8, original[6] ^ 1)], u.SEAL),
            ([(r, original[0] + 1),
              (r + 8, integrity32(original[0] + 1, original[1]))], u.IDENTITY),
            ([(t + 4, bad_version_auth),
              (t + 8, integrity32(original[4], bad_version_auth))], u.IDENTITY),
            ([(t, bad_location),
              (t + 8, integrity32(bad_location, original[5]))], u.BOUNDS),
            ([(t + 4, original[5] | (1 << 31))], u.BOUNDS),
            ([(t, (a["base"] + 16) // 4),
              (t + 8, integrity32((a["base"] + 16) // 4, original[5]))], u.BOUNDS),
        ]
        for header in (
            original[8] ^ (1 << 27),  # wrong marker
            original[8] ^ (1 << 8),   # wrong kind
            original[8] ^ 1,          # wrong capability count
            original[8] & ~(8191 << 10),  # empty stack
            (original[8] & ~(8191 << 10)) | ((256 - 30) << 10),
            original[8] ^ (1 << 23),  # supported size but descriptor mismatch
            original[8] & ~(15 << 23),  # unsupported 64-word body
        ):
            failures.append(([(a["thread_base"], header)], u.GEOMETRY))
        for changes, error in failures:
            await patch(changes)
            await start(a)
            await finish(error)
            await patch([(address, image[address // 4]) for address, _ in changes])
        await accept(a)

        # Read errors are explicit failures, not successful zero data.
        ctx.set(response_error, 1)
        await start(b)
        await finish(u.MEMORY)
        ctx.set(response_error, 0)

        # Cancellation wins during reads AND on the final publication edge.
        for cancel_at_commit in (False, True):
            await start(b)
            for _ in range(100):
                if cancel_at_commit:
                    if ctx.get(q.rvalid) and ctx.get(q.rdata) == b["snapshot"][8]:
                        await tick()  # response captured; HEADER is next
                        break
                elif ctx.get(q.read):
                    await tick()  # a synchronous RAM response is now outstanding
                    break
                await tick()
            else:
                raise AssertionError("Did not reach cancellation point")
            epoch += 1
            ctx.set(u.image_epoch, epoch)
            await finish(u.CANCELLED)
            for _ in range(3):
                await tick()
                empty()

        # Loss of hold/verification while pending cannot publish.
        for signal in (u.held, u.image_verified):
            await start(a)
            ctx.set(signal, 0)
            await finish(u.CANCELLED)
            ctx.set(signal, 1)
            await tick()
            empty()
        # A second request while busy is not queued or substituted.
        await start(a)
        await start(b)
        await finish(u.STATE)
        await accept(b)
        # Verification loss also invalidates a previously accepted snapshot.
        ctx.set(u.image_verified, 0)
        assert not ctx.get(u.valid)
        await tick()
        empty()
        ctx.set(u.image_verified, 1)
        await tick()
        empty()

    sim.add_testbench(bench)
    sim.run()
