"""Bounded SPI SDHC protocol engine. No application-RAM or capability interface."""
from amaranth import Array, Cat, Const, Elaboratable, Module, Mux, Signal

from .sd_spi import SDSPIByte, crc_byte

# Public command/error values are shared with the MMIO controller.
INIT, READ, WRITE, SYNC, ACK, CLEAR_BUFFER, REWIND, RESET = range(1, 9)
NONE, NO_CARD, NOT_READY, BLOCK_RANGE, BUFFER_INCOMPLETE, WRITE_PROTECTED, \
    UNSUPPORTED_CARD, TIMEOUT, CARD_STATUS, CRC, WRITE_REJECTED, REMOVED, \
    RESET_ABORTED = range(13)


class SDHCProtocol(Elaboratable):
    def __init__(self, *, clock_hz=25_000_000, init_divider=128, transfer_divider=4):
        if type(clock_hz) is not int or clock_hz < 1:
            raise ValueError("SD clock_hz must be a positive integer")
        self.clock_hz = clock_hz
        self.spi = SDSPIByte(init_divider=init_divider, transfer_divider=transfer_divider)
        self.abort = Signal()
        self.start = Signal()
        self.operation = Signal(3)
        self.block = Signal(32)
        self.busy, self.done = Signal(), Signal()
        self.error = Signal(4)
        self.block_count = Signal(32)
        self.write_protected = Signal()
        self.cs_n = Signal(init=1)
        self.buffer_addr = Signal(7)
        self.buffer_rdata = Signal(32)
        self.buffer_wdata = Signal(32)
        self.buffer_wen = Signal(4)

    def elaborate(self, platform):
        m = Module()
        m.submodules.spi = spi = self.spi
        cs = Signal(init=1)
        op, block = Signal(3), Signal(32)
        fast = Signal()
        byte_count = Signal(range(513))
        is_csd = Signal()
        crc16, received_crc = Signal(16), Signal(16)
        csd, csd_crc7 = Signal(128), Signal(7)
        cmd, arg, cmd_index, cmd_crc = Signal(6), Signal(32), Signal(range(6)), Signal(7)
        response, extra = Signal(8), Signal(32)
        extra_count, extra_left = Signal(range(5)), Signal(range(5))
        return_state = Signal(range(16))
        idle_bytes = Signal(range(11))
        total = Signal(range(self.clock_hz * 2 + 1))
        total_limit = Signal.like(total)
        wait = Signal(range(self.clock_hz + 1))
        wait_limit = Signal.like(wait)
        # Explicit return selectors, not bytecode, software tables or identities.
        C0, C8, C55, C41, C58, C59, C9, C17, C24, C13 = range(10)
        m.d.comb += [
            spi.reset.eq(self.abort), spi.fast.eq(fast),
            self.cs_n.eq(cs | self.abort),
            self.buffer_addr.eq(byte_count[2:9]),
            self.buffer_wdata.eq(spi.rx.replicate(4)),
        ]
        m.d.sync += self.done.eq(0)

        def xfer(value, following):
            m.d.comb += [spi.start.eq(1), spi.tx.eq(value)]
            with m.If(spi.ready):
                m.next = following

        def finish(error=NONE):
            m.d.sync += [self.busy.eq(0), self.done.eq(1),
                         self.error.eq(error), cs.eq(1)]
            m.next = "IDLE"

        def command(number, argument, target, extras=0):
            m.d.sync += [
                cmd.eq(number), arg.eq(argument), cmd_index.eq(0), cmd_crc.eq(0),
                return_state.eq(target), extra_count.eq(extras), extra.eq(0),
            ]
            m.next = "COMMAND_GAP"

        def r1_error():
            return Mux(response[3], CRC, CARD_STATUS)

        with m.FSM(init="IDLE") as fsm:
            with m.State("IDLE"):
                with m.If(self.start & ~self.abort):
                    m.d.sync += [
                        self.busy.eq(1), self.error.eq(0), op.eq(self.operation),
                        block.eq(self.block), total.eq(0), wait.eq(0),
                        total_limit.eq(Mux(
                            (self.operation == READ) | (self.operation == WRITE),
                            self.clock_hz * 3 // 2, self.clock_hz)),
                    ]
                    with m.If(self.operation == INIT):
                        m.d.sync += [
                            fast.eq(0), cs.eq(1), idle_bytes.eq(10),
                            self.block_count.eq(0), self.write_protected.eq(0),
                        ]
                        m.next = "STARTUP"
                    with m.Else():
                        m.d.sync += [fast.eq(1), cs.eq(0)]
                        m.next = "OPERATION"
            with m.State("STARTUP"):
                xfer(255, "STARTUP_WAIT")
            with m.State("STARTUP_WAIT"):
                with m.If(spi.done):
                    with m.If(idle_bytes == 1):
                        m.d.sync += cs.eq(0)
                        command(0, 0, C0)
                    with m.Else():
                        m.d.sync += idle_bytes.eq(idle_bytes - 1)
                        m.next = "STARTUP"
            with m.State("OPERATION"):
                with m.Switch(op):
                    with m.Case(READ):
                        command(17, block, C17)
                    with m.Case(WRITE):
                        command(24, block, C24)
                    with m.Case(SYNC):
                        m.d.sync += [wait.eq(0), wait_limit.eq(self.clock_hz)]
                        m.next = "BUSY_POLL"
                    with m.Default():
                        finish(CARD_STATUS)
            # At least eight idle clocks before each command, with CS asserted.
            with m.State("COMMAND_GAP"):
                xfer(255, "COMMAND_GAP_WAIT")
            with m.State("COMMAND_GAP_WAIT"):
                with m.If(spi.done):
                    m.next = "COMMAND_SEND"
            with m.State("COMMAND_SEND"):
                packet = Array([
                    0x40 | cmd, arg[24:32], arg[16:24], arg[8:16], arg[:8],
                    Cat(Const(1, 1), cmd_crc),
                ])
                xfer(packet[cmd_index], "COMMAND_SEND_WAIT")
            with m.State("COMMAND_SEND_WAIT"):
                with m.If(spi.done):
                    with m.If(cmd_index == 5):
                        m.d.sync += [wait.eq(0), wait_limit.eq(max(1, self.clock_hz // 10))]
                        m.next = "RESPONSE"
                    with m.Else():
                        packet = Array([0x40 | cmd, arg[24:32], arg[16:24],
                                        arg[8:16], arg[:8]])
                        m.d.sync += [
                            cmd_crc.eq(crc_byte(cmd_crc, packet[cmd_index], 7, 0x09)),
                            cmd_index.eq(cmd_index + 1),
                        ]
                        m.next = "COMMAND_SEND"
            with m.State("RESPONSE"):
                xfer(255, "RESPONSE_WAIT")
            with m.State("RESPONSE_WAIT"):
                with m.If(spi.done):
                    with m.If(~spi.rx[7]):
                        m.d.sync += response.eq(spi.rx)
                        with m.If(extra_count != 0):
                            m.d.sync += extra_left.eq(extra_count)
                            m.next = "EXTRA"
                        with m.Else():
                            m.next = "DISPATCH"
                    with m.Else():
                        m.next = "RESPONSE"
            with m.State("EXTRA"):
                xfer(255, "EXTRA_WAIT")
            with m.State("EXTRA_WAIT"):
                with m.If(spi.done):
                    m.d.sync += extra.eq(Cat(spi.rx, extra[:24]))
                    with m.If(extra_left == 1):
                        m.next = "DISPATCH"
                    with m.Else():
                        m.d.sync += extra_left.eq(extra_left - 1)
                        m.next = "EXTRA"
            with m.State("DISPATCH"):
                with m.Switch(return_state):
                    with m.Case(C0):
                        with m.If(response != 1):
                            finish(r1_error())
                        with m.Else():
                            command(8, 0x1aa, C8, 4)
                    with m.Case(C8):
                        with m.If(response[3]):
                            finish(CRC)
                        with m.Elif((response != 1) | (extra != 0x1aa)):
                            finish(UNSUPPORTED_CARD)
                        with m.Else():
                            command(55, 0, C55)
                    with m.Case(C55):
                        with m.If((response != 1) & (response != 0)):
                            finish(r1_error())
                        with m.Else():
                            command(41, 0x40000000, C41)
                    with m.Case(C41):
                        with m.If(response == 1):
                            command(55, 0, C55)
                        with m.Elif(response != 0):
                            finish(r1_error())
                        with m.Else():
                            command(58, 0, C58, 4)
                    with m.Case(C58):
                        with m.If(response[3]):
                            finish(CRC)
                        with m.Elif((response != 0) | (~extra[31]) | (~extra[30]) |
                                  ((extra & 0x00ff8000) == 0)):
                            finish(UNSUPPORTED_CARD)
                        with m.Else():
                            command(59, 1, C59)
                    with m.Case(C59):
                        with m.If(response[3]):
                            finish(CRC)
                        with m.Elif(response != 0):
                            finish(UNSUPPORTED_CARD)
                        with m.Else():
                            command(9, 0, C9)
                    with m.Case(C9, C17):
                        with m.If(response != 0):
                            finish(r1_error())
                        with m.Else():
                            m.d.sync += [
                                is_csd.eq(return_state == C9), byte_count.eq(0),
                                csd.eq(0), csd_crc7.eq(0), crc16.eq(0),
                                wait.eq(0), wait_limit.eq(max(1, self.clock_hz // 4)),
                            ]
                            m.next = "READ_TOKEN"
                    with m.Case(C24):
                        with m.If(response != 0):
                            finish(r1_error())
                        with m.Else():
                            m.d.sync += [byte_count.eq(0), crc16.eq(0)]
                            m.next = "WRITE_GAP"
                    with m.Case(C13):
                        with m.If((response != 0) | (extra != 0)):
                            finish(r1_error())
                        with m.Else():
                            finish()
            with m.State("READ_TOKEN"):
                xfer(255, "READ_TOKEN_WAIT")
            with m.State("READ_TOKEN_WAIT"):
                with m.If(spi.done):
                    with m.If(spi.rx == 0xfe):
                        m.next = "READ_DATA"
                    with m.Elif(spi.rx != 255):
                        finish(CARD_STATUS)
                    with m.Else():
                        m.next = "READ_TOKEN"
            with m.State("READ_DATA"):
                xfer(255, "READ_DATA_WAIT")
            with m.State("READ_DATA_WAIT"):
                with m.If(spi.done):
                    m.d.sync += crc16.eq(crc_byte(crc16, spi.rx, 16, 0x1021))
                    with m.If(is_csd):
                        m.d.sync += csd.eq(Cat(spi.rx, csd[:120]))
                        with m.If(byte_count < 15):
                            m.d.sync += csd_crc7.eq(crc_byte(csd_crc7, spi.rx, 7, 0x09))
                        with m.Elif((spi.rx[1:] != csd_crc7) | ~spi.rx[0]):
                            finish(CRC)
                    with m.Else():
                        m.d.comb += self.buffer_wen.eq(Const(1, 4) << byte_count[:2])
                    with m.If(byte_count == Mux(is_csd, 15, 511)):
                        # CSD CRC7 failure must win over the normal transition.
                        with m.If(~is_csd | ((spi.rx[1:] == csd_crc7) & spi.rx[0])):
                            m.next = "READ_CRC_HIGH"
                    with m.Else():
                        m.d.sync += byte_count.eq(byte_count + 1)
                        m.next = "READ_DATA"
            with m.State("READ_CRC_HIGH"):
                xfer(255, "READ_CRC_HIGH_WAIT")
            with m.State("READ_CRC_HIGH_WAIT"):
                with m.If(spi.done):
                    m.d.sync += received_crc.eq(spi.rx << 8)
                    m.next = "READ_CRC_LOW"
            with m.State("READ_CRC_LOW"):
                xfer(255, "READ_CRC_LOW_WAIT")
            with m.State("READ_CRC_LOW_WAIT"):
                with m.If(spi.done):
                    with m.If((received_crc | spi.rx) != crc16):
                        finish(CRC)
                    with m.Elif(is_csd):
                        with m.If((csd[126:128] != 1) | (csd[80:84] != 9) |
                                  (csd[48:70] >= 65536)):
                            finish(UNSUPPORTED_CARD)
                        with m.Else():
                            m.d.sync += [
                                self.block_count.eq((csd[48:70] + 1) << 10),
                                self.write_protected.eq(csd[12] | csd[13]),
                                fast.eq(1),
                            ]
                            finish()
                    with m.Else():
                        finish()
            with m.State("WRITE_GAP"):
                xfer(255, "WRITE_GAP_WAIT")
            with m.State("WRITE_GAP_WAIT"):
                with m.If(spi.done):
                    m.next = "WRITE_TOKEN"
            with m.State("WRITE_TOKEN"):
                xfer(0xfe, "WRITE_TOKEN_WAIT")
            with m.State("WRITE_TOKEN_WAIT"):
                with m.If(spi.done):
                    m.next = "WRITE_DATA"
            with m.State("WRITE_DATA"):
                xfer(self.buffer_rdata.word_select(byte_count[:2], 8), "WRITE_DATA_WAIT")
            with m.State("WRITE_DATA_WAIT"):
                with m.If(spi.done):
                    outgoing = self.buffer_rdata.word_select(byte_count[:2], 8)
                    m.d.sync += crc16.eq(crc_byte(crc16, outgoing, 16, 0x1021))
                    with m.If(byte_count == 511):
                        m.next = "WRITE_CRC_HIGH"
                    with m.Else():
                        m.d.sync += byte_count.eq(byte_count + 1)
                        m.next = "WRITE_DATA"
            with m.State("WRITE_CRC_HIGH"):
                xfer(crc16[8:16], "WRITE_CRC_HIGH_WAIT")
            with m.State("WRITE_CRC_HIGH_WAIT"):
                with m.If(spi.done):
                    m.next = "WRITE_CRC_LOW"
            with m.State("WRITE_CRC_LOW"):
                xfer(crc16[:8], "WRITE_CRC_LOW_WAIT")
            with m.State("WRITE_CRC_LOW_WAIT"):
                with m.If(spi.done):
                    m.d.sync += [wait.eq(0), wait_limit.eq(max(1, self.clock_hz // 10))]
                    m.next = "WRITE_RESPONSE"
            with m.State("WRITE_RESPONSE"):
                xfer(255, "WRITE_RESPONSE_WAIT")
            with m.State("WRITE_RESPONSE_WAIT"):
                with m.If(spi.done):
                    with m.If(spi.rx != 255):
                        with m.If((spi.rx & 0x1f) != 5):
                            finish(WRITE_REJECTED)
                        with m.Else():
                            m.d.sync += [wait.eq(0), wait_limit.eq(self.clock_hz)]
                            m.next = "BUSY_POLL"
                    with m.Else():
                        m.next = "WRITE_RESPONSE"
            with m.State("BUSY_POLL"):
                xfer(255, "BUSY_POLL_WAIT")
            with m.State("BUSY_POLL_WAIT"):
                with m.If(spi.done):
                    with m.If(spi.rx == 255):
                        command(13, 0, C13, 1)
                    with m.Else():
                        m.next = "BUSY_POLL"

        # Count elapsed core clocks, not SPI bytes or a resettable retry count.
        timed_states = [
            "RESPONSE", "RESPONSE_WAIT", "EXTRA", "EXTRA_WAIT",
            "READ_TOKEN", "READ_TOKEN_WAIT", "WRITE_RESPONSE", "WRITE_RESPONSE_WAIT",
            "BUSY_POLL", "BUSY_POLL_WAIT",
        ]
        timed = Const(0)
        for state in timed_states:
            timed = timed | fsm.ongoing(state)
        with m.If(self.busy):
            m.d.sync += total.eq(total + 1)
            with m.If(timed):
                m.d.sync += wait.eq(wait + 1)
            with m.If((total >= total_limit - 1) |
                      (timed & (wait >= wait_limit - 1))):
                m.d.sync += [
                    self.busy.eq(0), self.done.eq(1), self.error.eq(TIMEOUT),
                    cs.eq(1), fsm.state.eq(fsm.encoding["IDLE"]),
                ]
                m.d.comb += [spi.reset.eq(1), self.buffer_wen.eq(0)]
        with m.If(self.abort):
            m.d.sync += [
                self.busy.eq(0), self.done.eq(0), self.error.eq(0), cs.eq(1),
                self.block_count.eq(0), self.write_protected.eq(0),
                fsm.state.eq(fsm.encoding["IDLE"]),
            ]
            m.d.comb += self.buffer_wen.eq(0)
        return m
