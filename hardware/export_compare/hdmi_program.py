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
from hardware.genesis_uart import UART_STATUS, UART_TX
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


def _delay_repeated(repeats, outer, inner):
    if repeats == 1:
        return _delay(outer, inner)
    return [
        encode_turing(TuringOpcode.IADD, dr_dst=7, imm=repeats),
        encode_turing(TuringOpcode.IADD, dr_dst=3, imm=outer),
        encode_turing(TuringOpcode.IADD, dr_dst=2, imm=inner),
        encode_turing(TuringOpcode.ISUB, dr_dst=2, dr_src=2, imm=1),
        encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-1),
        encode_turing(TuringOpcode.ISUB, dr_dst=3, dr_src=3, imm=1),
        encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-4),
        encode_turing(TuringOpcode.ISUB, dr_dst=7, dr_src=7, imm=1),
        encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-7),
    ]


def _write(value, register):
    return [
        encode_turing(TuringOpcode.IADD, dr_dst=1, imm=value),
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=3, imm=_off(register)),
    ]


def _uart_write(value):
    """Write one application byte, waiting until the typed serial path is free."""
    return [
        encode_turing(TuringOpcode.IADD, dr_dst=1, imm=value),
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=4),
        encode_turing(TuringOpcode.DREAD, dr_dst=2, dr_src=4,
                      imm=((UART_STATUS - UART_TX) // 4) << 4),
        encode_turing(TuringOpcode.ISUB, dr_dst=2, dr_src=2, imm=0),
        encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-2),
    ]


def _status_report():
    """Emit the raw HDMI STATUS[15:0] bits over Genesis APP frames."""
    uart_status_off = ((UART_STATUS - UART_TX) // 4) << 4
    words = []
    for value in b"HDMI STATUS=":
        words += _uart_write(value)
    # Shift STATUS[15:0] into the top 16 bits of dr7 (preserving dr4) and emit MSB first.
    words += [
        encode_turing(TuringOpcode.SHL, dr_dst=7, dr_src=4, imm=16),
        encode_turing(TuringOpcode.IADD, dr_dst=3, imm=16),
        encode_turing(TuringOpcode.SHR, dr_dst=1, dr_src=7, imm=31),
        encode_turing(TuringOpcode.IADD, dr_dst=1, dr_src=1, imm=ord("0")),
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=4),
        encode_turing(TuringOpcode.DREAD, dr_dst=2, dr_src=4, imm=uart_status_off),
        encode_turing(TuringOpcode.ISUB, dr_dst=2, dr_src=2, imm=0),
        encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-2),
        encode_turing(TuringOpcode.SHL, dr_dst=7, dr_src=7, imm=1),
        encode_turing(TuringOpcode.ISUB, dr_dst=3, dr_src=3, imm=1),
        encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-8),
    ]
    words += _uart_write(ord("\n"))
    return words


def body(frame_delay=(1, 4), clear_delay=(1, 4), *, pattern_repeats=1,
         report_status=False):
    if type(pattern_repeats) is not int or not 1 <= pattern_repeats <= 16:
        raise ValueError("pattern_repeats must be an integer from 1 through 16")
    words = [2, encode_church(ChurchOpcode.LOAD, cr_dst=3, cr_src=6, imm=1 << 4)]
    if report_status:
        words += [encode_church(ChurchOpcode.LOAD, cr_dst=4, cr_src=6, imm=2 << 4)]
    words += _write(1, CTRL)                       # enable, mode 0 = color bars
    words += _delay_repeated(pattern_repeats, *frame_delay)
    words += _write(1 | 3 << 1 | 1 << 3, CTRL)     # enable, text mode, clear screen
    words += _delay(*clear_delay)
    words += _write(CURSOR_VALUE, CURSOR)
    for ch in TEXT:
        words += _write(ord(ch) | CHAR_COLOR << 8, CHAR)
    words += _write(ACCENT, CHAR)
    words += _delay_repeated(pattern_repeats, *frame_delay)
    words += [
        encode_turing(TuringOpcode.DREAD, dr_dst=4, dr_src=3, imm=_off(STATUS)),
        encode_turing(TuringOpcode.DREAD, dr_dst=6, dr_src=3, imm=_off(CAPS)),
    ]
    if report_status:
        words += _status_report()
    words += [
        encode_turing(TuringOpcode.IADD, dr_dst=5, imm=SENTINEL),
        # Deliberate fault: one word past the six-register descriptor.
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=3, imm=_off(6)),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    return words


def install(raw, *, pattern_repeats=1, report_status=False, **delays):
    """Return image words with HDMI test code and selected capabilities installed."""
    words = list(struct.unpack("<32768I", raw))
    entry = words[4] // 4
    hdmi_gt = make_gt(GT_TYPE_INFORM, PERM_MASK_R | PERM_MASK_W, 3, 5)
    hdmi_authority = 5 << 21 | CAPS   # limit = last valid word offset
    hdmi_at = len(words) - 4 * 4      # V2 slot 3
    words[hdmi_at:hdmi_at + 4] = [
        HDMI_CTRL, hdmi_authority, integrity32(HDMI_CTRL, hdmi_authority), 0]

    if report_status:
        # UART is a separate, narrowly-bounded Inform GT; it does not widen
        # the HDMI authority across unrelated MMIO registers.
        uart_gt = make_gt(GT_TYPE_INFORM, PERM_MASK_R | PERM_MASK_W, 4, 5)
        uart_authority = 5 << 21 | 1  # UART_TX and UART_STATUS only
        uart_at = len(words) - 5 * 4  # V2 slot 4
        words[uart_at:uart_at + 4] = [
            UART_TX, uart_authority, integrity32(UART_TX, uart_authority), 0]
        clist_count = 3
    else:
        uart_gt = None
        clist_count = 2

    program = body(pattern_repeats=pattern_repeats, report_status=report_status,
                   **delays)
    assert len(program) <= 255 - clist_count
    egt = words[entry + 255]
    words[entry] = 31 << 27 | 2 << 23 | len(program) << 10 | clist_count
    words[entry + 1:entry + 1 + len(program)] = program
    if report_status:
        words[entry + 253:entry + 256] = [egt, hdmi_gt, uart_gt]
    else:
        words[entry + 254:entry + 256] = [egt, hdmi_gt]
    return words
