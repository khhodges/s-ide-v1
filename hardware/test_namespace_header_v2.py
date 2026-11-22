"""Hardware-facing Namespace Header V2 binary-contract tests."""
import pytest

from hardware.layouts import (
    NAMESPACE_ENTRY_WORDS,
    NAMESPACE_HEADER_V2_MARKER,
    NAMESPACE_HEADER_V2_SEAL_START_WORD,
    NAMESPACE_HEADER_V2_WORDS,
    decode_namespace_header_v2,
    encode_namespace_header_v2,
)
from shared.namespace_header import encode_namespace_header


@pytest.mark.parametrize("size_field", range(10))
def test_namespace_v2_size_mapping_8k_through_4m(size_field):
    words = encode_namespace_header_v2(0, size_field, 0, NAMESPACE_HEADER_V2_WORDS * 4)
    decoded = decode_namespace_header_v2(words)
    assert decoded["capacity_words"] == 1 << (size_field + 13)
    assert decoded["table_offset_words"] == decoded["capacity_words"]


@pytest.mark.parametrize("slot_count", (0, 1, 8191))
def test_namespace_v2_plain_slot_count_and_four_word_tail(slot_count):
    words = encode_namespace_header_v2(0, 9, slot_count, NAMESPACE_HEADER_V2_WORDS * 4)
    decoded = decode_namespace_header_v2(words)
    assert decoded["slot_count"] == slot_count
    assert decoded["table_offset_words"] == (1 << 22) - slot_count * NAMESPACE_ENTRY_WORDS


def test_namespace_v2_boot_entry_round_trip_and_deferred_seal_boundary():
    words = encode_namespace_header_v2(0, 0, 17, 0x140)
    decoded = decode_namespace_header_v2(words)
    assert decoded["boot_entry_byte"] == 0x140
    assert words[1] == NAMESPACE_HEADER_V2_MARKER
    assert decoded["seal_start_word"] == NAMESPACE_HEADER_V2_SEAL_START_WORD
    assert len(words) == NAMESPACE_HEADER_V2_WORDS
    assert all(word == 0 for word in words[NAMESPACE_HEADER_V2_SEAL_START_WORD:])
    assert words == tuple(encode_namespace_header(0, 8192, 17, 0x140))


@pytest.mark.parametrize("mutate", (
    lambda words: words.__setitem__(0, words[0] | 1),             # cc != 0
    lambda words: words.__setitem__(1, 0),                         # legacy/unknown
    lambda words: words.__setitem__(3, words[3] - 1),              # non-tail table
    lambda words: words.__setitem__(4, 2),                         # unaligned boot entry
    lambda words: words.__setitem__(6, 1),                         # premature seal data
))
def test_namespace_v2_rejects_malformed_header_boundaries(mutate):
    words = list(encode_namespace_header_v2(0, 0, 0, NAMESPACE_HEADER_V2_WORDS * 4))
    mutate(words)
    with pytest.raises(ValueError):
        decode_namespace_header_v2(words)


def test_namespace_v2_rejects_impossible_capacity_and_slot_boundaries():
    with pytest.raises(ValueError):
        encode_namespace_header_v2(0, 10, 0, 64)
    with pytest.raises(ValueError):
        encode_namespace_header_v2(0, 9, 8192, 64)
    # An 8K allocation cannot hold 8,191 four-word entries plus the header.
    with pytest.raises(ValueError):
        encode_namespace_header_v2(0, 0, 8191, 64)


@pytest.mark.parametrize("base", (0, 0x10000, 0x10004, 0xFFFF8000))
@pytest.mark.parametrize("entry_offset", (64, (8192 - 17 * 4) * 4 - 4))
def test_placed_header_keeps_absolute_addresses_and_relative_table(base, entry_offset):
    import struct

    entry = base + entry_offset
    words = encode_namespace_header(base, 8192, 17, entry)
    # Word alignment is sufficient; allocation-size alignment is not required.
    # The last placement ends exactly at the 32-bit address-space boundary.
    expected = [
        (31 << 27) | (17 << 10) | (1 << 8),
        NAMESPACE_HEADER_V2_MARKER, base, 8192 - 17 * 4, entry, 6,
        *([0] * 10),
    ]
    assert words == expected
    assert encode_namespace_header_v2(base, 0, 17, entry) == tuple(expected)
    assert struct.unpack("<16I", struct.pack("<16I", *words)) == tuple(expected)
    assert decode_namespace_header_v2(words) == {
        "version": 2,
        "base_byte": base,
        "size_field": 0,
        "capacity_words": 8192,
        "slot_count": 17,
        "table_offset_words": 8192 - 17 * 4,
        "boot_entry_byte": entry,
        "seal_start_word": 6,
    }


