"""Approved shared-Artix7 SD registers with a private, non-DMA sector buffer."""
from amaranth import Cat, Elaboratable, Module, Mux, Signal, unsigned
from amaranth.lib.cdc import FFSynchronizer
from amaranth.lib.memory import Memory

from .sd_protocol import (
    SDHCProtocol, INIT, READ, WRITE, SYNC, ACK, CLEAR_BUFFER, REWIND, RESET,
    NO_CARD, NOT_READY, BLOCK_RANGE, WRITE_PROTECTED, BUFFER_INCOMPLETE, REMOVED,
    RESET_ABORTED,
)

SD_COMMAND, SD_STATUS, SD_ERROR, SD_BLOCK, SD_DATA, SD_INDEX, \
    SD_BLOCK_COUNT, SD_BLOCK_BYTES = range(0x40000300, 0x40000320, 4)


class GenesisSD(Elaboratable):
    def __init__(self, bus, *, clock_hz=25_000_000, init_divider=128, transfer_divider=4):
        self.bus = bus
        self.enabled, self.reset = Signal(), Signal()
        self.card_present, self.present = Signal(), Signal()
        self.ready, self.busy, self.done = Signal(), Signal(), Signal()
        self.error = Signal(4)
        self.read_valid, self.write_full = Signal(), Signal()
        self.block, self.block_count = Signal(32), Signal(32)
        self.index = Signal(range(129))
        self.write_protected = Signal()
        self.protocol = SDHCProtocol(clock_hz=clock_hz, init_divider=init_divider,
                                     transfer_divider=transfer_divider)
        self.cs_n, self.sck = self.protocol.cs_n, self.protocol.spi.sck
        self.mosi, self.miso = self.protocol.spi.mosi, self.protocol.spi.miso

    def elaborate(self, platform):
        m = Module()
        m.submodules.presence = FFSynchronizer(self.card_present, self.present, init=0)
        m.submodules.protocol = engine = self.protocol
        m.submodules.sector = memory = Memory(shape=unsigned(32), depth=128, init=[])
        rd = memory.read_port(domain="comb")
        wr = memory.write_port(granularity=8)
        fill = Signal()
        previously_present = Signal()
        removed = previously_present & ~self.present
        m.d.sync += previously_present.eq(self.present)
        operation = Signal(3)
        command_ok, read_ok, write_ok = Signal(), Signal(), Signal()
        p = self.bus
        accepted = p.ready & ~p.error
        command_write = accepted & p.write & (p.address == SD_COMMAND)
        resetting = command_write & (p.wdata == RESET)
        async_command = (p.wdata >= INIT) & (p.wdata <= SYNC)
        m.d.comb += [
            command_ok.eq(Mux(
                p.wdata == RESET, 1,
                ~self.busy & Mux(
                    p.wdata == ACK, 1,
                    ~self.done & (
                        async_command | (p.wdata == CLEAR_BUFFER) |
                        ((p.wdata == REWIND) & self.read_valid)))) &
                (~removed | (p.wdata == ACK) | (p.wdata == RESET))),
            read_ok.eq(
                (p.address == SD_STATUS) | (p.address == SD_ERROR) |
                (p.address == SD_BLOCK) | (p.address == SD_INDEX) |
                (p.address == SD_BLOCK_COUNT) | (p.address == SD_BLOCK_BYTES) |
                ((p.address == SD_DATA) & ~removed & ~self.busy & self.read_valid &
                 (self.index < 128))),
            write_ok.eq(
                ((p.address == SD_COMMAND) & command_ok) |
                ((p.address == SD_BLOCK) & ~removed & ~self.busy & ~self.done) |
                ((p.address == SD_DATA) & ~removed & ~self.busy & ~self.done & fill &
                 (self.index < 128))),
            p.ready.eq(self.enabled & ~self.reset & (p.read | p.write)),
            p.error.eq(p.ready & ((p.read & p.write) |
                                  (p.read & ~read_ok) | (p.write & ~write_ok))),
            engine.abort.eq(self.reset | resetting | ~self.present),
            engine.operation.eq(p.wdata[:3]), engine.block.eq(self.block),
            rd.addr.eq(Mux(self.busy, engine.buffer_addr, self.index[:7])),
            engine.buffer_rdata.eq(rd.data),
            wr.addr.eq(Mux(self.busy, engine.buffer_addr, self.index[:7])),
            wr.data.eq(Mux(self.busy, engine.buffer_wdata, p.wdata)),
            wr.en.eq(Mux(
                self.reset | resetting | removed | (self.busy & ~self.present), 0,
                Mux(self.busy, engine.buffer_wen,
                    Mux(accepted & p.write & (p.address == SD_DATA), 15, 0)))),
        ]
        status = Cat(self.present, self.ready, self.busy, self.done,
                     self.done & (self.error != 0), self.read_valid,
                     self.write_full, self.write_protected & self.ready)
        response = Signal(32)
        with m.Switch(p.address):
            with m.Case(SD_STATUS):
                m.d.comb += response.eq(status)
            with m.Case(SD_ERROR):
                m.d.comb += response.eq(self.error)
            with m.Case(SD_BLOCK):
                m.d.comb += response.eq(self.block)
            with m.Case(SD_DATA):
                m.d.comb += response.eq(rd.data)
            with m.Case(SD_INDEX):
                m.d.comb += response.eq(self.index)
            with m.Case(SD_BLOCK_COUNT):
                m.d.comb += response.eq(self.block_count)
            with m.Case(SD_BLOCK_BYTES):
                m.d.comb += response.eq(512)
        m.d.sync += [
            p.rvalid.eq(p.ready & p.read), p.rerror.eq(p.error),
            p.rdata.eq(Mux(p.error, 0, response)),
        ]

        def invalidate():
            m.d.sync += [
                self.ready.eq(0), self.block_count.eq(0), self.write_protected.eq(0),
                self.read_valid.eq(0), self.write_full.eq(0), fill.eq(0),
                self.index.eq(0),
            ]

        with m.If(self.reset):
            invalidate()
            m.d.sync += [
                self.busy.eq(0), self.done.eq(0), self.error.eq(0),
                self.block.eq(0), p.rvalid.eq(0), p.rerror.eq(0), p.rdata.eq(0),
            ]
        with m.Elif(~self.present & self.busy):
            invalidate()
            m.d.sync += [self.busy.eq(0), self.done.eq(1), self.error.eq(REMOVED)]
        with m.Elif(resetting):
            invalidate()
            m.d.sync += [
                self.block.eq(0), self.busy.eq(0), self.done.eq(self.busy),
                self.error.eq(Mux(self.busy, RESET_ABORTED, 0)),
            ]
        with m.Else():
            with m.If(removed):
                invalidate()
            with m.If(engine.done & self.busy):
                m.d.sync += [self.busy.eq(0), self.done.eq(1), self.error.eq(engine.error)]
                with m.If(engine.error != 0):
                    invalidate()
                with m.Elif(operation == INIT):
                    m.d.sync += [
                        self.ready.eq(1), self.block_count.eq(engine.block_count),
                        self.write_protected.eq(engine.write_protected),
                    ]
                with m.Elif(operation == READ):
                    m.d.sync += [self.read_valid.eq(1), self.index.eq(0)]
            with m.If(accepted & (p.address == SD_DATA)):
                m.d.sync += self.index.eq(self.index + 1)
                with m.If(p.write & (self.index == 127)):
                    m.d.sync += [self.write_full.eq(1), fill.eq(0)]
            with m.If(accepted & p.write & (p.address == SD_BLOCK)):
                m.d.sync += self.block.eq(p.wdata)
            with m.If(command_write):
                with m.Switch(p.wdata):
                    with m.Case(ACK):
                        m.d.sync += [self.done.eq(0), self.error.eq(0)]
                    with m.Case(CLEAR_BUFFER):
                        m.d.sync += [
                            fill.eq(1), self.index.eq(0),
                            self.read_valid.eq(0), self.write_full.eq(0),
                        ]
                    with m.Case(REWIND):
                        m.d.sync += self.index.eq(0)
                    with m.Case(INIT, READ, WRITE, SYNC):
                        preflight = Signal(4)
                        m.d.comb += preflight.eq(Mux(
                            ~self.present, NO_CARD, Mux(
                                (p.wdata != INIT) & ~self.ready, NOT_READY, Mux(
                                    ((p.wdata == READ) | (p.wdata == WRITE)) &
                                    (self.block >= self.block_count), BLOCK_RANGE, Mux(
                                        (p.wdata == WRITE) & self.write_protected,
                                        WRITE_PROTECTED, Mux(
                                            (p.wdata == WRITE) & ~self.write_full,
                                            BUFFER_INCOMPLETE, 0))))))
                        m.d.sync += [
                            self.done.eq(preflight != 0), self.error.eq(preflight),
                            operation.eq(p.wdata[:3]),
                        ]
                        with m.If((p.wdata == INIT) | (p.wdata == READ) |
                                  (p.wdata == WRITE)):
                            m.d.sync += [
                                self.read_valid.eq(0), self.write_full.eq(0), fill.eq(0),
                                self.index.eq(0),
                            ]
                        with m.If(p.wdata == INIT):
                            invalidate()
                        with m.If(preflight == 0):
                            m.d.comb += engine.start.eq(1)
                            m.d.sync += self.busy.eq(1)
        return m
