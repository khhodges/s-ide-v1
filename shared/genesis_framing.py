"""Genesis framing reference shared by the matching bridge and FPGA protocol.

Wire: 7E, escaped(version:u8, kind:u8, body), 7E. Reserved bytes 7E/7D
become 7D followed by byte XOR 20. Integers are big-endian.

Bodies:
 APP: one byte.
 COMMAND: request:u32 + existing CSI3 header; BEGIN includes its existing
          24-byte metadata, 32-byte digest and exact image bytes.
 REPLY: request:u32, command:u8, result:u8, state:u8, epoch:u32.
 EVENT: state:u8, epoch:u32.

IDs correlate requests, not authorization or cross-reset freshness. This
host/reference decoder buffers one bounded frame; it is not an FPGA storage
design. iter_encode streams bounded chunks without an escaped-image copy.
No image checks, new cryptography, active wire negotiation or retry is added.
"""
from dataclasses import dataclass
from enum import IntEnum
from itertools import chain
import struct

from shared.genesis_image import IMAGE_BYTES, METADATA_BYTES

VERSION = 1
PROTOCOL = "genesis-framed-v1"
BOUNDARY, ESCAPE = 0x7e, 0x7d
REPLY_STATE_MASK = 0x7f
REPLY_HARD_FAULT_BIT = 0x80
MAX_COMMAND_BODY = 4 + 16 + METADATA_BYTES + 32 + IMAGE_BYTES
_COMMAND = struct.Struct(">4sBBHII")
_REPLY = struct.Struct(">IBBBI")
_EVENT = struct.Struct(">BI")
_SUCCESS_STATES = {0: range(6), 1: (1,), 2: (3,), 3: (4,), 4: (5,), 5: (4,)}


class Kind(IntEnum):
    APPLICATION = 1
    COMMAND = 2
    REPLY = 3
    EVENT = 4


class Result(IntEnum):
    OK = 0
    REJECTED = 1


class FrameError(ValueError):
    pass


class CommandRejected(FrameError):
    pass


def _uint(value, bits, name, *, nonzero=False):
    if (isinstance(value, bool) or not isinstance(value, int) or
            not int(nonzero) <= value < (1 << bits)):
        raise FrameError(f"Invalid {name}")
    return value


def _command_size(body):
    if len(body) < 20:
        raise FrameError("Truncated command header")
    request = struct.unpack_from(">I", body)[0]
    magic, op, image, reserved, _, length = _COMMAND.unpack_from(body, 4)
    if (request == 0 or magic != b"CSI3" or op not in _SUCCESS_STATES or
            image != 0 or reserved != 0 or
            (op != 5 and length != (IMAGE_BYTES if op == 1 else 0))):
        raise FrameError("Invalid command header")
    if op == 5:
        count = length - 48
        if count < 256 or count > IMAGE_BYTES or count & (count - 1):
            raise FrameError("Invalid direct LUMP length")
        return 20 + length
    return 20 + (METADATA_BYTES + 32 + length if op == 1 else 0)


def decode_reply_state(state):
    """Split a validated REPLY state byte into (lifecycle_state, hard_fault)."""
    _uint(state, 8, "state")
    hard_fault = bool(state & REPLY_HARD_FAULT_BIT)
    lifecycle = state & REPLY_STATE_MASK
    if lifecycle > 5 or (hard_fault and lifecycle != 4):
        raise FrameError("Invalid reply state")
    return lifecycle, hard_fault


def _validate(kind, body):
    if not isinstance(kind, Kind) or not isinstance(body, bytes):
        raise FrameError("Frames require an explicit kind and immutable bytes")
    if kind == Kind.COMMAND:
        expected = _command_size(body)
    else:
        expected = {Kind.APPLICATION: 1, Kind.REPLY: _REPLY.size,
                    Kind.EVENT: _EVENT.size}[kind]
    if len(body) != expected:
        raise FrameError(f"Invalid {kind.name} body length")
    if kind == Kind.REPLY:
        request, op, result, state, _ = _REPLY.unpack(body)
        lifecycle = state & REPLY_STATE_MASK
        hard_fault = bool(state & REPLY_HARD_FAULT_BIT)
        if (request == 0 or op not in _SUCCESS_STATES or result not in (0, 1) or
                lifecycle > 5 or (hard_fault and lifecycle != 4)):
            raise FrameError("Invalid reply fields")
    elif kind == Kind.EVENT and body[0] > 5:
        raise FrameError("Invalid event state")


@dataclass(frozen=True)
class Frame:
    kind: Kind
    body: bytes

    def __post_init__(self):
        _validate(self.kind, self.body)

    @classmethod
    def application(cls, value):
        return cls(Kind.APPLICATION, bytes([_uint(value, 8, "application byte")]))

    @classmethod
    def command(cls, request, legacy_bytes):
        _uint(request, 32, "request ID", nonzero=True)
        if not isinstance(legacy_bytes, bytes):
            raise FrameError("Command bytes must be immutable")
        return cls(Kind.COMMAND, struct.pack(">I", request) + legacy_bytes)

    @classmethod
    def lazy(cls, request, epoch, drx_packet):
        """Deliver bytes only; the native SYSTEM assignment supplies authority.

        An OK reply means actual-RAM hashing succeeded, not SR publication or
        execution. Never manufacture an assignment or destination from packets.
        """
        _uint(epoch, 32, "image epoch")
        if not isinstance(drx_packet, bytes) or len(drx_packet) < 48:
            raise FrameError("An immutable DRX1 packet is required")
        if (drx_packet[:4] != b"DRX1" or
                int.from_bytes(drx_packet[44:48], "little") * 4 != len(drx_packet) - 48):
            raise FrameError("DRX1 header does not match its payload")
        return cls.command(request, _COMMAND.pack(
            b"CSI3", 5, 0, 0, epoch, len(drx_packet)) + drx_packet)

    @classmethod
    def reply(cls, request, command, result, state, epoch):
        values = [
            _uint(request, 32, "request ID", nonzero=True),
            _uint(command, 8, "command"), _uint(result, 8, "result"),
            _uint(state, 8, "state"), _uint(epoch, 32, "epoch")]
        return cls(Kind.REPLY, _REPLY.pack(*values))

    @classmethod
    def event(cls, state, epoch):
        return cls(Kind.EVENT, _EVENT.pack(
            _uint(state, 8, "state"), _uint(epoch, 32, "epoch")))


