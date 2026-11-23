"""Framed ingress and BREAK simulations; no serial device or live server."""
import struct

import pytest
from amaranth.sim import Simulator

from hardware.genesis_break_rx import GenesisBreakRX
from hardware.genesis_command_rx import GenesisCommandRX
from shared.genesis_framing import Frame, encode
from shared.genesis_image import frame


def wire(content):
    out = bytearray([0x7e])
    for byte in content:
        out.extend((0x7d, byte ^ 0x20) if byte in (0x7e, 0x7d) else (byte,))
    return bytes(out) + b"\x7e"


def run(bench, *, image_bytes=256, clock_hz=1000):
    d = GenesisCommandRX(clock_hz=clock_hz, image_bytes=image_bytes)
    sim = Simulator(d)
    sim.add_clock(1e-6)

    async def wrapper(ctx):
        output, completed, sent, errors = bytearray(), [], [], []

        async def tick():
            if ctx.get(d.transport_valid):
                output.append(ctx.get(d.transport_byte))
            if ctx.get(d.command_valid):
                completed.append((ctx.get(d.request_id), ctx.get(d.operation),
                                  ctx.get(d.epoch)))
            if ctx.get(d.command_sent):
                sent.append(ctx.get(d.operation))
            if ctx.get(d.transport_error):
                errors.append(True)
            await ctx.tick()

        async def send(raw, *, gap=20):
            for byte in raw:
                ctx.set(d.byte, byte)
                ctx.set(d.valid, 1)
                await tick()
                ctx.set(d.valid, 0)
                for _ in range(gap):
                    await tick()

        await bench(ctx, d, tick, send, output, completed, sent, errors)

    sim.add_testbench(wrapper)
    sim.run()


@pytest.mark.parametrize("op", [0, 2, 3, 4])
def test_short_command_waits_for_exact_closing_boundary(op):
    command = frame(op, 0x7e7d0102)
    encoded = encode(Frame.command(0x7d7e0304, command))

    async def bench(ctx, d, tick, send, out, completed, sent, errors):
        await send(encoded[:-1])
        assert not out and not completed and not sent and not ctx.get(d.failed)
        await send(encoded[-1:])
        assert bytes(out) == command
        assert completed == [(0x7d7e0304, op, 0x7e7d0102)]
        assert sent == [op] and not errors and not ctx.get(d.failed)
    run(bench)


def test_begin_streams_all_byte_values_and_completes_only_at_boundary():
    command = frame(1, 0x7d7e0001, 256)
    body = bytes(range(56)) + bytes(range(256))
    prefix = b"\x01\x02" + struct.pack(">I", 0x7e7d1234) + command

    async def bench(ctx, d, tick, send, out, completed, sent, errors):
        await send(wire(prefix)[:-1])
        assert bytes(out) == command and ctx.get(d.provisional_begin)
        assert not completed and sent == [1]
        await send(wire(body)[1:-1], gap=0)
        assert bytes(out) == command + body and not ctx.get(d.failed)
        assert not completed
        await send(b"\x7e")
        assert completed == [(0x7e7d1234, 1, 0x7d7e0001)]
        assert not errors and not ctx.get(d.failed)
    run(bench)


@pytest.mark.parametrize("bad", [
    b"CSI3", b"\x7e\x7e", b"\x7e\x02", b"\x7e\x01\x01",
    b"\x7e\x01\x02\x7d\x00", b"\x7e\x01\x02\x7d\x7e",
    wire(b"\x01\x02" + bytes(4) + frame(3, 1)),
    wire(b"\x01\x02" + struct.pack(">I", 1) + frame(3, 1) + b"x"),
    wire(b"\x01\x02" + struct.pack(">I", 1) + frame(1, 1, 257)),
])
def test_invalid_input_latches_until_explicit_recovery(bad):
    async def bench(ctx, d, tick, send, out, completed, sent, errors):
        await send(bad)
        assert ctx.get(d.failed) and errors and not out and not completed
        await send(encode(Frame.command(7, frame(3, 1))))
        assert not out and not completed
        ctx.set(d.recover, 1)
        await tick()
        ctx.set(d.recover, 0)
        assert not ctx.get(d.failed)
        await send(encode(Frame.command(8, frame(0, 0))))
        assert bytes(out) == frame(0, 0)
        assert completed == [(8, 0, 0)]
    run(bench)


@pytest.mark.parametrize("fault", ["short", "extra", "uart", "timeout", "overrun"])
def test_provisional_begin_failure_never_accepts_frame(fault):
    prefix = b"\x01\x02" + struct.pack(">I", 1) + frame(1, 0, 256)

    async def bench(ctx, d, tick, send, out, completed, sent, errors):
        await send(wire(prefix)[:-1], gap=0 if fault == "overrun" else 20)
        if fault == "overrun":
            await send(b"A", gap=0)
        elif fault == "short":
            await send(b"\x7e")
        elif fault == "extra":
            await send(wire(bytes(312))[1:-1], gap=0)
            await send(b"x")
        elif fault == "uart":
            ctx.set(d.uart_error, 1)
            await tick()
            ctx.set(d.uart_error, 0)
        else:
            for _ in range(2001):
                await tick()
        assert ctx.get(d.failed) and errors and not completed
        snapshot = bytes(out)
        await send(encode(Frame.command(9, frame(3, 1))))
        assert bytes(out) == snapshot and not completed
    run(bench)


def test_break_needs_continuous_low_then_continuous_high():
    d = GenesisBreakRX(clock_hz=200, baud=100)
    sim = Simulator(d)
    sim.add_clock(1e-6)

    async def bench(ctx):
        # An all-zero 8N1 byte cannot qualify BREAK.
        ctx.set(d.rx, 0)
        await ctx.tick().repeat(18)
        ctx.set(d.rx, 1)
        await ctx.tick().repeat(45)
        assert not ctx.get(d.blocked) and not ctx.get(d.recovered)
        ctx.set(d.rx, 0)
        await ctx.tick().repeat(45)
        assert ctx.get(d.blocked) and not ctx.get(d.recovered)
        ctx.set(d.rx, 1)
        await ctx.tick().repeat(20)
        assert ctx.get(d.blocked)
        ctx.set(d.rx, 0)
        await ctx.tick().repeat(5)
        assert ctx.get(d.blocked)
        ctx.set(d.rx, 1)
        pulses = 0
        for _ in range(50):
            await ctx.tick()
            pulses += ctx.get(d.recovered)
        assert pulses == 1 and not ctx.get(d.blocked)
    sim.add_testbench(bench)
    sim.run()
