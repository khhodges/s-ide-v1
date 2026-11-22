"""CSI3 metadata must match Namespace V2 bytes in the received RAM."""
from amaranth import Module, Signal
from amaranth.sim import Simulator

from candidate_test_support import module, v2_boot_image


def test_runtime_boot_binding_uses_v2_tail_table_and_cancels_cleanly():
    memory = module("candidate_memory")
    validator = module("candidate_boot_metadata")
    fixture = v2_boot_image()
    image = list(fixture["words"])
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=image)
    m.submodules.validator = u = validator.CandidateBootMetadata()
    response_error = Signal()
    p, q = u.mem, mem.inspect
    m.d.comb += [
        q.read.eq(p.read), q.address.eq(p.address),
        p.ready.eq(q.ready), p.error.eq(q.error),
        p.rvalid.eq(q.rvalid), p.rerror.eq(q.rerror | response_error),
        p.rdata.eq(q.rdata),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        reads = []
        epoch = 1

        async def tick():
            if ctx.get(q.read) and ctx.get(q.ready):
                address = ctx.get(q.address)
                assert address % 4 == 0 and address < memory.ALLOCATION_BYTES
                reads.append(address)
            assert not ctx.get(p.write)
            assert not ctx.get(mem.commit) or ctx.get(mem.maintenance)
            assert not ctx.get(mem.cpu_enabled)
            await ctx.tick()

        def empty():
            assert not ctx.get(u.valid)
            assert ctx.get(u.bound_namespace) == ctx.get(u.bound_thread) == 0
            assert ctx.get(u.bound_thread_words) == 0
            assert ctx.get(u.bound_namespace_slots) == 0
            assert ctx.get(u.bound_table_offset) == ctx.get(u.bound_epoch) == 0
            assert all(ctx.get(word) == 0 for word in u.bound_words)

        async def start(*, root=None, entry=None):
            ctx.set(u.namespace, fixture["root"] if root is None else root)
            ctx.set(u.thread_gt, fixture["thread_gt"] if entry is None else entry)
            ctx.set(u.start, 1)
            assert not ctx.get(u.valid), "new request must immediately hide old binding"
            await tick()
            ctx.set(u.start, 0)

        async def finish(error=0):
            for _ in range(120):
                if ctx.get(u.done):
                    break
                empty()
                await tick()
            else:
                raise AssertionError("Namespace V2 metadata validation did not finish")
            assert ctx.get(u.error) == error
            assert bool(ctx.get(u.fault)) == bool(error)
            if error:
                empty()
            await tick()
            assert not ctx.get(u.done), "done must be a pulse"

        async def accept():
            first = len(reads)
            await start()
            # The frame is sampled once; later sideband changes cannot replace it.
            ctx.set(u.namespace, 0)
            ctx.set(u.thread_gt, 0xffffffff)
            await finish()
            assert ctx.get(u.valid) and not ctx.get(u.fault)
            assert ctx.get(u.bound_namespace) == fixture["root"]
            assert ctx.get(u.bound_thread) == fixture["thread"]
            assert ctx.get(u.bound_thread_words) == fixture["thread_words"]
            assert ctx.get(u.bound_namespace_slots) == 256
            assert ctx.get(u.bound_table_offset) == fixture["table_offset"]
            assert ctx.get(u.bound_epoch) == epoch
            expected = [
                *[address * 4 for address in range(16)],
                *[fixture["root_descriptor"] + i * 4 for i in range(4)],
                *[fixture["thread_descriptor"] + i * 4 for i in range(4)],
                fixture["thread_base"],
            ]
            assert reads[first:] == expected
            snapshot = image[fixture["root_descriptor"] // 4:
                             fixture["root_descriptor"] // 4 + 4]
            snapshot += image[fixture["thread_descriptor"] // 4:
                              fixture["thread_descriptor"] // 4 + 4]
            snapshot += [fixture["thread_header"]]
            assert [ctx.get(word) for word in u.bound_words] == snapshot

        async def patch(changes):
            nonlocal epoch
            ctx.set(u.held, 1)
            ctx.set(u.image_verified, 0)
            epoch += 1
            ctx.set(u.image_epoch, epoch)
            ctx.set(mem.maintenance, 1)
            for address, value in changes:
                ctx.set(mem.image.address, address)
                ctx.set(mem.image.wdata, value)
                ctx.set(mem.image.write, 1)
                assert ctx.get(mem.image.ready) and not ctx.get(mem.image.error)
                await tick()
                image[address // 4] = value
            ctx.set(mem.image.write, 0)
            ctx.set(mem.maintenance, 0)
            ctx.set(u.image_verified, 1)
            await tick()

        ctx.set(u.held, 1)
        ctx.set(u.image_verified, 1)
        ctx.set(u.image_epoch, epoch)
        await accept()
        ctx.set(u.held, 0)
        for _ in range(3):
            await tick()
            assert ctx.get(u.valid)

        # Sideband identities inconsistent with the fixed V2 Boot slots fail
        # before any image read.
        ctx.set(u.held, 1)
        for root, entry in (
            (fixture["root"] ^ 1, fixture["thread_gt"]),
            (fixture["root"] | (1 << 32), fixture["thread_gt"]),
            (fixture["root"], fixture["thread_gt"] ^ 1),
            (fixture["root"], (fixture["thread_gt"] & ~(0x1ff << 16)) |
             (511 << 16)),
        ):
            count = len(reads)
            await start(root=root, entry=entry)
            await finish(u.IDENTITY)
            assert len(reads) == count

        ctx.set(u.held, 1)
        root_seal = fixture["root_descriptor"] + 8
        original_seal = image[root_seal // 4]
        await patch([(root_seal, original_seal ^ 1)])
        await start()
        await finish(u.SEAL)
        await patch([(root_seal, original_seal)])
        await accept()

        # Bad table geometry is a format failure, not a usable old binding.
        table_offset = 12
        original_offset = image[table_offset]
        await patch([(table_offset * 4, original_offset - 1)])
        await start()
        await finish(u.FORMAT)
        await patch([(table_offset * 4, original_offset)])
        await accept()

        # A Thread header that disagrees with its table allocation is rejected.
        thread_header = fixture["thread_base"]
        original_header = image[thread_header // 4]
        await patch([(thread_header, original_header ^ (1 << 27))])
        await start()
        await finish(u.GEOMETRY)
        await patch([(thread_header, original_header)])
        await accept()

        # Read errors cannot be mistaken for zero-filled image words.
        ctx.set(response_error, 1)
        count = len(reads)
        await start()
        await finish(u.MEMORY)
        ctx.set(response_error, 0)
        assert len(reads) > count

        # Losing the image epoch while a synchronous read is pending cancels it.
        await start()
        for _ in range(40):
            if ctx.get(q.read) and ctx.get(q.ready):
                await tick()
                break
            await tick()
        else:
            raise AssertionError("Validator did not begin reading the V2 header")
        epoch += 1
        ctx.set(u.image_epoch, epoch)
        await finish(u.CANCELLED)

        # Losing the hold or RAM verification also clears any in-flight binding.
        for signal in (u.held, u.image_verified):
            await start()
            ctx.set(signal, 0)
            await finish(u.CANCELLED)
            ctx.set(signal, 1)
            await tick()
            empty()

    sim.add_testbench(bench)
    sim.run()
