"""TX/STATUS routing and modeled wire contention; no physical UART evidence."""
from types import SimpleNamespace

from amaranth import Module, Signal
from amaranth.sim import Simulator

from hardware.genesis_leds import LED0
from hardware.genesis_peripherals import GenesisPeripherals
from hardware.genesis_runtime import runtime_module
from hardware.genesis_uart import UART_TX, UART_STATUS
from hardware.uart_rx import UartRx
from hardware.uart_tx import UartTx


def peripherals():
    port = runtime_module("candidate_memory").Port
    return GenesisPeripherals(port("cpu_mmio"), port_factory=port)


def serial_fixture(m, devices, *, framed=False):
    """Synthetic installer producer; real arbiter, transmitter and wire observer."""
    if framed:
        from hardware.genesis_serial import GenesisSerial
        m.submodules.transport = tr = runtime_module(
            "starter_transport").StarterTransport(
                clock_hz=160, general_image=True, combined_image=True,
                boot_metadata_frame=True)
    else:
        tr = SimpleNamespace(**{
            key: Signal(8 if key in ("byte", "tx_byte") else 1)
            for key in ("maintenance", "valid", "error", "byte",
                        "tx_req", "tx_byte", "tx_last", "tx_ack")})
    app = devices.uart
    m.submodules.route = route = (
        GenesisSerial(tr, app, clock_hz=160) if framed else
        runtime_module("candidate_serial").CandidateSerial(tr, application=app))
    m.submodules.wire = wire = UartTx(clk_freq=160, baud=10)
    # Test-only observer of the modeled TX pin; not an application RX register.
    m.submodules.observer = observer = UartRx(clk_freq=160, baud=10)
    m.d.comb += [
        route.ready.eq(~wire.busy & ~wire.done),
        wire.start.eq(route.tx_start), wire.data.eq(route.tx_data),
        app.wire_busy.eq(wire.busy), app.wire_done.eq(wire.done),
        app.installer_busy.eq(route.application_blocked),
        observer.rx.eq(wire.tx),
    ]
    if not framed:
        m.d.comb += route.maintenance.eq(1)
    return route, tr, wire, observer


def test_shared_led_uart_registers_boundaries_queue_and_reset():
    d = peripherals()
    p, app = d.bus, d.uart
    sim = Simulator(d)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(d.enabled, 1)
        ctx.set(d.reset, 1)
        await ctx.tick()
        assert not ctx.get(app.pending) and not ctx.get(app.tx_req)
        ctx.set(d.reset, 0)

        async def write(address, value, *, valid=True):
            ctx.set(p.address, address)
            ctx.set(p.wdata, value)
            ctx.set(p.write, 1)
            assert ctx.get(p.ready) and bool(ctx.get(p.error)) != valid
            await ctx.tick()
            ctx.set(p.write, 0)

        async def read(address, expected=None):
            ctx.set(p.address, address)
            ctx.set(p.read, 1)
            assert ctx.get(p.ready)
            assert bool(ctx.get(p.error)) == (expected is None)
            await ctx.tick()
            ctx.set(p.read, 0)
            assert ctx.get(p.rvalid)
            assert bool(ctx.get(p.rerror)) == (expected is None)
            if expected is not None:
                assert ctx.get(p.rdata) == expected

        await write(LED0, 1)
        await read(UART_STATUS, 0)
        await read(LED0, 1)
        for value in (0, 65, 255):
            await write(UART_TX, value)
            assert ctx.get(app.pending) and ctx.get(app.tx_data) == value
            await read(UART_STATUS, 1)
            await write(UART_TX, 66, valid=False)
            assert ctx.get(app.pending) and ctx.get(app.tx_data) == value
            ctx.set(app.tx_ack, 1)
            await ctx.tick()
            ctx.set(app.tx_ack, 0)
            assert not ctx.get(app.pending)
            await read(UART_STATUS, 0)
        for source in (app.wire_busy, app.wire_done, app.installer_busy):
            ctx.set(source, 1)
            await read(UART_STATUS, 1)
            ctx.set(source, 0)
            await read(UART_STATUS, 0)
        for value in (256, 0xffffffff):
            await write(UART_TX, value, valid=False)
            assert not ctx.get(app.pending)
        await read(UART_TX)
        await write(UART_STATUS, 0, valid=False)
        for address in (
                UART_TX + 1, UART_TX + 2, UART_TX + 3,
                *range(0x40000048, 0x40000060, 4),
                0x40000014, 0x40000018, 0x4000001c,
                0x40000060, 0x40001040, 0x40010040):
            await write(address, 65, valid=False)
            await read(address)
            assert not ctx.get(app.pending)
            assert ctx.get(d.leds.on) == 1
        ctx.set(p.address, UART_TX)
        ctx.set(p.wdata, 65)
        ctx.set(p.read, 1)
        ctx.set(p.write, 1)
        assert ctx.get(p.error)
        await ctx.tick()
        assert not ctx.get(app.pending)
        ctx.set(p.read, 0)
        ctx.set(p.write, 0)
        # Consecutive cross-bank reads must not relabel old responses.
        for address, value in ((LED0, 1), (UART_STATUS, 0), (LED0, 1)):
            ctx.set(p.address, address)
            ctx.set(p.read, 1)
            await ctx.tick()
            assert ctx.get(p.rvalid) and not ctx.get(p.rerror)
            assert ctx.get(p.rdata) == value
        ctx.set(p.read, 0)
        await ctx.tick()
        assert not ctx.get(p.rvalid)
        # The holding byte absorbs a wire/installer race after STATUS was read.
        ctx.set(app.installer_busy, 1)
        await write(UART_TX, 90)
        ctx.set(d.enabled, 0)
        ctx.set(p.write, 1)
        assert not ctx.get(p.ready)
        await ctx.tick()
        ctx.set(p.write, 0)
        assert ctx.get(app.pending) and ctx.get(app.tx_data) == 90
        ctx.set(d.reset, 1)
        assert not ctx.get(app.tx_req)
        await ctx.tick()
        assert not ctx.get(app.pending) and ctx.get(app.tx_data) == 0
        assert not ctx.get(p.rvalid) and ctx.get(d.leds.on) == 0

    sim.add_testbench(bench)
    sim.run()


