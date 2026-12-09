"""Actual CSI3 lifecycle + framed serial; synthetic application/validator only."""
import struct
from types import SimpleNamespace

from amaranth import Module, Signal
from amaranth import ResetInserter
from amaranth.sim import Simulator

from hardware.genesis_runtime import runtime_module
from hardware.genesis_serial import GenesisSerial
from shared.genesis_framing import Decoder, Frame, Kind, encode
from shared.genesis_image import frame
from hardware.genesis_break_rx import GenesisBreakRX
from hardware.uart_rx import UartRx
from hardware.uart_tx import UartTx


def test_framed_lifecycle_replies_and_hardware_assigned_application_types():
    m = Module()
    m.submodules.transport = tr = runtime_module("starter_transport").StarterTransport(
        clock_hz=1000, general_image=True, combined_image=True,
        boot_metadata_frame=True)
    app = SimpleNamespace(tx_req=Signal(), tx_data=Signal(8), tx_ack=Signal())
    m.submodules.route = route = GenesisSerial(tr, app, clock_hz=1000)
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        decoder, received, wire = Decoder(), [], bytearray()

        async def tick():
            if ctx.get(route.tx_start):
                byte = ctx.get(route.tx_data)
                wire.append(byte)
                received.extend(decoder.feed(bytes([byte])))
            await ctx.tick()

        async def idle(n=50):
            ctx.set(route.valid, 0)
            for _ in range(n):
                await tick()

        async def send(raw, *, gap=20):
            for byte in raw:
                ctx.set(route.valid, 1)
                ctx.set(route.byte, byte)
                await tick()
                await idle(gap)
            await idle()

        async def command(request_id, op, epoch, payload=b""):
            raw = frame(op, epoch, 131072 if op == 1 else 0) + payload
            await send(encode(Frame.command(request_id, raw)))

        ctx.set(route.ready, 1)
        ctx.set(tr.control.start_ready, 1)
        await command(1, 0, 0)
        assert received.pop(0) == Frame.reply(1, 0, 0, 0, 0)
        # fault_catastrophic must not assert bit 7 while HELD.
        ctx.set(route.fault_catastrophic, 1)
        await command(11, 0, 0)
        assert received.pop(0) == Frame.reply(11, 0, 0, 0, 0)
        ctx.set(route.fault_catastrophic, 0)
        # A complete but illegal START must receive REJECTED, not a fabricated
        # RUNNING reply. Truncating the closing delimiter cannot act at all.
        await command(2, 3, 0)
        assert received.pop(0) == Frame.reply(2, 3, 1, 0, 0)
        partial = encode(Frame.command(3, frame(3, 0)))[:-1]
        await send(partial)
        assert not received and ctx.get(tr.control.state) == tr.control.HELD
        await send(b"\x7e")
        assert received.pop(0) == Frame.reply(3, 3, 1, 0, 0)

        # All application bytes—including a legacy READY lookalike—must be APP,
        # never raw serial or a forged REPLY.
        lookalike = b"CS\x03\0\0\0\0\x07\x7e\x7d"
        for byte in lookalike:
            ctx.set(app.tx_data, byte)
            ctx.set(app.tx_req, 1)
            for _ in range(100):
                accepted = ctx.get(app.tx_ack)
                await tick()
                if accepted:
                    break
            else:
                raise AssertionError("Application byte not accepted")
            ctx.set(app.tx_req, 0)
            await idle()
        assert received == [Frame.application(v) for v in lookalike]
        received.clear()

        # Send BEGIN prefix with bounded test-only gap, then stream all bytes
        # one per cycle. This tests the real fixed-size CSI3 word receiver.
        payload = bytes(56 + 131072)
        content = Frame.command(4, frame(1, 0, 131072) + payload)
        encoded = encode(content)
        await send(encoded[:23])
        assert ctx.get(tr.control.state) == tr.control.LOADING
        assert ctx.get(tr.control.epoch) == 1 and not received
        await send(encoded[23:], gap=0)
        assert not ctx.get(route.failed)
        assert ctx.get(tr.control.words_received) == 32768
        assert received.pop(0) == Frame.reply(4, 1, 0, 1, 1)
        await command(5, 2, 1)
        assert ctx.get(tr.control.state) == tr.control.VERIFYING
        assert not received  # FINISH cannot claim success before validation.
        ctx.set(tr.control.validation_epoch, 1)
        ctx.set(tr.control.validation_ok, 1)
        ctx.set(tr.control.validation_valid, 1)
        await tick()
        ctx.set(tr.control.validation_valid, 0)
        await idle()
        assert received.pop(0) == Frame.reply(5, 2, 0, 3, 1)
        # A QUERY must remain a QUERY, including when READY, and bit 7 stays 0.
        ctx.set(route.fault_catastrophic, 1)
        await command(6, 0, 0)
        assert received.pop(0) == Frame.reply(6, 0, 0, 3, 1)
        ctx.set(route.fault_catastrophic, 0)
        await command(7, 3, 1)
        assert received.pop(0) == Frame.reply(7, 3, 0, 4, 1)
        assert ctx.get(tr.control.state) == tr.control.RUNNING

        # Recovery clears parser state, not a running execution or its epoch.
        await send(b"x")
        assert ctx.get(route.failed)
        assert ctx.get(tr.control.state) == tr.control.RUNNING
        ctx.set(route.recover, 1)
        await tick()
        ctx.set(route.recover, 0)
        await idle()
        await command(8, 0, 0)
        assert received.pop(0) == Frame.reply(8, 0, 0, 4, 1)
        # Bit 7 (0x80) reports latched core.fault_catastrophic while RUNNING.
        ctx.set(route.fault_catastrophic, 1)
        await command(9, 0, 0)
        assert received.pop(0) == Frame.reply(9, 0, 0, 0x84, 1)
        # Rejected ABORT while RUNNING preserves 0x84 in its REPLY state byte.
        await command(10, 4, 1)
        assert received.pop(0) == Frame.reply(10, 4, 1, 0x84, 1)
        ctx.set(route.fault_catastrophic, 0)
        await command(12, 0, 0)
        assert received.pop(0) == Frame.reply(12, 0, 0, 4, 1)
        decoder.finish()
    sim.add_testbench(bench)
    sim.run()


