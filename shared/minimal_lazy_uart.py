"""Bounded observer for replacement compact-image UART milestones.

This is evidence parsing only, not authorization or a board-command client.
Records are checked against an externally selected image/board/session/epoch.
Application text cannot attest that external context by itself.
"""
from dataclasses import dataclass
import re


STAGES = ("ARMED", "RECEIPT", "RELEASED", "DONE")
PAYLOAD_SHA256 = "dd65ee553e2a648a1c09a313f28e7e421827b76d76b67f1e772e6c7d3c3c696b"
MAX_RECORD = 160
MAX_FRAGMENT = 400  # Existing host console event limit.


def _hex(value, length, name):
    if not isinstance(value, str) or not re.fullmatch(
            rf"[0-9a-f]{{{length}}}", value):
        raise ValueError(f"{name} must be {length} lowercase hexadecimal characters")
    return value


def record(run_tag, namespace, stage, *, payload_sha256=PAYLOAD_SHA256):
    """Canonical record bound to the explicitly selected payload digest."""
    _hex(run_tag, 16, "Run tag")
    _hex(namespace, 24, "Namespace identity")
    _hex(payload_sha256, 64, "Payload digest")
    if stage not in STAGES:
        raise ValueError("Unknown milestone")
    text = f"MLU2|{run_tag}|{namespace}|5:9:4:1|{payload_sha256}|{stage}\n"
    if len(text) > MAX_RECORD:
        raise ValueError("Milestone exceeds record bound")
    return text


@dataclass(frozen=True)
class StreamContext:
    device_uid: str
    bridge_session: str
    image_sha256: str
    epoch: int

    def __post_init__(self):
        for name in ("device_uid", "bridge_session"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value or len(value) > 128:
                raise ValueError(f"Invalid {name}")
        _hex(self.image_sha256, 64, "Image digest")
        if type(self.epoch) is not int or not 0 < self.epoch < 2**32:
            raise ValueError("Invalid admitted image epoch")


class MilestoneParser:
    """Incremental exact-record parser; failures latch without resynchronizing.

    A split record grants no milestone until its exact terminating newline.
    Stale, duplicate, reordered, oversized or altered records invalidate the
    observer. A new stream needs a new parser and independently checked context.
    """
    def __init__(self, run_tag, namespace, context, *, payload_sha256=PAYLOAD_SHA256):
        if not isinstance(context, StreamContext):
            raise ValueError("An independently selected stream context is required")
        self.expected = tuple(record(
            run_tag, namespace, stage, payload_sha256=payload_sha256) for stage in STAGES)
        self.context = context
        self.failed = False
        self._buffer = ""
        self._count = 0
        self._last_sequence = -1

    @property
    def stages(self):
        return () if self.failed else STAGES[:self._count]

    @property
    def armed(self):
        return not self.failed and self._count >= 1

    @property
    def done(self):
        return not self.failed and self._count == len(STAGES) and not self._buffer

    def _fail(self, reason):
        self.failed = True
        self._buffer = ""
        raise ValueError(reason)

    def feed(self, text, *, context, sequence):
        if self.failed:
            raise ValueError("Milestone parser already failed")
        if context != self.context:
            self._fail("Selected board/session/image/epoch changed")
        if (type(sequence) is not int or sequence < 0 or
                sequence <= self._last_sequence):
            self._fail("Duplicate or out-of-order console event")
        self._last_sequence = sequence
        if not isinstance(text, str) or len(text) > MAX_FRAGMENT:
            self._fail("Invalid or oversized console fragment")
        completed = []
        for char in text:
            if self._count == len(STAGES):
                self._fail("Unexpected data after DONE")
            self._buffer += char
            # Reject the first impossible byte, not just a completed bad line.
            if (len(self._buffer) > MAX_RECORD or
                    not self.expected[self._count].startswith(self._buffer)):
                self._fail("Stale, malformed or out-of-order milestone")
            if char == "\n":
                if self._buffer != self.expected[self._count]:
                    self._fail("Incomplete milestone")
                completed.append(STAGES[self._count])
                self._count += 1
                self._buffer = ""
        return tuple(completed)

    def finish(self):
        if self.failed:
            raise ValueError("Milestone parser already failed")
        if not self.done:
            self._fail("Stream ended before complete DONE")
