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
_LAZY_RECEIPT = struct.Struct(">IBBBIII")
_INSPECT = struct.Struct(">IBBIIIIIIIIHH")
_SUCCESS_STATES = {0: range(6), 1: (1,), 2: (3,), 3: (4,), 4: (5,), 5: (4,), 6: range(6)}


class Kind(IntEnum):
    APPLICATION = 1
    COMMAND = 2
    REPLY = 3
    EVENT = 4
    LAZY_RECEIPT = 5
    INSPECT = 6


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
                    Kind.EVENT: _EVENT.size, Kind.LAZY_RECEIPT: _LAZY_RECEIPT.size,
                    Kind.INSPECT: _INSPECT.size}[kind]
    if len(body) != expected:
        raise FrameError(f"Invalid {kind.name} body length")
    if kind == Kind.REPLY:
        request, op, result, state, _ = _REPLY.unpack(body)
        lifecycle = state & REPLY_STATE_MASK
        hard_fault = bool(state & REPLY_HARD_FAULT_BIT)
        if (request == 0 or op not in _SUCCESS_STATES or result not in (0, 1) or
                lifecycle > 5 or (hard_fault and lifecycle != 4)):
            raise FrameError("Invalid reply fields")
    elif kind == Kind.LAZY_RECEIPT:
        request, op, result, state, _, _, _ = _LAZY_RECEIPT.unpack(body)
        lifecycle = state & REPLY_STATE_MASK
        hard_fault = bool(state & REPLY_HARD_FAULT_BIT)
        if (request == 0 or op != 5 or result not in (0, 1) or
                lifecycle > 5 or (hard_fault and lifecycle != 4)):
            raise FrameError("Invalid lazy receipt fields")
    elif kind == Kind.INSPECT:
        request, result, state = _INSPECT.unpack(body)[:3]
        lifecycle = state & REPLY_STATE_MASK
        hard_fault = bool(state & REPLY_HARD_FAULT_BIT)
        if (request == 0 or result not in (0, 1) or
                lifecycle > 5 or (hard_fault and lifecycle != 4)):
            raise FrameError("Invalid inspect reply fields")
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
    def inspect(cls, request):
        """Read-only live FPGA status, admitted NSH2 header, and last DRX1 receipt."""
        return cls.command(request, _COMMAND.pack(b"CSI3", 6, 0, 0, 0, 0))

    @classmethod
    def reply(cls, request, command, result, state, epoch):
        values = [
            _uint(request, 32, "request ID", nonzero=True),
            _uint(command, 8, "command"), _uint(result, 8, "result"),
            _uint(state, 8, "state"), _uint(epoch, 32, "epoch")]
        return cls(Kind.REPLY, _REPLY.pack(*values))

    @classmethod
    def lazy_receipt(cls, request, result, state, epoch,
                     destination_byte, destination_words):
        """Correlated LAZY completion with exact RAM-verified destination."""
        values = [
            _uint(request, 32, "request ID", nonzero=True),
            5,
            _uint(result, 8, "result"),
            _uint(state, 8, "state"),
            _uint(epoch, 32, "epoch"),
            _uint(destination_byte, 32, "destination_byte"),
            _uint(destination_words, 32, "destination_words"),
        ]
        return cls(Kind.LAZY_RECEIPT, _LAZY_RECEIPT.pack(*values))

    @classmethod
    def inspect_reply(cls, request, result, state, epoch,
                      root_base, header_word0, header_word1,
                      header_word3, header_word4,
                      last_lazy_base, last_lazy_words,
                      last_lazy_slot, flags):
        """Correlated read-only INSPECT reply carrying live FPGA RAM header words."""
        values = [
            _uint(request, 32, "request ID", nonzero=True),
            _uint(result, 8, "result"),
            _uint(state, 8, "state"),
            _uint(epoch, 32, "epoch"),
            _uint(root_base, 32, "root_base"),
            _uint(header_word0, 32, "header_word0"),
            _uint(header_word1, 32, "header_word1"),
            _uint(header_word3, 32, "header_word3"),
            _uint(header_word4, 32, "header_word4"),
            _uint(last_lazy_base, 32, "last_lazy_base"),
            _uint(last_lazy_words, 32, "last_lazy_words"),
            _uint(last_lazy_slot, 16, "last_lazy_slot"),
            _uint(flags, 16, "flags"),
        ]
        return cls(Kind.INSPECT, _INSPECT.pack(*values))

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
                    Kind.EVENT: 2 + _EVENT.size,
                    Kind.LAZY_RECEIPT: 2 + _LAZY_RECEIPT.size,
                    Kind.INSPECT: 2 + _INSPECT.size,
                    Kind.COMMAND: None}[kind]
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


def decode_inspect_body(body):
    """Unpack a validated Kind.INSPECT body into structured live FPGA header fields."""
    if not isinstance(body, bytes) or len(body) != _INSPECT.size:
        raise FrameError("Invalid INSPECT body")
    (request, result, state, epoch, root_base, w0, w1, w3, w4,
     last_lazy_base, last_lazy_words, last_lazy_slot, flags) = _INSPECT.unpack(body)
    lifecycle, hard_fault = decode_reply_state(state)
    binding_valid = bool(flags & 1)
    lazy_verified = bool(flags & 2)
    receiver_owned = bool(flags & 4)
    header_tag_valid = w1 == 0x4E534832
    total_words = (1 << (((w0 >> 23) & 0xF) + 13)) if (binding_valid and header_tag_valid and ((w0 >> 27) & 0x1F) == 0x1F) else None
    slots = ((w0 >> 10) & 0x1FFF) if (binding_valid and header_tag_valid and ((w0 >> 27) & 0x1F) == 0x1F) else None
    return {
        "request": request,
        "result": result,
        "state": state,
        "lifecycle": lifecycle,
        "hard_fault": hard_fault,
        "epoch": epoch,
        "live_header": {
            "binding_valid": binding_valid,
            "header_tag_valid": header_tag_valid,
            "root_base": root_base,
            "header_word0": w0,
            "header_word1": w1,
            "header_word3": w3,
            "header_word4": w4,
            "total_words": total_words,
            "total_bytes": (total_words * 4) if total_words is not None else None,
            "slots": slots,
            "table_offset_words": w3 if binding_valid else None,
            "boot_entry_byte": w4 if binding_valid else None,
            "lazy_verified": lazy_verified,
            "receiver_owned": receiver_owned,
            "last_lazy_base": last_lazy_base if lazy_verified else None,
            "last_lazy_words": last_lazy_words if lazy_verified else None,
            "last_lazy_bytes": (last_lazy_words * 4) if lazy_verified else None,
            "last_lazy_slot": last_lazy_slot if lazy_verified else None,
        },
    }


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
        elif self.command not in (0, 6):
            raise FrameError("Only QUERY or INSPECT may discover an unspecified epoch")

    def accept(self, frame):
        """Pure filter, not a stream consumer: APP/EVENT/unrelated replies remain
        available to the caller. Rejection of this request raises explicitly.
        This checks attribution, not whether hardware truly accepted a command.
        """
        if frame.kind == Kind.REPLY:
            request, op, result, state, epoch = _REPLY.unpack(frame.body)
        elif frame.kind == Kind.LAZY_RECEIPT and self.command == 5:
            request, op, result, state, epoch, _, _ = _LAZY_RECEIPT.unpack(frame.body)
        elif frame.kind == Kind.INSPECT and self.command == 6:
            request, result, state, epoch = _INSPECT.unpack(frame.body)[:4]
            op = 6
        else:
            return False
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
