"""Pure whole-image command codec; no catalog, server, or hardware operations."""
import hashlib
import struct

from shared.namespace_header import (
    NAMESPACE_HEADER_V2_TAG, unpack_namespace_word0,
)

IMAGE_BYTES = 131072
METADATA_BYTES = 24
PROTOCOL = "genesis-framed-v1"


def frame(operation, epoch, length=0):
    if (type(operation) is not int or operation not in range(5) or
            type(epoch) is not int or not 0 <= epoch <= 0xffffffff or
            type(length) is not int or not 0 <= length <= 0xffffffff):
        raise ValueError("Invalid CSI3 command")
    return b"CSI3" + struct.pack(">BBHII", operation, 0, 0, epoch, length)


def image_metadata(raw, *, namespace_base=0, system_slot=None, sr_slot=None):
    """Derive metadata from the exact V2 bytes selected by Genesis.

    These are explicit correctness checks, not another authorization gate.
    The FPGA independently measures RAM and validates its Boot structures.
    """
    if not isinstance(raw, bytes) or len(raw) != IMAGE_BYTES:
        raise ValueError("Genesis requires exactly one 128 KiB V2 image")
    if (type(namespace_base) is not int or namespace_base % 4 or
            not 0 <= namespace_base <= IMAGE_BYTES - 64):
        raise ValueError("Genesis Namespace base must identify an aligned header in RAM")
    words = struct.unpack("<32768I", raw)
    base = namespace_base // 4
    physical_header = words[base:base + 16]
    header = unpack_namespace_word0(physical_header[0])
    slots = header["slots"]
    extent = header["total_words"]
    table = extent - slots * 4
    if (physical_header[1] != NAMESPACE_HEADER_V2_TAG or
            base + extent > len(words) or slots < 2 or
            table < 16 or physical_header[2] != namespace_base or
            physical_header[3] != table or
            physical_header[4] % 4 or not namespace_base + 64 <=
            physical_header[4] < (base + table) * 4 or
            physical_header[5] != 6 or any(physical_header[6:])):
        raise ValueError("Invalid Genesis Namespace V2 header")
    root_at, thread_at = base + extent - 4, base + extent - 8
    root_auth, thread_auth = words[root_at + 1], words[thread_at + 1]
    root_version, thread_version = (root_auth >> 21) & 511, (thread_auth >> 21) & 511
    if (words[root_at] != base or root_auth & 0x80000000 or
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
    if not base + 16 <= start < base + table or start + count > base + table:
        raise ValueError("Genesis Boot.Thread is outside resident memory")

    def role(slot, label):
        if type(slot) is not int or not 3 <= slot < slots:
            raise ValueError(f"Genesis {label} slot must name a non-root Namespace entry")
        at = base + extent - (slot + 1) * 4
        location, authority, seal, _cache_token = words[at:at + 4]
        if (authority & 0xc0000000 or
                seal != (rol(location, 7) ^
                         rol(authority & 0x3fffffff, 13) ^ 0xdeadbeef)):
            raise ValueError(f"Genesis {label} entry has an invalid V2 seal")
        sequence, limit = (authority >> 21) & 511, authority & 0x1fffff
        code_at = location
        end = code_at + limit + 1
        if (sequence == 511 or code_at < base + 16 or
                end > base + table or code_at >= len(words)):
            raise ValueError(f"Genesis {label} executable is outside resident memory")
        code_header = words[code_at]
        code_words = (code_header >> 10) & 8191
        if ((code_header >> 27) != 31 or ((code_header >> 8) & 3) != 0 or
                not 0 < code_words <= limit):
            raise ValueError(f"Genesis {label} entry is not a resident executable")
        gt = 0x42000000 | sequence << 16 | slot
        view = gt | ((code_at + 1) * 4) << 32 | (
            (code_words - 1) | sequence << 21) << 64
        return view

    system_view = sr_view = None
    # V2 Genesis commands carry role slot selectors from the IDE's selected
    # Namespace configuration. Validate them against these exact image bytes.
    # Legacy metadata-only callers may omit both while they prepare non-runtime
    # fixtures; production upload requires them in genesis_upload.execute.
    if (system_slot is None) != (sr_slot is None):
        raise ValueError("Genesis SYSTEM and SR role slots must be supplied together")
    if system_slot is not None:
        if system_slot == sr_slot:
            raise ValueError("Genesis SYSTEM and SR roles must use distinct entries")
        system_view = role(system_slot, "SYSTEM")
        sr_view = role(sr_slot, "SR")
    root = (0x02000000 | root_version << 16 |
            namespace_base << 32 | root_auth << 64)
    thread_gt = 0x02000001 | thread_version << 16
    digest = hashlib.sha256(raw).hexdigest()
    return dict(
        artifact_sha256=digest, artifact_size=len(raw),
        artifact_identity=(PROTOCOL + ":" + digest +
                           (f":root={namespace_base:08x}" if namespace_base else "") +
                           (f":system={system_slot}:sr={sr_slot}"
                            if system_slot is not None else "")),
        namespace_base=namespace_base,
        system_slot=system_slot, sr_slot=sr_slot,
        boot_namespace=f"{root:024x}", boot_thread_gt=thread_gt,
        metadata_bytes=struct.pack("<6I", root & 0xffffffff, namespace_base,
                                   root_auth, thread_gt,
                                   system_slot or 0, sr_slot or 0),
        runtime_system_view=system_view,
        runtime_sr_view=sr_view,
    )
