"""Import local relative modules without replacing or importing the live server."""
import importlib
import sys
import types
from pathlib import Path

NAME = "_isolated_candidate_stage"
if NAME not in sys.modules:
    package = types.ModuleType(NAME)
    package.__path__ = [str(Path(__file__).parent)]
    sys.modules[NAME] = package


def module(name):
    return importlib.import_module(f"{NAME}.{name}")


def derive_v2_boot_metadata(image):
    """Derive the root and Boot.Thread GTs from serialized V2 table bytes."""
    import struct

    from shared.namespace_header import NAMESPACE_HEADER_V2_TAG

    if len(image) != 131072 or len(image) % 4:
        raise ValueError("Expected one complete 128 KiB Namespace V2 image")
    words = struct.unpack(f"<{len(image) // 4}I", image)
    slots = (words[0] >> 10) & 0x1FFF
    if words[1] != NAMESPACE_HEADER_V2_TAG or slots < 2:
        raise ValueError("Image does not contain a Namespace V2 Boot pair")
    root_at = len(words) - 4
    thread_at = len(words) - 8
    root_auth = words[root_at + 1]
    thread_auth = words[thread_at + 1]
    root_gt = 0x02000000 | (((root_auth >> 21) & 0x1FF) << 16)
    thread_gt = 0x02000001 | (((thread_auth >> 21) & 0x1FF) << 16)
    root = root_gt | (root_auth << 64)
    thread = thread_gt | ((words[thread_at] * 4) << 32) | (thread_auth << 64)
    return root, thread_gt, thread


def v2_boot_image(*, thread_words=256, root_version=7, thread_version=11):
    """Build a small valid V2 boot image and its image-derived sideband values."""
    import struct

    from hardware.integrity32 import integrity32
    from shared.namespace_header import encode_namespace_header

    total_words = 32768
    slots = 256
    thread_base = 16
    boot_entry = 512
    words = [0] * total_words
    table_offset = total_words - slots * 4

    root_auth = (root_version << 21) | (slots * 4 - 1)
    thread_auth = (thread_version << 21) | (thread_words - 1)

    def write_descriptor(slot, location, authority, cache=0):
        address = total_words - (slot + 1) * 4
        words[address:address + 4] = [
            location, authority, integrity32(location, authority), cache,
        ]
        return address

    root_descriptor = write_descriptor(0, 0, root_auth)
    thread_descriptor = write_descriptor(1, thread_base, thread_auth)
    write_descriptor(6, boot_entry, 31)
    for slot, location in ((7, 640), (9, 768)):
        write_descriptor(slot, location, (slot << 21) | 63)
        words[location] = (31 << 27) | (1 << 23) | (1 << 10)
    words[thread_base] = (
        (31 << 27) | ((thread_words.bit_length() - 7) << 23)
        | (16 << 10) | (2 << 8) | 12
    )
    words[boot_entry] = (31 << 27) | (1 << 23) | (1 << 8)
    words[:16] = encode_namespace_header(
        0, total_words, slots, boot_entry * 4,
    )

    image = struct.pack(f"<{total_words}I", *words)
    root, thread_gt, thread = derive_v2_boot_metadata(image)
    return {
        "words": words,
        "image": image,
        "root": root,
        "thread_gt": thread_gt,
        "thread": thread,
        "thread_base": thread_base * 4,
        "thread_words": thread_words,
        "root_descriptor": root_descriptor * 4,
        "thread_descriptor": thread_descriptor * 4,
        "thread_header": words[thread_base],
        "root_version": root_version,
        "thread_version": thread_version,
        "table_offset": table_offset,
    }