def test_installer_reply_is_atomic_and_reset_does_not_truncate_wire_byte():
    m = Module()
    m.submodules.devices = d = peripherals()
    route, tr, wire, observer = serial_fixture(m, d)
    p = d.bus
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(d.enabled, 1)
        ctx.set(d.reset, 1)
        await ctx.tick()
        ctx.set(d.reset, 0)
        # The input channel remains installer-only, even with application TX.
        ctx.set(route.valid, 1)
        ctx.set(route.error, 1)
        ctx.set(route.byte, 0x5a)
        assert ctx.get(tr.valid) and ctx.get(tr.error) and ctx.get(tr.byte) == 0x5a
        ctx.set(route.valid, 0)
        ctx.set(route.error, 0)

        async def enqueue(value):
            ctx.set(p.address, UART_TX)
            ctx.set(p.wdata, value)
            ctx.set(p.write, 1)
            assert ctx.get(p.ready) and not ctx.get(p.error)
            await ctx.tick()
            ctx.set(p.write, 0)

        await enqueue(ord("A"))
        assert ctx.get(route.tx_start) and ctx.get(route.tx_data) == ord("A")
        await ctx.tick()  # A is now in the actual UART shifter.
        assert ctx.get(wire.busy) and not ctx.get(d.uart.pending)
        await enqueue(ord("B"))
        reply = b"CS\x04\x00\x00\x00\x00\x09"
        index, observed, started = 0, [], [ord("A")]
        ctx.set(tr.tx_req, 1)
        ctx.set(tr.tx_byte, reply[0])
        for _ in range(2200):
            assert not ctx.get(observer.error)
            if ctx.get(observer.valid):
                observed.append(ctx.get(observer.data))
            if ctx.get(wire.busy) or ctx.get(wire.done):
                assert not ctx.get(route.tx_start)
            if ctx.get(route.tx_start):
                started.append(ctx.get(route.tx_data))
            advance = ctx.get(tr.tx_ack)
            if (len(observed) == 10 and not ctx.get(wire.busy) and
                    not ctx.get(wire.done) and not ctx.get(d.uart.pending)):
                break
            await ctx.tick()
            if advance:
                index += 1
                ctx.set(tr.tx_req, index < len(reply))
                if index < len(reply):
                    ctx.set(tr.tx_byte, reply[index])
                    ctx.set(tr.tx_last, index == len(reply) - 1)
        else:
            raise AssertionError(("Contended TX timed out", started, observed))
        expected = list(b"A" + reply + b"B")
        assert started == expected and observed == expected
        assert index == len(reply) and not ctx.get(d.uart.busy)
        # Reset discards D in the holding buffer, but C already on wire finishes.
        await enqueue(ord("C"))
        assert ctx.get(route.tx_start) and ctx.get(route.tx_data) == ord("C")
        await ctx.tick()
        await enqueue(ord("D"))
        ctx.set(d.reset, 1)
        await ctx.tick()
        assert not ctx.get(d.uart.pending)
        ctx.set(d.reset, 0)
        tail = []
        for _ in range(200):
            assert not ctx.get(observer.error)
            assert not ctx.get(route.tx_start)
            if ctx.get(observer.valid):
                tail.append(ctx.get(observer.data))
            await ctx.tick()
        assert tail == [ord("C")] and not ctx.get(wire.busy)

    sim.add_testbench(bench)
    sim.run()
