"""Pure whole-image command codec; no catalog, server, or hardware operations."""
import hashlib
import struct

from shared.namespace_header import (
    NAMESPACE_HEADER_V2_TAG, unpack_namespace_word0,
)

IMAGE_BYTES = 131072
PROTOCOL = "genesis-framed-v1"


def frame(operation, epoch, length=0):
    if (type(operation) is not int or operation not in range(5) or
            type(epoch) is not int or not 0 <= epoch <= 0xffffffff or
            type(length) is not int or not 0 <= length <= 0xffffffff):
        raise ValueError("Invalid CSI3 command")
    return b"CSI3" + struct.pack(">BBHII", operation, 0, 0, epoch, length)


def image_metadata(raw):
    """Derive metadata from the exact V2 bytes selected by Genesis.

    These are explicit correctness checks, not another authorization gate.
    The FPGA independently measures RAM and validates its Boot structures.
    """
    if not isinstance(raw, bytes) or len(raw) != IMAGE_BYTES:
        raise ValueError("Genesis requires exactly one 128 KiB V2 image")
    words = struct.unpack("<32768I", raw)
    header = unpack_namespace_word0(words[0])
    slots = header["slots"]
    table = len(words) - slots * 4
    if (words[1] != NAMESPACE_HEADER_V2_TAG or
            header["total_words"] != len(words) or slots < 2 or
            table < 16 or words[2] != 0 or words[3] != table or
            words[4] % 4 or not 64 <= words[4] < table * 4 or
            words[5] != 6 or any(words[6:16])):
        raise ValueError("Invalid Genesis Namespace V2 header")
    root_at, thread_at = len(words) - 4, len(words) - 8
    root_auth, thread_auth = words[root_at + 1], words[thread_at + 1]
    root_version, thread_version = (root_auth >> 21) & 511, (thread_auth >> 21) & 511
    if (words[root_at] != 0 or root_auth & 0x80000000 or
            root_auth & 0x1fffff != slots * 4 - 1 or
            thread_auth & 0x80000000 or 511 in (root_version, thread_version)):
        raise ValueError("Invalid Genesis Boot descriptor identity")
    for at in (root_at, thread_at):
        location, authority, seal, _ = words[at:at + 4]
        def rol(value, amount):
            return ((value << amount) | (value >> (32 - amount))) & 0xffffffff
        if seal != rol(location, 7) ^ rol(authority & 0x3fffffff, 13) ^ 0xdeadbeef:
            raise ValueError("Invalid Genesis Boot descriptor seal")
    start = words[thread_at]
    count = (thread_auth & 0x1fffff) + 1
    if not 16 <= start < table or start + count > table:
        raise ValueError("Genesis Boot.Thread is outside resident memory")
    root = 0x02000000 | root_version << 16 | root_auth << 64
    thread_gt = 0x02000001 | thread_version << 16
    digest = hashlib.sha256(raw).hexdigest()
    return dict(
        artifact_sha256=digest, artifact_size=len(raw),
        artifact_identity=PROTOCOL + ":" + digest,
        boot_namespace=f"{root:024x}", boot_thread_gt=thread_gt,
        metadata_bytes=struct.pack("<4I", root & 0xffffffff, 0, root_auth, thread_gt),
    )
