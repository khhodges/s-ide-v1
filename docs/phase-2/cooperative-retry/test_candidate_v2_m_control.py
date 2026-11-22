"""V2 exact-image recipient derivation, not core grant integration."""
from dataclasses import replace
import hashlib
import struct

import pytest
from amaranth import Module, Signal
from amaranth.sim import Simulator

from hardware.configured_m_control import MControlRecipient, recipient_matches
from hardware.integrity32 import integrity32
from hardware.layouts import CAP_REG_LAYOUT
from shared.namespace_header import encode_namespace_header


def image(extent=16384):
    words = [0] * 32768
    for base, ns_sequence, code_sequence in ((0, 301, 73), (0x10000, 419, 91)):
        code, slots = base + 0x4000, 256
        words[base // 4:base // 4 + 16] = encode_namespace_header(
            base, extent, slots, code + 4)
        for slot, location, limit, sequence in (
            (0, base, slots * 4 - 1, ns_sequence),
            (201, code, 61, code_sequence),
        ):
            at = base // 4 + extent - (slot + 1) * 4
            authority = (sequence << 21) | limit
            words[at:at + 4] = [
                location // 4, authority, integrity32(location // 4, authority), 0,
            ]
        words[code // 4] = (31 << 27) | (5 << 10) | 2
    return words


@pytest.mark.parametrize("extent", (8192, 16384))
def test_two_v2_namespaces_derive_only_exact_selected_views(extent):
    words = image(extent)
    original = tuple(words)
    digest = hashlib.sha256(struct.pack("<32768I", *words)).hexdigest()
    for base, ns_sequence, code_sequence in ((0, 301, 73), (0x10000, 419, 91)):
        recipient = MControlRecipient.from_image(
            words, namespace_base=base, slot=201, namespace_v2=True)
        assert recipient == MControlRecipient(
            digest, base, 1023, ns_sequence,
            0x42000000 | (code_sequence << 16) | 201, base + 0x4004, 4)
    assert tuple(words) == original


def test_v2_recipients_match_only_their_namespace_and_executable():
    words = image()
    recipients = tuple(MControlRecipient.from_image(
        words, namespace_base=base, slot=201, namespace_v2=True)
        for base in (0, 0x10000))
    m = Module()
    namespace, execution = Signal(CAP_REG_LAYOUT), Signal(CAP_REG_LAYOUT)
    allowed, empty = Signal(), Signal()
    m.d.comb += [
        allowed.eq(recipient_matches(namespace, execution, recipients)),
        empty.eq(recipient_matches(namespace, execution, ())),
    ]
    sim = Simulator(m)

    async def bench(ctx):
        for recipient in recipients:
            ns = (0x02000000 | (recipient.namespace_sequence << 16) |
                  (recipient.namespace_base << 32) |
                  ((recipient.namespace_limit | recipient.namespace_sequence << 21) << 64))
            sequence = (recipient.execution_gt >> 16) & 511
            code = (recipient.execution_gt | recipient.execution_base << 32 |
                    (recipient.execution_limit | sequence << 21) << 64)
            other = recipients[1] if recipient == recipients[0] else recipients[0]
            other_ns = (0x02000000 | other.namespace_sequence << 16 |
                        other.namespace_base << 32 |
                        (other.namespace_limit | other.namespace_sequence << 21) << 64)
            cases = [
                (ns, code, True), (ns | (1 << 27), code, True),
                (other_ns, code, False),
                (ns ^ (1 << 32), code, False), (ns ^ (1 << 85), code, False),
                (ns, code ^ 1, False), (ns, code ^ (1 << 16), False),
                (ns, code ^ (1 << 32), False), (ns, code ^ (1 << 64), False),
                (ns, code ^ (1 << 85), False), (ns, code ^ (1 << 28), False),
                (ns, code | (1 << 31), False),
            ]
            for ns_value, code_value, expected in cases:
                ctx.set(namespace.as_value(), ns_value)
                ctx.set(execution.as_value(), code_value)
                await ctx.delay(1e-9)
                assert bool(ctx.get(allowed)) is expected
                assert not ctx.get(empty)

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("defect", [
    "header_tag", "header_base", "header_table", "reserved_word", "extent",
    "self_seal", "self_location", "self_limit", "self_free", "self_g", "code_seal",
    "code_free", "code_g", "code_type", "code_extent", "missing_code", "non_uint32",
])
def test_malformed_v2_selection_cannot_derive_a_recipient(defect):
    words = image()
    base, root = 0x10000, 0x10000 // 4
    self_at, code_at = root + 16384 - 4, root + 16384 - 202 * 4
    mutations = {
        "header_tag": (root + 1, 0),
        "header_base": (root + 2, base + 4),
        "header_table": (root + 3, 0),
        "reserved_word": (root + 15, 1),
        "extent": (root, (words[root] & ~(15 << 23)) | (2 << 23)),
        "self_seal": (self_at + 2, words[self_at + 2] ^ 1),
        "self_location": (self_at, 0),
        "self_limit": (self_at + 1, words[self_at + 1] + 4),
        "self_free": (self_at + 1, words[self_at + 1] | (1 << 31)),
        "self_g": (self_at + 1, words[self_at + 1] | (1 << 30)),
        "code_seal": (code_at + 2, words[code_at + 2] ^ 1),
        "code_free": (code_at + 1, words[code_at + 1] | (1 << 31)),
        "code_g": (code_at + 1, words[code_at + 1] | (1 << 30)),
        "code_type": ((base + 0x4000) // 4, 0),
        "code_extent": (code_at, len(words) - 1),
        "missing_code": (code_at + 1, 0),
        "non_uint32": (100, True),
    }
    at, value = mutations[defect]
    words[at] = value
    # Isolate geometry/flags from seal failures for the edited descriptors.
    if defect == "extent":
        words[root + 3] = 32768 - 256 * 4
    if defect in ("self_location", "self_limit", "self_free", "self_g"):
        words[self_at + 2] = integrity32(words[self_at], words[self_at + 1])
    if defect in ("code_free", "code_g", "code_extent", "missing_code"):
        words[code_at + 2] = integrity32(words[code_at], words[code_at + 1])
    with pytest.raises(ValueError):
        MControlRecipient.from_image(words, namespace_base=base, slot=201, namespace_v2=True)


@pytest.mark.parametrize("slot", (0, 1, 2, 256))
def test_v2_derivation_does_not_implicitly_select_system_or_outside_slots(slot):
    with pytest.raises(ValueError):
        MControlRecipient.from_image(image(), namespace_base=0, slot=slot, namespace_v2=True)


def test_v2_derivation_requires_explicit_format_and_binds_the_entire_image():
    words = image()
    with pytest.raises(ValueError):
        MControlRecipient.from_image(words, namespace_base=0, slot=201)
    first = MControlRecipient.from_image(words, namespace_base=0, slot=201, namespace_v2=True)
    words[100] = 1
    second = MControlRecipient.from_image(words, namespace_base=0, slot=201, namespace_v2=True)
    assert first.image_sha256 != second.image_sha256
    assert replace(first, image_sha256=second.image_sha256) == second
