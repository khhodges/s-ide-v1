"""Persistent framing state; optional bounded startup, never runtime resync."""
from itertools import count
import struct
import time

from shared.genesis_framing import (
    BOUNDARY, CommandRejected, Decoder, Frame, FrameError, Kind, PendingReply,
    decode_inspect_body, iter_encode,
)

_requests = count(1)
# Device-to-host REPLY is the largest legal incoming frame: 13 unescaped
# bytes including version/kind, at most 28 wire bytes including boundaries.
# A partial initial tail can contain at most 27 of those bytes.
STARTUP_PREFIX_LIMIT = 27
STARTUP_FRAME_LIMIT = 28
STARTUP_TIMEOUT = 5.0


class GenesisLink:
    def __init__(self, serial, *, startup_alignment=False, clock=time.monotonic):
        self.serial = serial
        self.decoder = Decoder()
        self.application = bytearray()
        self.latest_event = None
        self.pending = self.reply = None
        self.last_reply_detail = None
        self.startup_alignment = startup_alignment
        self.startup_aligned = not startup_alignment
        self.startup_discarded = 0
        self._startup_clock = clock
        self._startup_deadline = clock() + STARTUP_TIMEOUT if startup_alignment else None
        self._startup_phase = "first"
        self._startup_frame_bytes = 0

    def _startup_fail(self, reason):
        self.decoder.failed = True
        raise FrameError(reason)

    def check_startup(self):
        if self.decoder.failed:
            raise FrameError("Host receive decoder failed; no commands were sent")
        if (not self.startup_aligned and
                self._startup_clock() >= self._startup_deadline):
            self._startup_fail("Startup alignment timed out; no commands were sent")

    def _receive_frames(self, raw):
        if self.decoder.failed:
            return self.decoder.feed(raw)  # Preserve the strict decoder's error.
        self.check_startup()
        if not self.startup_alignment or self.startup_aligned:
            return self.decoder.feed(raw)
        if not isinstance(raw, (bytes, bytearray)):
            self._startup_fail("Serial input must be bytes")
        for offset, byte in enumerate(raw):
            phase = self._startup_phase
            if phase == "first":
                if byte == BOUNDARY:
                    self._startup_phase = "boundary"
                else:
                    self.startup_discarded = 1
                    self._startup_phase = "tail"
                continue
            if phase == "tail":
                self.startup_discarded += 1
                if self.startup_discarded > STARTUP_PREFIX_LIMIT:
                    self._startup_fail("Initial receive tail exceeds startup bound")
                if byte == BOUNDARY:
                    self._startup_phase = "need_open"
                continue
            if phase == "need_open":
                # Wire frames have separate closing and opening delimiters.
                # Do not search past an invalid first candidate or guess a
                # shared-delimiter protocol.
                if byte != BOUNDARY:
                    self._startup_fail("Initial receive tail lacks next opening boundary")
                data = bytes([BOUNDARY])
                self._startup_phase = "frame"
            elif phase == "boundary":
                if byte == BOUNDARY:
                    self.startup_discarded = 1
                    data = bytes([BOUNDARY])
                else:
                    data = bytes([BOUNDARY, byte])
                self._startup_phase = "frame"
            else:
                data = bytes([byte])
            self._startup_frame_bytes += len(data)
            if self._startup_frame_bytes > STARTUP_FRAME_LIMIT:
                self._startup_fail("First receive frame exceeds startup bound")
            frames = self.decoder.feed(data)
            if frames:
                if any(item.kind == Kind.COMMAND for item in frames):
                    self._startup_fail("FPGA sent a host-only COMMAND frame")
                self.startup_aligned = True
                # The existing decoder continues from here. No reset, skip,
                # fallback or second acquisition is possible on this link.
                return frames + self.decoder.feed(raw[offset + 1:])
        return []

    def feed(self, raw):
        rejection = None
        try:
            for item in self._receive_frames(raw):
                if item.kind == Kind.APPLICATION:
                    if len(self.application) >= 1024 * 1024:
                        raise FrameError("Application output buffer full; drain it before continuing")
                    self.application.extend(item.body)
                elif item.kind == Kind.EVENT:
                    self.latest_event = struct.unpack(">BI", item.body)
                elif item.kind == Kind.REPLY:
                    if self.pending is not None:
                        try:
                            if self.pending.accept(item):
                                self.reply = struct.unpack(">IBBBI", item.body)
                                self.last_reply_detail = None
                        except CommandRejected as exc:
                            # Finish consuming other valid records in this
                            # read so APP after a rejection is not discarded.
                            rejection = exc
                elif item.kind == Kind.LAZY_RECEIPT:
                    if self.pending is not None:
                        try:
                            if self.pending.accept(item):
                                unpacked = struct.unpack(">IBBBIII", item.body)
                                self.reply = unpacked[:5]
                                self.last_reply_detail = {
                                    "kind": "lazy_receipt",
                                    "destination_byte": unpacked[5],
                                    "destination_words": unpacked[6],
                                }
                        except CommandRejected as exc:
                            rejection = exc
                elif item.kind == Kind.INSPECT:
                    if self.pending is not None:
                        try:
                            if self.pending.accept(item):
                                detail = decode_inspect_body(item.body)
                                self.reply = (
                                    detail["request"], 6, detail["result"],
                                    detail["state"], detail["epoch"],
                                )
                                self.last_reply_detail = {
                                    "kind": "inspect",
                                    **detail,
                                }
                        except CommandRejected as exc:
                            rejection = exc
                else:
                    raise FrameError("FPGA sent a host-only COMMAND frame")
            if rejection is not None:
                raise rejection
        except CommandRejected:
            # A correctly attributed rejection is not corrupt stream syntax.
            raise
        except FrameError:
            self.decoder.failed = True
            raise

    def drain_application(self):
        raw = bytes(self.application)
        self.application.clear()
        return raw

    def read_available(self):
        if self.serial.in_waiting:
            self.feed(self.serial.read(min(4096, self.serial.in_waiting)))

    def recover_receive(self):
        """Explicit single-writer recovery, never called automatically.

        Drain already-queued TX before BREAK. Keep the host decoder and APP
        bytes intact: this recovers only the FPGA receive direction, not a
        separately corrupted host receive stream. No command is retried.
        Physical adapter BREAK delivery is not proven by this host method.
        """
        if self.pending is not None:
            raise RuntimeError("Cannot recover while a Genesis exchange is active")
        if self.decoder.failed:
            raise FrameError("Host receive decoder failed; receive-only BREAK cannot repair it")
        self.check_startup()
        if not self.startup_aligned:
            raise FrameError("Startup alignment pending; BREAK and QUERY were not sent")
        self.serial.flush()
        self.serial.send_break(duration=0.010)
        time.sleep(0.001)
        # Preserve partial output frames and application data during recovery.
        from shared.genesis_image import frame
        return self.exchange(frame(0, 0), epoch=None, timeout=15.0)

    def exchange(self, command, *, epoch, timeout):
        if self.pending is not None:
            raise RuntimeError("A Genesis exchange is already active")
        if self.decoder.failed:
            raise FrameError("Host receive decoder failed; no commands were sent")
        self.check_startup()
        if not self.startup_aligned:
            raise FrameError("Startup alignment pending; no commands were sent")
        request_id = next(_requests)
        if request_id > 0xffffffff:
            raise FrameError("Genesis request ID space exhausted; restart the bridge")
        self.pending = PendingReply(request_id, command[4], epoch)
        self.reply = None
        self.last_reply_detail = None
        try:
            for chunk in iter_encode(Frame.command(request_id, command)):
                if self.serial.write(chunk) != len(chunk):
                    raise OSError("Short Genesis UART write; image may be partially replaced; no retry")
                self.serial.flush()
                # Preserve full-duplex application output during large writes.
                self.read_available()
            deadline = time.monotonic() + timeout
            while self.reply is None and time.monotonic() < deadline:
                self.feed(self.serial.read(max(1, min(4096, self.serial.in_waiting))))
            if self.reply is None:
                raise TimeoutError("No matching FPGA command reply; board state is unconfirmed; no retry")
            return self.reply[3], self.reply[4]
        finally:
            self.pending = None

    def inspect(self, *, timeout=15.0):
        """Send read-only INSPECT (op=6) and return decoded live FPGA RAM header."""
        command = Frame.inspect(1).body[4:]
        self.exchange(command, epoch=None, timeout=timeout)
        detail = self.last_reply_detail
        if not isinstance(detail, dict) or detail.get("kind") != "inspect":
            raise FrameError("FPGA did not return a structured INSPECT reply")
        return detail


def get_link(serial, *, startup_alignment=False):
    link = getattr(serial, "_genesis_link", None)
    if link is None:
        link = GenesisLink(serial, startup_alignment=startup_alignment)
        serial._genesis_link = link
    elif startup_alignment:
        raise FrameError("Startup alignment requires a new link; existing state is retained")
    return link


def preserve_link_on_reopen(previous, replacement):
    """Keep Genesis mode and decoder custody across a serial handle change.

    Reopening a handle proves neither a fresh receive boundary nor a board
    reset. In particular, it must not silently restore the legacy scanner or
    clear a latched decoder error.
    """
    link = getattr(previous, "_genesis_link", None)
    if link is not None:
        if link.pending is not None:
            raise RuntimeError("Cannot rebind an active Genesis exchange")
        replacement._genesis_link = link
        link.serial = replacement
    return link
