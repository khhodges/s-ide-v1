"""Isolated RAM-boundary tests; no UART, digest or publication simulation."""
import pytest
from amaranth.sim import Simulator
from hardware.direct_receive_window import DirectReceiveWindow as Window

NS = (1 << 120) | 0x1234


async def setup(ctx, d, *, ticket=1, words=1, base=0x1000, allocation=None):
    for signal, value in [
        (d.authorized, 1), (d.fabric_quiescent, 1), (d.base, base),
        (d.allocation_words, allocation or words), (d.payload_words, words),
        (d.namespace, NS), (d.owner, 0x22000002 | (0x30000 << 32) | (255 << 64)), (d.session, 9),
        (d.slot, 3), (d.packet_slot, 3),
        (d.request, 3), (d.ticket, ticket), (d.start, 1),
        (d.packet_namespace, NS), (d.packet_session, 9),
        (d.packet_request, 3), (d.packet_ticket, ticket),
    ]:
        ctx.set(signal, value)
    await ctx.tick()
    ctx.set(d.start, 0)


def simulate(bench, **kwargs):
    d = Window(pool_base=0x1000, pool_words=32768, **kwargs)
    sim = Simulator(d)
    sim.add_clock(1e-6)
    async def run(ctx):
        await bench(ctx, d)
    sim.add_testbench(run)
    sim.run()


@pytest.mark.parametrize("bad", ["unaligned", "below_pool", "overflow", "empty",
    "too_big", "payload_exceeds_allocation", "unauthorized", "fabric_busy",
    "zero_ticket", "zero_session", "zero_request", "zero_namespace", "null_owner"])
def test_setup_rejections(bad):
    async def bench(ctx, d):
        # Set defaults without accepting start.
        await setup(ctx, d)
        ctx.set(d.cancel, 1)
        await ctx.tick()
        ctx.set(d.cancel, 0)
        await ctx.tick()
        ctx.set(d.release, 1)
        await ctx.tick()
        ctx.set(d.release, 0)
        assert ctx.get(d.state) == d.IDLE
        ctx.set(d.ticket, 2)
        signal, value = {
            "unaligned": (d.base, 0x1001), "below_pool": (d.base, 0xffc),
            "overflow": (d.base, 0xfffffffc), "empty": (d.payload_words, 0),
            "too_big": (d.payload_words, 32769),
            "payload_exceeds_allocation": (d.payload_words, 2),
            "unauthorized": (d.authorized, 0), "fabric_busy": (d.fabric_quiescent, 0),
            "zero_ticket": (d.ticket, 0), "zero_session": (d.session, 0),
            "zero_request": (d.request, 0),
            "zero_namespace": (d.namespace, 0), "null_owner": (d.owner, 0),
        }[bad]
        ctx.set(signal, value)
        ctx.set(d.start, 1)
        await ctx.tick()
        assert ctx.get(d.rejected)
        assert ctx.get(d.state) == d.IDLE
        assert not ctx.get(d.mem_valid)
    simulate(bench)


@pytest.mark.parametrize("words", [1, 64, 32768])
def test_exact_extent_and_frozen_context(words):
    async def bench(ctx, d):
        await setup(ctx, d, words=words)
        assert ctx.get(d.start_accepted)
        # Live control inputs are not the accepted range or identity.
        ctx.set(d.base, 0)
        ctx.set(d.namespace, 0)
        ctx.set(d.payload_words, 0xffffffff)
        ctx.set(d.mem_ready, 1)
        ctx.set(d.mem_done, 1)
        for i in range(words):
            ctx.set(d.word_offset, i)
            ctx.set(d.word_data, i ^ 0xdeadbeef)
            ctx.set(d.word_valid, 1)
            assert ctx.get(d.word_ready)
            await ctx.tick()
            ctx.set(d.word_valid, 0)
            assert ctx.get(d.mem_valid)
            assert ctx.get(d.mem_address) == 0x1000 + i * 4
            assert ctx.get(d.mem_data) == i ^ 0xdeadbeef
            await ctx.tick()
        await ctx.tick().repeat(2)
        assert ctx.get(d.ready_for_verification)
        assert ctx.get(d.completed_words) == words
        assert ctx.get(d.frozen_namespace) == NS
        assert ctx.get(d.frozen_owner) == 0x22000002 | (0x30000 << 32) | (255 << 64)
        # Current-transfer duplicates cannot reopen the surrendered writer.
        ctx.set(d.word_offset, 0)
        ctx.set(d.word_valid, 1)
        await ctx.tick()
        assert ctx.get(d.rejected)
        assert not ctx.get(d.mem_valid)
        assert ctx.get(d.ready_for_verification)
    simulate(bench)