def iter_encode(frame):
    """Yield chunks of at most 4097 bytes; large image payloads stay opaque."""
    if not isinstance(frame, Frame):
        raise FrameError("Expected a validated frame")
    out = bytearray([BOUNDARY])
    for byte in chain((VERSION, frame.kind), frame.body):
        if byte in (BOUNDARY, ESCAPE):
            out.extend((ESCAPE, byte ^ 0x20))
        else:
            out.append(byte)
        if len(out) >= 4096:
            yield bytes(out)
            out.clear()
    out.append(BOUNDARY)
    yield bytes(out)


def encode(frame):
    return b"".join(iter_encode(frame))


class Decoder:
    """Incremental, strict decoder. Errors latch; explicitly create a new
    decoder for a new stream. Never scan garbage for CS or silently resync.
    finish() must be called on end-of-stream to detect a truncated frame.
    """
    def __init__(self):
        self.failed = False
        self._active = self._escaped = False
        self._body = bytearray()
        self._expected = None

    def _fail(self, message):
        self.failed = True
        raise FrameError(message)

    def feed(self, chunk):
        if self.failed:
            raise FrameError("Decoder failed; a new stream decoder is required")
        if not isinstance(chunk, (bytes, bytearray)):
            self._fail("Serial input must be bytes")
        frames = []
        for byte in chunk:
            if byte == BOUNDARY:
                if not self._active:
                    self._active = True
                    self._body.clear()
                    self._expected = None
                else:
                    if self._escaped:
                        self._fail("Dangling escape at frame boundary")
                    if len(self._body) < 2:
                        self._fail("Empty or truncated frame")
                    try:
                        frames.append(Frame(Kind(self._body[1]), bytes(self._body[2:])))
                    except (ValueError, KeyError) as exc:
                        self._fail(str(exc))
                    self._active = False
                continue
            if not self._active:
                self._fail("Unframed input; legacy fallback is disabled")
            if self._escaped:
                if byte not in (BOUNDARY ^ 0x20, ESCAPE ^ 0x20):
                    self._fail("Invalid escape sequence")
                byte ^= 0x20
                self._escaped = False
            elif byte == ESCAPE:
                self._escaped = True
                continue
            self._body.append(byte)
            size = len(self._body)
            if size == 1 and byte != VERSION:
                self._fail("Unsupported framing version")
            if size == 2:
                try:
                    kind = Kind(byte)
                except ValueError:
                    self._fail("Unknown frame kind")
                self._expected = {
                    Kind.APPLICATION: 3, Kind.REPLY: 2 + _REPLY.size,
                    Kind.EVENT: 2 + _EVENT.size, Kind.COMMAND: None}[kind]
            if size == 22 and self._body[1] == Kind.COMMAND:
                try:
                    self._expected = 2 + _command_size(self._body[2:22])
                except FrameError as exc:
                    self._fail(str(exc))
            if size > (self._expected if self._expected is not None
                       else 2 + MAX_COMMAND_BODY):
                self._fail("Frame exceeds its permitted length")
        return frames

    def finish(self):
        if self.failed:
            raise FrameError("Decoder already failed")
        if self._active:
            self._fail("Truncated frame at end of stream")


@dataclass(frozen=True)
class PendingReply:
    request: int
    command: int
    epoch: int | None

    def __post_init__(self):
        _uint(self.request, 32, "request ID", nonzero=True)
        _uint(self.command, 8, "command")
        if self.command not in _SUCCESS_STATES:
            raise FrameError("Unknown pending command")
        if self.epoch is not None:
            _uint(self.epoch, 32, "expected reply epoch")
        elif self.command != 0:
            raise FrameError("Only QUERY may discover an unspecified epoch")

    def accept(self, frame):
        """Pure filter, not a stream consumer: APP/EVENT/unrelated replies remain
        available to the caller. Rejection of this request raises explicitly.
        This checks attribution, not whether hardware truly accepted a command.
        """
        if frame.kind != Kind.REPLY:
            return False
        request, op, result, state, epoch = _REPLY.unpack(frame.body)
        if request != self.request or op != self.command:
            return False
        if result == Result.REJECTED:
            raise CommandRejected(
                f"Command {op} request {request} rejected; state={state}, epoch={epoch}")
        if self.epoch is not None and epoch != self.epoch:
            return False
        lifecycle, _ = decode_reply_state(state)
        if lifecycle not in _SUCCESS_STATES[op]:
            raise FrameError("Success reply has the wrong lifecycle state")
        return True
