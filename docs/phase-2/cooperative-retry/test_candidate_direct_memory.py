"""One isolated DRX1 transfer into real banked RAM, not a live-load proof."""
import hashlib

import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.direct_receive_protocol import frame
from candidate_test_support import module


@pytest.mark.parametrize("payload_bytes,base", [(256, 0x12000), (32768, 0xe000)])
def test_direct_payload_hash_and_private_custody(payload_bytes, base):
    memory_module = module("candidate_memory")
    m = Module()
    sentinel = 0xa55aa55a
    m.submodules.memory = mem = memory_module.CandidateMemory(
        init=[sentinel] * (memory_module.TOTAL_BYTES // 4))
    m.submodules.adapter = adapter = module("candidate_direct_memory").CandidateDirectMemory(
        mem, pool_base=0, pool_words=memory_module.ALLOCATION_BYTES // 4)
    u = adapter.ingress
    r, w, h = u.receiver, u.receiver.window, u.receiver.hasher
    payload = bytes(range(256)) * (payload_bytes // 256)
    payload_words = payload_bytes // 4
    allocation_words = payload_words + 64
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

        async def denied_read(port, address):
            ctx.set(port.address, address)
            ctx.set(port.read, 1)
            assert ctx.get(port.ready) and ctx.get(port.error)
            await tick()
            ctx.set(port.read, 0)
            assert ctx.get(port.rvalid) and ctx.get(port.rerror)
            assert ctx.get(port.rdata) == 0

        ctx.set(mem.cpu_enabled, 1)
        assert not ctx.get(mem.direct_enabled)
        for signal, value in (
                (w.authorized, 1), (w.namespace, namespace), (w.slot, 10),
                (w.owner, 0x02000002), (w.session, 9), (w.request, 4),
                (w.ticket, 1), (w.base, base),
                (w.allocation_words, allocation_words), (w.payload_words, payload_words),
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
        for port in (mem.ns, mem.clist, mem.data, mem.fetch):
            for address in (base, base + len(payload),
                            base + allocation_words * 4 - 4):
                await denied_read(port, address)
        outside = base + allocation_words * 4
        await cpu_write(mem.data, outside, 0x12345678, rejected=False)

        cursor = 0
        # Instruction fetches must be rejected during reception as well as
        # before receipt and after successful hashing. No code is published
        # merely because some or all incoming words have reached RAM.
        ctx.set(mem.fetch.address, base)
        ctx.set(mem.fetch.read, 1)
        for _ in range(len(wire) * 8 + 1000):
            assert ctx.get(mem.fetch.ready) and ctx.get(mem.fetch.error)
            ctx.set(u.byte_valid, cursor < len(wire))
            if cursor < len(wire):
                ctx.set(u.byte, wire[cursor])
                if ctx.get(u.byte_ready):
                    cursor += 1
            if cursor == len(wire) and ctx.get(h.busy):
                break
            await tick()
            assert ctx.get(mem.fetch.rvalid) and ctx.get(mem.fetch.rerror)
            assert ctx.get(mem.fetch.rdata) == 0
        else:
            raise AssertionError("DRX1 transfer did not reach RAM hashing")
        ctx.set(u.byte_valid, 0)
        rejected_during_hash = 0
        for _ in range(payload_bytes * 4 + 4000):
            assert ctx.get(mem.fetch.ready) and ctx.get(mem.fetch.error)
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
        ctx.set(mem.fetch.read, 0)
        assert ctx.get(r.verified) and not ctx.get(r.digest_error)
        assert ctx.get(r.measured_digest) == digest
        assert ctx.get(w.completed_words) == payload_words
        assert ctx.get(w.drained) and ctx.get(w.owned)
        assert writes == [(outside, 0x12345678, 2)] + [
            (base + i*4, value, 4) for i, value in enumerate(expected_words)]
        assert all(address < memory_module.ALLOCATION_BYTES
                   for address, _, _ in writes), "staging was written"
        # Verification does not publish memory or end custody.
        for port in (mem.ns, mem.clist, mem.data, mem.fetch):
            await denied_read(port, base)
        await fetch(outside, 0x12345678)
        # Trusted fixture release is explicit; this is not an SR publication
        # or stale-capability/reuse proof.
        ctx.set(r.release, 1)
        await tick()
        ctx.set(r.release, 0)
        assert not ctx.get(w.owned)
        for i, value in enumerate(expected_words):
            await fetch(base + i*4, value)
        await fetch(base + len(payload), sentinel)
        await fetch(base + allocation_words*4 - 4, sentinel)
        await fetch(outside, 0x12345678)
        await fetch(0, sentinel)

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("base,count", [
    (0x12001, 64), (0x12000, 0), (0x1fffc, 2), (0xfffffffc, 1),
])
def test_invalid_active_reservation_fails_closed_for_every_cpu_read(base, count):
    memory_module = module("candidate_memory")
    mem = memory_module.CandidateMemory(init=[0x12345678])
    sim = Simulator(mem)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(mem.cpu_enabled, 1)
        ctx.set(mem.reservation_active, 1)
        ctx.set(mem.reservation_base, base)
        ctx.set(mem.reservation_words, count)
        for port in (mem.ns, mem.clist, mem.data, mem.fetch):
            ctx.set(port.address, 0)
            ctx.set(port.read, 1)
            assert ctx.get(port.ready) and ctx.get(port.error)
            assert not ctx.get(mem.commit)
            await ctx.tick()
            ctx.set(port.read, 0)
            assert ctx.get(port.rvalid) and ctx.get(port.rerror)
            assert ctx.get(port.rdata) == 0
        # Inspection remains a distinct trusted read channel, not a CPU
        # bypass or a permission derived from a software-supplied address.
        ctx.set(mem.inspect.address, 0)
        ctx.set(mem.inspect.read, 1)
        assert ctx.get(mem.inspect.ready) and not ctx.get(mem.inspect.error)
        await ctx.tick()
        assert ctx.get(mem.inspect.rvalid) and not ctx.get(mem.inspect.rerror)
        assert ctx.get(mem.inspect.rdata) == 0x12345678
    sim.add_testbench(bench)
    sim.run()


def test_partial_cancel_retains_private_memory_without_automatic_reuse_or_rollback():
    memory_module = module("candidate_memory")
    m = Module()
    base, sentinel = 0x12000, 0xa55aa55a
    m.submodules.memory = mem = memory_module.CandidateMemory(
        init=[sentinel] * (memory_module.ALLOCATION_BYTES // 4))
    m.submodules.adapter = adapter = module("candidate_direct_memory").CandidateDirectMemory(
        mem, pool_base=0x10000, pool_words=0x10000 // 4)
    u = adapter.ingress
    r, w = u.receiver, u.receiver.window
    payload = bytes(range(256))
    wire = frame(namespace=1, slot=10, session=9, request=4, ticket=1,
                 payload=payload)
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(mem.cpu_enabled, 1)
        for signal, value in (
                (w.authorized, 1), (w.namespace, 1), (w.slot, 10),
                (w.owner, 0x02000002), (w.session, 9), (w.request, 4),
                (w.ticket, 1), (w.base, base), (w.allocation_words, 128),
                (w.payload_words, 64), (w.start, 1)):
            ctx.set(signal, value)
        await ctx.tick()
        assert ctx.get(w.start_accepted)
        ctx.set(w.start, 0)
        cursor = 0
        for _ in range(1000):
            if ctx.get(mem.commit):
                assert ctx.get(mem.commit_source) == 4
                assert ctx.get(mem.commit_address) == base
                break
            ctx.set(u.byte_valid, 1)
            ctx.set(u.byte, wire[cursor])
            if ctx.get(u.byte_ready):
                cursor += 1
            await ctx.tick()
        else:
            raise AssertionError("Partial transfer never committed its first word")
        # Complete the observed write before cancel. Cancellation is not a
        # rollback promise and must not silently make this body executable.
        ctx.set(u.byte_valid, 0)
        await ctx.tick()
        ctx.set(adapter.cancel, 1)
        await ctx.tick()
        ctx.set(adapter.cancel, 0)
        for _ in range(20):
            assert ctx.get(w.owned) and not ctx.get(r.verified)
            assert not ctx.get(mem.commit)
            ctx.set(mem.fetch.address, base)
            ctx.set(mem.fetch.read, 1)
            assert ctx.get(mem.fetch.ready) and ctx.get(mem.fetch.error)
            await ctx.tick()
            assert ctx.get(mem.fetch.rvalid) and ctx.get(mem.fetch.rerror)
            assert ctx.get(mem.fetch.rdata) == 0
        assert ctx.get(w.state) == w.FAILED and ctx.get(w.drained)
        ctx.set(mem.fetch.read, 0)
        ctx.set(r.release, 1)  # Explicit trusted fixture cleanup, not publication.
        await ctx.tick()
        ctx.set(r.release, 0)
        assert not ctx.get(w.owned) and not ctx.get(r.verified)
        ctx.set(mem.fetch.read, 1)
        assert ctx.get(mem.fetch.ready) and not ctx.get(mem.fetch.error)
        await ctx.tick()
        assert ctx.get(mem.fetch.rvalid) and not ctx.get(mem.fetch.rerror)
        assert ctx.get(mem.fetch.rdata) == int.from_bytes(payload[:4], "little")
    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("port_name", ["ns", "clist", "data", "fetch"])
@pytest.mark.parametrize("overlapping", [True, False])
def test_setup_checks_live_read_response_without_blocking_unrelated_reads(
        port_name, overlapping):
    memory_module = module("candidate_memory")
    m = Module()
    sentinel, base = 0xa55aa55a, 0x12000
    m.submodules.memory = mem = memory_module.CandidateMemory(
        init=[sentinel] * (memory_module.ALLOCATION_BYTES // 4))
    m.submodules.adapter = adapter = module("candidate_direct_memory").CandidateDirectMemory(
        mem, pool_base=0x10000, pool_words=0x10000 // 4)
    w = adapter.ingress.receiver.window
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(mem.cpu_enabled, 1)
        port = getattr(mem, port_name)
        ctx.set(port.address, base if overlapping else 0)
        ctx.set(port.read, 1)
        assert ctx.get(port.ready) and not ctx.get(port.error)
        await ctx.tick()
        ctx.set(port.read, 0)
        assert ctx.get(port.rvalid) and not ctx.get(port.rerror)
        assert ctx.get(port.rdata) == sentinel
        for signal, value in (
                (w.authorized, 1), (w.namespace, 1), (w.slot, 10),
                (w.owner, 0x02000002), (w.session, 9), (w.request, 4),
                (w.ticket, 1), (w.base, base), (w.allocation_words, 128),
                (w.payload_words, 64), (w.start, 1)):
            ctx.set(signal, value)
        assert bool(ctx.get(mem.reservation_reads_pending)) == overlapping
        assert bool(ctx.get(w.fabric_quiescent)) != overlapping
        # The previous response is from the recorded address above, not the
        # new request address. A simultaneous private read on the setup edge
        # is denied even when setup itself can proceed.
        ctx.set(port.address, base)
        ctx.set(port.read, 1)
        assert ctx.get(port.ready) and ctx.get(port.error)
        await ctx.tick()
        ctx.set(port.read, 0)
        ctx.set(w.start, 0)
        assert ctx.get(port.rvalid) and ctx.get(port.rerror)
        assert ctx.get(port.rdata) == 0
        assert bool(ctx.get(w.start_accepted)) != overlapping
        assert bool(ctx.get(w.rejected)) == overlapping
        assert bool(ctx.get(w.owned)) != overlapping
        assert not ctx.get(mem.commit)
        # Rejected setup cannot begin receiving on its own after the read
        # drains. No automatic retry, reservation clear or fabricated grant.
        for _ in range(3):
            await ctx.tick()
            assert bool(ctx.get(w.owned)) != overlapping
            assert not ctx.get(mem.commit)
    sim.add_testbench(bench)
    sim.run()