@pytest.mark.parametrize("size_field", range(10))
def test_placed_header_decodes_every_capacity_at_nonzero_base(size_field):
    base = 0xFF000000  # Largest capacity ends exactly at 2**32.
    words = encode_namespace_header_v2(base, size_field, 17, base + 64)
    decoded = decode_namespace_header_v2(words)
    assert decoded["base_byte"] == base
    assert decoded["boot_entry_byte"] == base + 64
    assert decoded["capacity_words"] == 1 << (size_field + 13)
    assert decoded["table_offset_words"] == (1 << (size_field + 13)) - 17 * 4


@pytest.mark.parametrize("index,value,error", (
    (2, 0x10002, "base must be word aligned"),
    (2, 0xFFFF8004, "exceeds the 32-bit byte address space"),
    (4, 64, "boot entry is invalid"),             # Relative, not absolute.
    (4, 0xFFFC, "boot entry is invalid"),         # Before allocation.
    (4, 0x10000, "boot entry is invalid"),        # Header start.
    (4, 0x1003C, "boot entry is invalid"),        # Last header word.
    (4, 0x10042, "boot entry is invalid"),        # Misaligned.
    (4, 0x10000 + (8192 - 17 * 4) * 4, "boot entry is invalid"),
    (4, 0x10000 + 8192 * 4, "boot entry is invalid"),
    (3, 8192 - 17 * 4 - 1, "table geometry is invalid"),
    (5, 5, "seal boundary is invalid"),
    (6, 1, "deferred seal words must be zero"),
))
def test_placed_header_decoder_rejects_invalid_addresses_and_geometry(index, value, error):
    words = encode_namespace_header(0x10000, 8192, 17, 0x10040)
    words[index] = value
    with pytest.raises(ValueError, match=error):
        decode_namespace_header_v2(words)


@pytest.mark.parametrize("base", (0, 0x10000))
def test_header_decoder_rejects_entry_in_tail_table_at_either_base(base):
    words = encode_namespace_header(base, 8192, 17, base + 64)
    words[4] = base + (8192 - 17 * 4) * 4
    with pytest.raises(ValueError, match="boot entry is invalid"):
        decode_namespace_header_v2(words)


@pytest.mark.parametrize("index", (2, 4, 6))
@pytest.mark.parametrize("value", (True, False, -1, 0x100000000, 1.5, "0", None))
def test_header_decoder_requires_unsigned_integer_words(index, value):
    words = encode_namespace_header(0, 8192, 17, 64)
    words[index] = value
    with pytest.raises(ValueError, match="words must be unsigned 32-bit values"):
        decode_namespace_header_v2(words)


@pytest.mark.parametrize("base", (
    True, False, -4, 2, 0x100000000, 0xFFFF8004, 0xFFFFFFFC, "0", None, 0.0,
))
def test_header_encoder_rejects_invalid_base_and_allocation_overflow(base):
    with pytest.raises(ValueError):
        encode_namespace_header(base, 8192, 17, 0x10040)


@pytest.mark.parametrize("entry", (
    True, False, None, "65600", 65600.0, -4, 0x100000000,
    64, 0xFFFC, 0x10000, 0x1003C, 0x10042,
    0x10000 + (8192 - 17 * 4) * 4,
    0x10000 + 8192 * 4 - 4, 0x10000 + 8192 * 4,
))
def test_placed_header_rejects_nonabsolute_or_outside_body_entry(entry):
    with pytest.raises(ValueError):
        encode_namespace_header(0x10000, 8192, 17, entry)


@pytest.mark.parametrize("base", (0, 0x10000))
def test_header_encoder_rejects_entry_in_tail_table_at_either_base(base):
    with pytest.raises(ValueError, match="outside resident body area"):
        encode_namespace_header(base, 8192, 17, base + (8192 - 17 * 4) * 4)


@pytest.mark.parametrize("base", (0x10000, 0x10004))
def test_placed_header_does_not_relax_base_zero_reset_admission(base):
    from amaranth.sim import Simulator
    from hardware.namespace_v2_bootstrap import NamespaceV2Bootstrap

    encode_namespace_header(base, 8192, 17, base + 64)
    dut = NamespaceV2Bootstrap(capacity_words=32768)
    sim = Simulator(dut)
    sim.add_clock(1e-6)

    async def bench(ctx):
        authority = (73 << 21) | (17 * 4 - 1)
        ctx.set(dut.binding_namespace,
                (0x02000000 | (73 << 16)) | (base << 32) | (authority << 64))
        ctx.set(dut.binding_valid, 1)
        ctx.set(dut.binding_epoch, 9)
        ctx.set(dut.image_epoch, 9)
        ctx.set(dut.start, 1)
        await ctx.tick()
        ctx.set(dut.start, 0)
        faulted = False
        for _ in range(6):
            assert not ctx.get(dut.mem_rd_en)
            assert not ctx.get(dut.valid)
            if ctx.get(dut.fault):
                assert ctx.get(dut.error) == 2  # Existing root-binding rejection.
                faulted = True
            await ctx.tick()
        assert faulted

    sim.add_testbench(bench)
    sim.run()