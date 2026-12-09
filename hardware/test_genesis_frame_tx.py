"""Standalone RTL encoder checks; no active route, serial device or server."""
import struct

import pytest
from amaranth.sim import Simulator

from hardware.genesis_frame_tx import GenesisFrameTX
from shared.genesis_framing import Decoder, Frame, Kind, encode


def drive(ctx, dut, frame):
    ctx.set(dut.kind, frame.kind)
    if frame.kind == Kind.APPLICATION:
        ctx.set(dut.application, frame.body[0])
    elif frame.kind == Kind.REPLY:
        request_id, command, result, state, epoch = struct.unpack(">IBBBI", frame.body)
        for signal, value in (
                (dut.request_id, request_id), (dut.command, command),
                (dut.result, result), (dut.state, state), (dut.epoch, epoch)):
            ctx.set(signal, value)
    else:
        state, epoch = struct.unpack(">BI", frame.body)
        ctx.set(dut.state, state)
        ctx.set(dut.epoch, epoch)


async def capture(ctx, dut, frame):
    assert ctx.get(dut.ready) and not ctx.get(dut.busy)
    drive(ctx, dut, frame)
    ctx.set(dut.submit, 1)
    assert ctx.get(dut.accepted) and not ctx.get(dut.rejected)
    await ctx.tick()
    ctx.set(dut.submit, 0)
    assert ctx.get(dut.busy) and not ctx.get(dut.ready)


async def drain(ctx, dut, *, stalls=False):
    wire = bytearray()
    for cycle in range(300):
        if not ctx.get(dut.busy):
            assert not ctx.get(dut.tx_req) and not ctx.get(dut.tx_last)
            return bytes(wire)
        assert ctx.get(dut.tx_req) and not ctx.get(dut.ready)
        offered = (ctx.get(dut.tx_data), ctx.get(dut.tx_last))
        ack = not stalls or cycle % 3 == 2
        ctx.set(dut.tx_ack, ack)
        if ack:
            wire.append(offered[0])
            if offered[1]:
                assert offered[0] == 0x7e
        await ctx.tick()
        if not ack:
            assert (ctx.get(dut.tx_data), ctx.get(dut.tx_last)) == offered
    pytest.fail("Encoder did not finish within its bounded cycle budget")


def run(bench):
    dut = GenesisFrameTX()
    sim = Simulator(dut)
    sim.add_clock(1e-6)

    async def wrapped(ctx):
        await bench(ctx, dut)

    sim.add_testbench(wrapped)
    sim.run()


def test_every_application_byte_matches_codec_with_stalls():
    async def bench(ctx, dut):
        stream = bytearray()
        for value in range(256):
            frame = Frame.application(value)
            ctx.set(dut.tx_ack, 0)
            await capture(ctx, dut, frame)
            wire = await drain(ctx, dut, stalls=True)
            assert wire == encode(frame)
            assert len(wire) == (6 if value in (0x7e, 0x7d) else 5)
            stream.extend(wire)
        decoder = Decoder()
        assert decoder.feed(stream) == [Frame.application(v) for v in range(256)]
        decoder.finish()
    run(bench)


def test_reply_and_event_fields_match_codec_and_keep_boundaries():
    frames = [
        Frame.reply(request_id, command, result, state, epoch)
        for request_id, epoch in (
            (1, 0), (0xffffffff, 0xffffffff), (0x7e7d7e7d, 0x7d7e7d7e))
        for command in range(5)
        for result in range(2)
        for state in (*range(6), 0x84)
    ] + [Frame.event(state, epoch)
         for state in range(6) for epoch in (0, 0xffffffff, 0x7e7d7e7d)]

    async def bench(ctx, dut):
        stream = bytearray()
        for frame in frames:
            ctx.set(dut.tx_ack, 0)
            await capture(ctx, dut, frame)
            wire = await drain(ctx, dut, stalls=True)
            assert wire == encode(frame)
            stream.extend(wire)
        decoder = Decoder()
        assert decoder.feed(stream) == frames
        decoder.finish()
    run(bench)