@pytest.mark.parametrize("bad", ["namespace", "slot", "session", "request", "ticket", "offset", "partial"])
def test_bad_stream_does_not_write(bad):
    async def bench(ctx, d):
        await setup(ctx, d)
        signal, value = {
            "namespace": (d.packet_namespace, NS ^ (1 << 127)),
            "slot": (d.packet_slot, 4),
            "session": (d.packet_session, 10), "request": (d.packet_request, 4),
            "ticket": (d.packet_ticket, 2), "offset": (d.word_offset, 1),
            "partial": (d.word_mask, 7),
        }[bad]
        ctx.set(signal, value)
        ctx.set(d.word_valid, 1)
        assert not ctx.get(d.word_ready)
        await ctx.tick()
        ctx.set(d.word_valid, 0)
        await ctx.tick()
        assert ctx.get(d.state) == d.FAILED
        assert not ctx.get(d.mem_valid)
        assert not ctx.get(d.ready_for_verification)
    simulate(bench)


@pytest.mark.parametrize("accepted", [False, True])
def test_cancel_and_drain(accepted):
    async def bench(ctx, d):
        await setup(ctx, d)
        ctx.set(d.word_valid, 1)
        ctx.set(d.word_data, 42)
        await ctx.tick()
        ctx.set(d.word_valid, 0)
        # Pending request must be stable under memory backpressure.
        await ctx.tick().repeat(3)
        assert ctx.get(d.mem_valid)
        assert ctx.get(d.mem_data) == 42
        if accepted:
            ctx.set(d.mem_ready, 1)
            await ctx.tick()
            ctx.set(d.mem_ready, 0)
        ctx.set(d.cancel, 1)
        assert not ctx.get(d.mem_valid)
        await ctx.tick()
        ctx.set(d.cancel, 0)
        ctx.set(d.release, 1)
        await ctx.tick()
        ctx.set(d.release, 0)
        if accepted:
            assert ctx.get(d.owned)
            assert not ctx.get(d.drained)
            assert ctx.get(d.rejected)
            ctx.set(d.mem_done, 1)
            await ctx.tick()
            ctx.set(d.mem_done, 0)
            await ctx.tick()
        assert ctx.get(d.state) == d.FAILED
        ctx.set(d.release, 1)
        await ctx.tick()
        ctx.set(d.release, 0)
        assert ctx.get(d.state) == d.IDLE
        await setup(ctx, d, ticket=2)
        ctx.set(d.packet_ticket, 1)
        ctx.set(d.word_valid, 1)
        assert not ctx.get(d.word_ready)
        await ctx.tick()
        assert not ctx.get(d.mem_valid)
    simulate(bench)


def test_competing_writers_and_reentrant_setup():
    async def bench(ctx, d):
        await setup(ctx, d, words=1, allocation=8)
        ctx.set(d.other_valid, 1)
        ctx.set(d.other_address, 0x101c)  # reservation tail, beyond payload
        assert ctx.get(d.other_rejected)
        assert not ctx.get(d.other_ready)
        ctx.set(d.start, 1)
        ctx.set(d.ticket, 2)
        ctx.set(d.base, 0x2000)
        await ctx.tick()
        ctx.set(d.start, 0)
        assert ctx.get(d.rejected)
        assert ctx.get(d.frozen_base) == 0x1000
        ctx.set(d.other_address, 0x1020)
        assert ctx.get(d.other_ready)
        await ctx.tick()
        ctx.set(d.other_valid, 0)
        assert ctx.get(d.mem_address) == 0x1020
        ctx.set(d.mem_ready, 1)
        ctx.set(d.mem_done, 1)
        await ctx.tick()
        ctx.set(d.cancel, 1)
        await ctx.tick()
        ctx.set(d.cancel, 0)
        await ctx.tick()
        # Even failed transfers retain custody until explicit drained release.
        ctx.set(d.other_valid, 1)
        ctx.set(d.other_address, 0x1000)
        assert ctx.get(d.other_rejected)
    simulate(bench)


def test_truncated_finish_discards_unaccepted_write():
    async def bench(ctx, d):
        await setup(ctx, d, words=2)
        ctx.set(d.word_valid, 1)
        await ctx.tick()
        ctx.set(d.word_valid, 0)
        ctx.set(d.finish, 1)
        assert not ctx.get(d.mem_valid)
        await ctx.tick()
        ctx.set(d.finish, 0)
        await ctx.tick()
        assert ctx.get(d.state) == d.FAILED
        assert ctx.get(d.drained)
        assert ctx.get(d.completed_words) == 0
    simulate(bench)