def test_modeled_uart_break_recovers_rx_without_truncating_application_tx():
    m = Module()
    m.submodules.transport = tr = runtime_module("starter_transport").StarterTransport(
        clock_hz=160, general_image=True, combined_image=True,
        boot_metadata_frame=True)
    app = SimpleNamespace(tx_req=Signal(), tx_data=Signal(8), tx_ack=Signal())
    m.submodules.route = route = GenesisSerial(tr, app, clock_hz=160)
    m.submodules.breaker = breaker = GenesisBreakRX(clock_hz=160, baud=10)
    receiver = UartRx(clk_freq=160, baud=10)
    m.submodules.receiver = ResetInserter(breaker.blocked)(receiver)
    m.submodules.transmitter = transmitter = UartTx(clk_freq=160, baud=10)
    m.submodules.observer = observer = UartRx(clk_freq=160, baud=10)
    pin = Signal(init=1)
    m.d.comb += [
        breaker.rx.eq(pin), receiver.rx.eq(pin),
        route.recover.eq(breaker.recovered),
        route.valid.eq(receiver.valid), route.byte.eq(receiver.data),
        route.error.eq(receiver.error),
        route.ready.eq(~transmitter.busy & ~transmitter.done),
        transmitter.start.eq(route.tx_start), transmitter.data.eq(route.tx_data),
        observer.rx.eq(transmitter.tx)]
    sim = Simulator(m)
    sim.add_clock(1e-6)
    received = []
    decoder = Decoder()

    async def observe(ctx):
        while True:
            if ctx.get(observer.valid):
                received.extend(decoder.feed(bytes([ctx.get(observer.data)])))
            assert not ctx.get(observer.error)
            await ctx.tick()

    async def bench(ctx):
        ctx.set(app.tx_req, 1)
        ctx.set(app.tx_data, 0x7e)
        await ctx.tick()
        ctx.set(app.tx_req, 0)  # Producer withdrawal cannot truncate captured TX.
        await ctx.tick().repeat(100)
        ctx.set(pin, 0)
        await ctx.tick().repeat(350)
        assert ctx.get(breaker.blocked) and ctx.get(route.failed)
        ctx.set(pin, 1)
        await ctx.tick().repeat(1000)
        assert not ctx.get(route.failed) and not ctx.get(breaker.blocked)
        assert received == [Frame.application(0x7e)]
        # Fresh QUERY after explicit BREAK and guard interval, through the
        # actual UART bit receiver rather than a recovery-only fixture pulse.
        for byte in encode(Frame.command(7, frame(0, 0))):
            for bit in (0, *(byte >> n & 1 for n in range(8)), 1):
                ctx.set(pin, bit)
                await ctx.tick().repeat(16)
            await ctx.tick().repeat(4)
        await ctx.tick().repeat(4000)
        assert received == [Frame.application(0x7e), Frame.reply(7, 0, 0, 0, 0)]
        assert ctx.get(tr.control.epoch) == 0
        assert ctx.get(tr.control.state) == tr.control.HELD
        decoder.finish()

    sim.add_testbench(observe, background=True)
    sim.add_testbench(bench)
    sim.run()
