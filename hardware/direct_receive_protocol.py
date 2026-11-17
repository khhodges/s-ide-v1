"""Isolated DRX1 transport candidate; not compatible with staged CLP1/CAR1.

48-byte little-endian header, then exactly payload_words * 4 opaque bytes.
No digest, destination address, grant or publication command comes from wire.
"""
import struct

MAGIC = b"DRX1"
HEADER_BYTES = 48


def frame(*, namespace, slot, session, request, ticket, payload):
    if not 0 < namespace < 2**128 or not 3 <= slot < 2**16:
        raise ValueError("invalid Namespace/slot")
    if not 0 < session < 2**64 or not 0 < request < 2**32 or not 0 < ticket < 2**64:
        raise ValueError("invalid transfer identity")
    words = len(payload) // 4
    if len(payload) % 4 or not 64 <= words <= 32768 or words & (words - 1):
        raise ValueError("payload must be a complete power-of-two LUMP allocation")
    return (MAGIC + namespace.to_bytes(16, "little") +
            struct.pack("<IQIQI", slot, session, request, ticket, words) + payload)
