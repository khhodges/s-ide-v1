"""Persistent host framing state. Never scan raw bytes or auto-retry commands."""
from itertools import count
import struct
import time

from shared.genesis_framing import (
    CommandRejected, Decoder, Frame, FrameError, Kind, PendingReply, iter_encode,
)

_requests = count(1)


class GenesisLink:
    def __init__(self, serial):
        self.serial = serial
        self.decoder = Decoder()
        self.application = bytearray()
        self.latest_event = None
        self.pending = self.reply = None

    def feed(self, raw):
        rejection = None
        try:
            for item in self.decoder.feed(raw):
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
                        except CommandRejected as exc:
                            # Finish consuming other valid records in this
                            # read so APP after a rejection is not discarded.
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
        request_id = next(_requests)
        if request_id > 0xffffffff:
            raise FrameError("Genesis request ID space exhausted; restart the bridge")
        self.pending = PendingReply(request_id, command[4], epoch)
        self.reply = None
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


def get_link(serial):
    link = getattr(serial, "_genesis_link", None)
    if link is None:
        link = GenesisLink(serial)
        serial._genesis_link = link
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
