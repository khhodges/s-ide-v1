"""One isolated DRX1 transfer into real banked RAM, not a live-load proof."""
import hashlib

from amaranth import Module
from amaranth.sim import Simulator

from hardware.direct_receive_protocol import frame
from candidate_test_support import module


def test_direct_upper_bank_payload_hash_and_write_exclusion():
    memory_module = module("candidate_memory")
    m = Module()
    sentinel = 0xa55aa55a
    m.submodules.memory = mem = memory_module.CandidateMemory(
        init=[sentinel] * (memory_module.TOTAL_BYTES // 4))
    m.submodules.adapter = adapter = module("candidate_direct_memory").CandidateDirectMemory(
        mem, pool_base=0x10000, pool_words=0x10000 // 4)
    u = adapter.ingress
    r, w, h = u.receiver, u.receiver.window, u.receiver.hasher
    payload = bytes(range(256))
    base, allocation_words = 0x12000, 128
    expected_words = [int.from_bytes(payload[i:i+4], "little")
                      for i in range(0, len(payload), 4)]
    digest = int.from_bytes(hashlib.sha256(payload).digest(), "big")
    namespace = 0x112233445566778899aabbccddeeff00
    wire = frame(namespace=namespace, slot=10, session=9, request=4, ticket=1,
                 payload=payload)
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        writes = []

        async def tick():
            if ctx.get(mem.commit):
                writes.append((ctx.get(mem.commit_address),
                               ctx.get(mem.commit_data), ctx.get(mem.commit_source)))
            await ctx.tick()
            assert not ctx.get(adapter.memory_error)
            assert not ctx.get(u.protocol_error)

        async def cpu_write(port, address, value, rejected):
            ctx.set(port.address, address)
            ctx.set(port.wdata, value)
            ctx.set(port.write, 1)
            assert ctx.get(port.ready)
            assert bool(ctx.get(port.error)) == rejected
            if rejected:
                assert not ctx.get(mem.commit)
            await tick()
            ctx.set(port.write, 0)

        async def fetch(address, expected):
            ctx.set(mem.fetch.address, address)
            ctx.set(mem.fetch.read, 1)
            assert ctx.get(mem.fetch.ready) and not ctx.get(mem.fetch.error)
            await tick()
            ctx.set(mem.fetch.read, 0)
            assert ctx.get(mem.fetch.rvalid) and not ctx.get(mem.fetch.rerror)
            assert ctx.get(mem.fetch.rdata) == expected

        ctx.set(mem.cpu_enabled, 1)
        assert not ctx.get(mem.direct_enabled)
        for signal, value in (
                (w.authorized, 1), (w.namespace, namespace), (w.slot, 10),
                (w.owner, 0x02000002), (w.session, 9), (w.request, 4),
                (w.ticket, 1), (w.base, base),
                (w.allocation_words, allocation_words), (w.payload_words, 64),
                (w.expected_digest, digest), (w.start, 1)):
            ctx.set(signal, value)
        # A competing store on the setup edge must not precede exclusion.
        await cpu_write(mem.data, base, 0xdeadbeef, rejected=True)
        assert ctx.get(w.start_accepted) and ctx.get(w.owned)
        ctx.set(w.start, 0)
        ctx.set(w.base, 0)
        ctx.set(w.allocation_words, 1)
        ctx.set(w.expected_digest, 0)
        assert ctx.get(mem.reservation_base) == base
        assert ctx.get(mem.reservation_words) == allocation_words

        # Cover all CPU write lanes and the allocation tail beyond payload.
        for port in (mem.ns, mem.clist, mem.data):
            for address in (base, base + len(payload),
                            base + allocation_words * 4 - 4):
                await cpu_write(port, address, 0xdeadbeef, rejected=True)
        outside = base + allocation_words * 4
        await cpu_write(mem.data, outside, 0x12345678, rejected=False)

        cursor = 0
        for _ in range(10000):
            ctx.set(u.byte_valid, cursor < len(wire))
            if cursor < len(wire):
                ctx.set(u.byte, wire[cursor])
                if ctx.get(u.byte_ready):
                    cursor += 1
            if cursor == len(wire) and ctx.get(h.busy):
                break
            await tick()
        else:
            raise AssertionError("DRX1 transfer did not reach RAM hashing")
        ctx.set(u.byte_valid, 0)
        rejected_during_hash = 0
        for _ in range(4000):
            if ctx.get(r.verified) or ctx.get(r.digest_error):
                break
            if ctx.get(h.busy):
                await cpu_write(mem.data, base, 0xdeadbeef, rejected=True)
                rejected_during_hash += 1
            else:
                await tick()
        else:
            raise AssertionError("Actual banked RAM hash did not finish")
        assert cursor == len(wire) and rejected_during_hash > 0
        assert ctx.get(r.verified) and not ctx.get(r.digest_error)
        assert ctx.get(r.measured_digest) == digest
        assert ctx.get(w.completed_words) == 64
        assert ctx.get(w.drained) and ctx.get(w.owned)
        assert writes == [(outside, 0x12345678, 2)] + [
            (base + i*4, value, 4) for i, value in enumerate(expected_words)]
        assert all(address < memory_module.ALLOCATION_BYTES
                   for address, _, _ in writes), "staging was written"
        for i, value in enumerate(expected_words):
            await fetch(base + i*4, value)
        await fetch(base + len(payload), sentinel)
        await fetch(base + allocation_words*4 - 4, sentinel)
        await fetch(outside, 0x12345678)
        await fetch(0, sentinel)

    sim.add_testbench(bench)
    sim.run()