@pytest.mark.parametrize("consumed", [0, 1, 3, 4, 5])
def test_producer_reset_and_input_changes_cannot_cancel_captured_frame(consumed):
    # APP 7E has six wire bytes. Reset before opening, after opening,
    # just before/after its escape prefix, or before the closing boundary.
    frame = Frame.application(0x7e)

    async def bench(ctx, dut):
        await capture(ctx, dut, frame)
        prefix = bytearray()
        for _ in range(consumed):
            prefix.append(ctx.get(dut.tx_data))
            ctx.set(dut.tx_ack, 1)
            await ctx.tick()
        ctx.set(dut.tx_ack, 0)
        ctx.set(dut.producer_reset, 1)
        drive(ctx, dut, Frame.reply(77, 3, 0, 4, 99))
        ctx.set(dut.submit, 1)
        assert not ctx.get(dut.accepted) and not ctx.get(dut.rejected)
        assert bytes(prefix) + await drain(ctx, dut, stalls=True) == encode(frame)
        assert not ctx.get(dut.ready) and not ctx.get(dut.accepted)
        await ctx.tick()
        assert not ctx.get(dut.busy) and not ctx.get(dut.tx_req)
        ctx.set(dut.submit, 0)
        ctx.set(dut.producer_reset, 0)
        ctx.set(dut.tx_ack, 0)
        # Subsequent records still work after the producer is released.
        following = Frame.event(4, 0x7e7d0102)
        await capture(ctx, dut, following)
        assert await drain(ctx, dut) == encode(following)
    run(bench)


def test_busy_encoder_does_not_accept_or_overwrite_another_record():
    first = Frame.reply(0x7e7d0001, 3, 0, 4, 0x7d7e0002)

    async def bench(ctx, dut):
        await capture(ctx, dut, first)
        drive(ctx, dut, Frame.application(99))
        ctx.set(dut.submit, 1)
        for _ in range(4):
            assert not ctx.get(dut.ready) and not ctx.get(dut.accepted)
            assert not ctx.get(dut.rejected)
            await ctx.tick()
        # Withdraw the unaccepted offer before the old frame finishes.
        ctx.set(dut.submit, 0)
        assert await drain(ctx, dut, stalls=True) == encode(first)
    run(bench)


@pytest.mark.parametrize("field,value", [
    ("kind", 0), ("kind", 2), ("kind", 5), ("kind", 255),
    ("request_id", 0), ("command", 5), ("command", 255),
    ("result", 2), ("result", 255), ("state", 6), ("state", 0x80),
    ("state", 0x83), ("state", 0x85), ("state", 0x86), ("state", 255),
])
def test_invalid_record_rejects_without_emitting_any_byte(field, value):
    async def bench(ctx, dut):
        drive(ctx, dut, Frame.reply(1, 3, 0, 4, 7))
        ctx.set(getattr(dut, field), value)
        ctx.set(dut.submit, 1)
        assert ctx.get(dut.ready) and ctx.get(dut.rejected)
        assert not ctx.get(dut.accepted)
        await ctx.tick()
        assert not ctx.get(dut.busy) and not ctx.get(dut.tx_req)
        ctx.set(dut.submit, 0)
        for bad_event_state in (6, 0x84):
            drive(ctx, dut, Frame.event(5, 7))
            ctx.set(dut.state, bad_event_state)
            ctx.set(dut.submit, 1)
            assert ctx.get(dut.rejected) and not ctx.get(dut.accepted)
            await ctx.tick()
            assert not ctx.get(dut.tx_req)
            ctx.set(dut.submit, 0)
        ctx.set(dut.tx_ack, 0)
        await capture(ctx, dut, Frame.application(65))
        assert await drain(ctx, dut) == encode(Frame.application(65))
    run(bench)
