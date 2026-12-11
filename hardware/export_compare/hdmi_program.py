"""Native HDMI diagnostic program shared by the bridge check and netlist comparison.

The program runs as the Genesis entry abstraction in the standard production
test image (hardware.test_genesis_runtime_image.image). It reaches the HDMI
MMIO window only through an Inform GT whose Namespace descriptor covers the
six HDMI registers, so every access passes the real capability checks.

Sequence: color bars -> delay -> clear + 80x30 text console -> cursor and
characters -> delay -> STATUS/CAPABILITIES reads -> sentinel -> deliberate
out-of-bounds DWRITE (offset 6) that must fault with BOUNDS.
"""
import struct

from hardware.boot_rom import encode_church, encode_turing, make_gt
from hardware.genesis_hdmi import HDMI_CTRL
from hardware.hw_types import (
    ChurchOpcode, CondCode, GT_TYPE_INFORM, PERM_MASK_R, PERM_MASK_W, TuringOpcode,
)
from hardware.integrity32 import integrity32

CTRL, STATUS, CURSOR, CHAR, BG, CAPS = range(6)
TEXT = "HDMI OK"
CHAR_COLOR = 0xF        # white on black
ACCENT = ord("*") | 0xA << 8 | 0x1 << 12   # green on blue, exercises bg bits
CURSOR_VALUE = 1 << 8 | 2                  # row 1, column 2
SENTINEL = 77


def _off(index):
    return index << 4


def _delay(outer, inner):
    return [
        encode_turing(TuringOpcode.IADD, dr_dst=3, imm=outer),
        encode_turing(TuringOpcode.IADD, dr_dst=2, imm=inner),
        encode_turing(TuringOpcode.ISUB, dr_dst=2, dr_src=2, imm=1),
        encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-1),
        encode_turing(TuringOpcode.ISUB, dr_dst=3, dr_src=3, imm=1),
        encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-4),
    ]


def _write(value, register):
    return [
        encode_turing(TuringOpcode.IADD, dr_dst=1, imm=value),
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=3, imm=_off(register)),
    ]


def body(frame_delay=(1, 4), clear_delay=(1, 4)):
    words = [2, encode_church(ChurchOpcode.LOAD, cr_dst=3, cr_src=6, imm=1 << 4)]
    words += _write(1, CTRL)                       # enable, mode 0 = color bars
    words += _delay(*frame_delay)
    words += _write(1 | 3 << 1 | 1 << 3, CTRL)     # enable, text mode, clear screen
    words += _delay(*clear_delay)
    words += _write(CURSOR_VALUE, CURSOR)
    for ch in TEXT:
        words += _write(ord(ch) | CHAR_COLOR << 8, CHAR)
    words += _write(ACCENT, CHAR)
    words += _delay(*frame_delay)
    words += [
        encode_turing(TuringOpcode.DREAD, dr_dst=4, dr_src=3, imm=_off(STATUS)),
        encode_turing(TuringOpcode.DREAD, dr_dst=6, dr_src=3, imm=_off(CAPS)),
        encode_turing(TuringOpcode.IADD, dr_dst=5, imm=SENTINEL),
        # Deliberate fault: one word past the six-register descriptor.
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=3, imm=_off(6)),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    return words


def install(raw, **delays):
    """Return image words with the HDMI program and descriptor installed."""
    words = list(struct.unpack("<32768I", raw))
    entry = words[4] // 4
    gt = make_gt(GT_TYPE_INFORM, PERM_MASK_R | PERM_MASK_W, 3, 5)
    authority = 5 << 21 | (CAPS)   # limit = last valid word offset
    at = len(words) - 4 * 4        # V2 slot 3
    words[at:at + 4] = [HDMI_CTRL, authority, integrity32(HDMI_CTRL, authority), 0]
    program = body(**delays)
    assert len(program) < 254
    egt = words[entry + 255]
    words[entry] = 31 << 27 | 2 << 23 | len(program) << 10 | 2
    words[entry + 1:entry + 1 + len(program)] = program
    words[entry + 254:entry + 256] = [egt, gt]
    return words
