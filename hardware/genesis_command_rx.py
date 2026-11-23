"""Strict framed command ingress for the Genesis CSI3 runtime path.

Small commands are buffered through their closing delimiter before any CSI3
byte reaches StarterTransport. BEGIN is provisional: its validated CSI3 header
is forwarded immediately, then metadata, digest and image bytes stream without
a second image buffer. Any malformed, interrupted, overlong or unaccepted
input latches failure; callers may clear only the parser with recover.
"""
from amaranth import Cat, Elaboratable, Module, Mux, Signal

from shared.genesis_framing import BOUNDARY, ESCAPE, VERSION, Kind


class GenesisCommandRX(Elaboratable):
    def __init__(self, *, clock_hz=25_000_000, image_bytes=131072):
        if type(clock_hz) is not int or clock_hz <= 0:
            raise ValueError("clock_hz must be a positive integer")
        if type(image_bytes) is not int or image_bytes <= 0:
            raise ValueError("image_bytes must be a positive integer")
        self.clock_hz, self.image_bytes = clock_hz, image_bytes

        self.valid = Signal()
        self.byte = Signal(8)
        self.uart_error = Signal()
        self.recover = Signal()

        self.transport_valid = Signal()
        self.transport_byte = Signal(8)
        self.transport_error = Signal()

        # A pulse at exact closing-boundary acceptance. BEGIN's lifecycle
        # acceptance is separately provisional and may precede this pulse.
        self.command_valid = Signal()
        self.request_id = Signal(32)
        self.operation = Signal(8)
        self.epoch = Signal(32)
        self.failed = Signal()
        self.provisional_begin = Signal()

    def elaborate(self, platform):
        m = Module()
        WAIT, FRAME, REPLAY, BEGIN = range(4)
        phase = Signal(2, init=WAIT)
        in_frame = Signal()
        escaped = Signal()
        count = Signal(range(131143))
        expected = Signal(range(131143))
        header = Signal(176)
        replay = Signal(4)
        gap = Signal(range(self.clock_hz * 2 + 1))
        failure_pulse = Signal()
        command_pulse = Signal()
        last_request = Signal(32)
        last_op = Signal(8)
        last_epoch = Signal(32)
        provisional = Signal()

        current = self.byte
        is_boundary = current == BOUNDARY
        is_escape = current == ESCAPE
        decoded = Signal(8)
        decoded_valid = Signal()
        next_header = Cat(Mux(escaped, current ^ 0x20, current), header[:168])
        command_header = next_header[:128]
        req = Cat(next_header[128:136], next_header[136:144],
                  next_header[144:152], next_header[152:160])
        op = command_header[88:96]
        cmd_image = command_header[80:88]
        reserved = command_header[64:80]
        cmd_epoch = command_header[32:64]
        length = command_header[:32]
        begin_ok = ((op == 1) & (length == self.image_bytes))
        short_ok = (((op == 0) | (op == 2) | (op == 3) | (op == 4)) &
                    (length == 0))
        header_ok = (
            (next_header[168:176] == VERSION) &
            (next_header[160:168] == Kind.COMMAND) &
            (req != 0) &
            (command_header[96:128] == int.from_bytes(b"CSI3", "big")) &
            (cmd_image == 0) & (reserved == 0) &
            (begin_ok | short_ok))
        expected_after_header = 22 + 48 + self.image_bytes
        # Actual outer content counts version/kind plus the 20-byte command
        # prefix; BEGIN then carries 16 metadata, 32 digest and image bytes.
        m.d.comb += [
            decoded.eq(Mux(escaped, self.byte ^ 0x20, self.byte)),
            decoded_valid.eq(self.valid & in_frame & ~is_boundary &
                              (~escaped | ((self.byte == (BOUNDARY ^ 0x20)) |
                                           (self.byte == (ESCAPE ^ 0x20)))) &
                              (~is_escape | escaped)),
            self.provisional_begin.eq(provisional),
            self.request_id.eq(last_request),
            self.operation.eq(last_op),
            self.epoch.eq(last_epoch),
            self.command_valid.eq(command_pulse),
            self.transport_valid.eq(
                ((phase == REPLAY) |
                 ((phase == BEGIN) & decoded_valid & (count >= 22)))),
            self.transport_byte.eq(Mux(
                phase == REPLAY, header[:128].word_select(15 - replay, 8),
                decoded)),
            self.transport_error.eq(failure_pulse),
        ]

        # Single-cycle event outputs; decoder failure is latched until an
        # explicit BREAK-qualified recovery pulse.
        m.d.sync += [failure_pulse.eq(0), command_pulse.eq(0)]
        with m.If(self.recover):
            m.d.sync += [
                phase.eq(WAIT), in_frame.eq(0), escaped.eq(0), count.eq(0),
                expected.eq(0), header.eq(0), replay.eq(0), gap.eq(0),
                failure_pulse.eq(0), command_pulse.eq(0), self.failed.eq(0),
                provisional.eq(0), last_request.eq(0), last_op.eq(0),
                last_epoch.eq(0),
            ]
        with m.Elif(~self.failed):
            with m.If((phase == REPLAY) & self.valid):
                # A conforming 57,600-baud UART leaves far more than 16 system
                # clocks between bytes. Any violated handoff is explicit.
                m.d.sync += [self.failed.eq(1), failure_pulse.eq(1)]
                with m.If(provisional | (phase == BEGIN)):
                    m.d.sync += [phase.eq(WAIT), in_frame.eq(0),
                                 provisional.eq(0)]
            with m.Elif(self.uart_error):
                m.d.sync += [self.failed.eq(1), failure_pulse.eq(1),
                             phase.eq(WAIT), in_frame.eq(0),
                             provisional.eq(0)]
            with m.Elif((phase == FRAME) & in_frame & ~self.valid):
                with m.If(gap == self.clock_hz * 2 - 1):
                    m.d.sync += [self.failed.eq(1), failure_pulse.eq(1),
                                 phase.eq(WAIT), in_frame.eq(0),
                                 provisional.eq(0), gap.eq(0)]
                with m.Else():
                    m.d.sync += gap.eq(gap + 1)
            with m.If(self.valid & ~self.uart_error & (phase != REPLAY)):
                m.d.sync += gap.eq(0)
                with m.If(is_boundary):
                    with m.If(~in_frame):
                        m.d.sync += [
                            in_frame.eq(1), phase.eq(FRAME), escaped.eq(0),
                            count.eq(0), expected.eq(0), header.eq(0),
                            provisional.eq(0),
                        ]
                    with m.Else():
                        with m.If(escaped | (count != expected) |
                                  (count < 22)):
                            m.d.sync += [self.failed.eq(1),
                                         failure_pulse.eq(1), phase.eq(WAIT),
                                         in_frame.eq(0), provisional.eq(0)]
                        with m.Else():
                            m.d.sync += [
                                in_frame.eq(0), escaped.eq(0),
                                command_pulse.eq(1), phase.eq(REPLAY),
                                replay.eq(0),
                            ]
                            with m.If(provisional):
                                # BEGIN was already streamed provisionally.
                                m.d.sync += phase.eq(WAIT)
                            with m.Else():
                                # Short commands are now known to be complete;
                                # replay only their 16-byte legacy CSI3 header.
                                m.d.sync += phase.eq(REPLAY)
                with m.Elif(~in_frame):
                    m.d.sync += [self.failed.eq(1), failure_pulse.eq(1)]
                with m.Elif(escaped):
                    with m.If((self.byte != (BOUNDARY ^ 0x20)) &
                              (self.byte != (ESCAPE ^ 0x20))):
                        m.d.sync += [self.failed.eq(1), failure_pulse.eq(1),
                                     phase.eq(WAIT), in_frame.eq(0),
                                     provisional.eq(0)]
                    with m.Else():
                        m.d.sync += escaped.eq(0)
                        m.d.sync += header.eq(Cat(decoded, header[:168]))
                        with m.If(count < 22):
                            m.d.sync += count.eq(count + 1)
                            with m.If(count == 21):
                                with m.If(~header_ok):
                                    m.d.sync += [self.failed.eq(1),
                                                 failure_pulse.eq(1),
                                                 phase.eq(WAIT), in_frame.eq(0)]
                                with m.Else():
                                    m.d.sync += [
                                        last_request.eq(req), last_op.eq(op),
                                        last_epoch.eq(cmd_epoch),
                                    ]
                                    with m.If(begin_ok):
                                        m.d.sync += [
                                            expected.eq(expected_after_header),
                                            phase.eq(REPLAY), replay.eq(0),
                                            provisional.eq(1),
                                        ]
                                    with m.Else():
                                        m.d.sync += expected.eq(22)
                        with m.Elif(phase == BEGIN):
                            m.d.sync += count.eq(count + 1)
                        with m.Else():
                            m.d.sync += [self.failed.eq(1),
                                         failure_pulse.eq(1),
                                         phase.eq(WAIT), in_frame.eq(0)]
                with m.Elif(is_escape):
                    m.d.sync += escaped.eq(1)
                with m.Else():
                    m.d.sync += header.eq(Cat(self.byte, header[:168]))
                    with m.If(count < 22):
                        m.d.sync += count.eq(count + 1)
                        with m.If(count == 21):
                            with m.If(~header_ok):
                                m.d.sync += [self.failed.eq(1),
                                             failure_pulse.eq(1),
                                             phase.eq(WAIT), in_frame.eq(0)]
                            with m.Else():
                                m.d.sync += [
                                    last_request.eq(req), last_op.eq(op),
                                    last_epoch.eq(cmd_epoch),
                                ]
                                with m.If(begin_ok):
                                    m.d.sync += [
                                        expected.eq(expected_after_header),
                                        phase.eq(REPLAY), replay.eq(0),
                                        provisional.eq(1),
                                    ]
                                with m.Else():
                                    m.d.sync += expected.eq(22)
                    with m.Elif(phase == BEGIN):
                        m.d.sync += count.eq(count + 1)
                    with m.Else():
                        m.d.sync += [self.failed.eq(1),
                                     failure_pulse.eq(1),
                                     phase.eq(WAIT), in_frame.eq(0)]
            with m.If(phase == REPLAY):
                with m.If(replay == 15):
                    m.d.sync += replay.eq(0)
                    with m.If(provisional):
                        m.d.sync += phase.eq(BEGIN)
                    with m.Else():
                        m.d.sync += phase.eq(WAIT)
                with m.Else():
                    m.d.sync += replay.eq(replay + 1)
        return m
