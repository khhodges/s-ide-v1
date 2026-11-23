"""Exact disposable two-Namespace image for native safe-retirement tests.

No production module imports this builder. No saved artifact, ISA or RTL is
changed. The only executing path is Boot -> SYSTEM -> SR -> allocator -> SYSTEM.
"""
from pathlib import Path
import struct

from hardware.fixed_install_trial import PAYLOAD_SOURCE, name_words
from hardware.hw_types import (
    GT_TYPE_INFORM, PERM_MASK_E, PERM_MASK_R, PERM_MASK_W, make_gt,
)
from hardware.integrity32 import integrity32
from hardware.native_reuse_program import program
from hardware.test_sr_make_inform_core import compile_words
from shared.genesis_image import image_metadata
from shared.namespace_header import encode_namespace_header

BASE, CAPACITY, NS_WORDS = 0x10000, 512, (16384, 8192)
LOCAL_THREAD, LOCAL_SUSPENDED, PEER_THREAD = 0x40, 0x6000, 0x18040
PEER_BASE, WORK, STATE, ORIGINAL = 0x18000, 0xF100, 0xF000, 0x11000
SR_BASE, SYSTEM_BASE, PMM_BASE = 0x7000, 0x3000, 0x4000


def gt(slot, rights=PERM_MASK_E, version=7):
    return make_gt(GT_TYPE_INFORM, rights, slot, version)


def descriptor(base, words, version=7):
    authority = (words - 1) | version << 21
    return [base // 4, authority, integrity32(base // 4, authority), 0]


def device_descriptor(address, words):
    """V2 RAM locations are word offsets; device locations stay byte addresses."""
    authority = words - 1
    return [address, authority, integrity32(address, authority), 0]


def thread_header(size):
    return 31 << 27 | (size.bit_length() - 7) << 23 | 32 << 10 | 0x20C


def build(*, peer_data_base=0x12000, peer_home=False, peer_frame=False,
          local_frame=False, local_home=False, clist_root=False, escaped_pool=False,
          local_alias=False, replacement=False, repeated=False, interruption=None):
    """Compile a closed design; optional references are *real RAM contents*.

    No test parameter selects a result. Overlap and retention are evaluated by
    native instructions from actual Namespace, Thread and C-list bytes.
    """
    if repeated and not replacement:
        raise ValueError("Repeated cycles require the replacement software")
    if interruption not in (None, "retirement", "released", "clearing",
                            "inspection", "publication", "published"):
        raise ValueError("Unknown native interruption phase")
    if interruption and (not replacement or repeated):
        raise ValueError("Interruption requires the single-cycle replacement fixture")
    boot = compile_words("""abstraction test.Boot {
capabilities { SELF E, test.System E }
method Run() {
 LOAD CR11, CR6, #1
 CALL CR11, #0
 IADD DR15, DR1, #90
done:
 BRANCH done
}
}""")
    system = compile_words("""abstraction test.System {
capabilities { SELF E, test.RangeRetirement E }
method Run() {
 LOAD CR11, CR6, #1
 CALL CR11, #0
 IADD DR15, DR1, #90
done:
 BRANCH done
}
}""")
    pmm_source = Path("simulator/cloomc/physical_memory_manager.cloomc").read_text()
    if interruption == "clearing":
        marker = "    DWRITE DR0, CR8, #0, DR10"
        assert pmm_source.count(marker) == 1
        pmm_source = pmm_source.replace(
            marker, marker + '\n    HARDFAULT "disposable lifecycle interruption"')
    pmm = compile_words(pmm_source)
    peer = compile_words("""abstraction test.Peer {
capabilities { SELF E, test.Data R }
method Run() {
 IADD DR1, DR0, #0
 RETURNAL #0
}
}""")
    body = compile_words(PAYLOAD_SOURCE)
    assert len(body) <= CAPACITY
    if (type(peer_data_base) is not int or peer_data_base & 3 or
            peer_data_base < 0 or peer_data_base + len(body) * 4 > 0x20000):
        raise ValueError("peer data binding must be aligned and inside physical RAM")
    state = [0x504D4D31, CAPACITY, CAPACITY, BASE, 1, 43, 0, CAPACITY, 42, 1]
    headers = [
        encode_namespace_header(0, NS_WORDS[0], 32, 0x2000),
        encode_namespace_header(PEER_BASE, NS_WORDS[1], 32, 0x1A000),
    ]
    sr_caps = [
        gt(4), gt(12, 3), gt(16, 1), gt(15, 1), gt(21, 1), gt(18, 1),
        gt(20, 3), gt(19, 1), gt(17, 1), gt(22, 1), gt(11),
        gt(3, 1), gt(7, 1), gt(4, 1), gt(11, 1), gt(23, 1),
    ]
    cap_lists = [
        [gt(3), gt(7)], [gt(7), gt(4)], sr_caps,
        [gt(11), gt(19, 3), gt(17, 3)],
        [gt(3), gt(5, 1) if clist_root else 0],
    ]
    profile = dict(
        ns_words=NS_WORDS, base=BASE, capacity=CAPACITY, request=len(body),
        state=state, headers=headers,
        interruption=interruption,
        thread_headers=[thread_header(1024), thread_header(256), thread_header(256)],
    )
    delivery = None
    if replacement:
        from hardware.native_reuse_delivery import sources as delivery_sources
        # Same root identity as image_metadata; checked again on final bytes.
        root_auth = descriptor(0, 128)[1]
        namespace = (0x02000000 | 7 << 16) | root_auth << 64
        changed = compile_words(PAYLOAD_SOURCE.replace("#77", "#88"))
        system_source, install_source, delivery = delivery_sources(
            changed, namespace, base=BASE, capacity=CAPACITY, ticket=state[5],
            interruption=interruption)
        if repeated:
            from hardware.native_reuse_lifecycle import two_cycles
            changed_second = compile_words(PAYLOAD_SOURCE.replace("#77", "#99"))
            system_source, install_source, rounds = two_cycles(
                changed, changed_second, namespace, base=BASE, capacity=CAPACITY)
            profile["rounds"] = rounds
        system = compile_words(system_source)
        sr_caps.append(gt(14, 3, version=0))
        if repeated:
            sr_caps.append(gt(25, 1))
        cap_lists[1] = [gt(7), gt(4), gt(20, 3),
                        gt(13, 2, version=0), gt(14, 3, version=0)]
        profile["unresolved"] = {(0, delivery["slot"]): name_words("test.Installed")}
        if repeated:
            profile["unresolved"][(0, 27)] = name_words("test.Second")
        profile["delivery"] = delivery
    # SR's own canonical header/size and descriptor are part of its native
    # binding checks. Fixed-width constant emission makes this converge.
    sr = [0] * 8192
    source = None
    for _ in range(4):
        local = {
            0: descriptor(0, 128), 1: descriptor(LOCAL_THREAD, 1024),
            3: descriptor(0x2000, len(boot)), 4: descriptor(SR_BASE, len(sr)),
            5: descriptor(BASE, len(body)), 7: descriptor(SYSTEM_BASE, len(system)),
            11: descriptor(PMM_BASE, len(pmm)), 12: descriptor(0, NS_WORDS[0]),
            15: descriptor(LOCAL_THREAD, 1024), 16: descriptor(PEER_BASE, NS_WORDS[1]),
            17: descriptor(BASE, CAPACITY), 18: descriptor(PEER_THREAD, 256),
            19: descriptor(STATE, 64), 20: descriptor(WORK, 64),
            21: descriptor(LOCAL_SUSPENDED, 256), 22: descriptor(ORIGINAL, CAPACITY),
            23: descriptor(0x1A000, len(peer)),
        }
        remote = {
            0: descriptor(PEER_BASE, 128), 1: descriptor(PEER_THREAD, 256),
            3: descriptor(0x1A000, len(peer)), 5: descriptor(peer_data_base, len(body)),
        }
        if local_alias:
            local[24] = descriptor(BASE, len(body))
        if replacement:
            local[13] = device_descriptor(0xFFFFFF1C, 1)
            local[14] = device_descriptor(0x40000000, 1024)
            profile["devices"] = [local[13], local[14]]
        if repeated:
            local[25] = descriptor(ORIGINAL + CAPACITY * 4, CAPACITY)
            # Initially unresolved; after the first native cycle this exact row
            # is a descriptor. Both forms are checked by the same native code.
            local[26] = name_words("test.Installed")
            following_local = {k: list(v) for k, v in local.items()}
            following_local[5] = descriptor(0, len(body))
            following_local[26] = descriptor(BASE, len(changed))
            following_state = list(state)
            following_state[5], following_state[8] = 44, 43
            profile["following"] = dict(
                state=following_state, known=[following_local, remote])
        profile["known"] = [local, remote]
        codes = [boot, system, sr, pmm, peer]
        profile["code_headers"] = [code[0] for code in codes]
        profile["code_views"] = [
            (11, 0, len(boot), 2, {}), (12, 0, len(system), len(cap_lists[1]), {}),
            (13, 0, len(sr), len(sr_caps), {8: sr_caps[8]}),
            (14, 0, len(pmm), 3, {2: cap_lists[3][2]}),
            (15, 1, len(peer), 2, {}),
        ]
        source = program(profile)
        if replacement:
            source = source.rsplit("}", 1)[0] + install_source + "}\n"
        new_sr = compile_words(source)
        if len(new_sr) == len(sr) and new_sr[0] == sr[0]:
            sr = new_sr
            break
        sr = new_sr
    else:
        raise AssertionError("native inventory/header constants did not converge")
    assert len(sr) <= 8192 and len(pmm) <= 2048
    assert len(boot) <= 1024 and len(system) <= 1024
    words = [0] * 32768

    def put(base, data):
        words[base // 4:base // 4 + len(data)] = data

    for context in range(2):
        ns_base = 0 if context == 0 else PEER_BASE
        put(ns_base, headers[context])
        for slot, entry in profile["known"][context].items():
            put(ns_base + (NS_WORDS[context] - (slot + 1) * 4) * 4, entry)
    put((NS_WORDS[0] - 7 * 4) * 4, name_words("test.LazyPeer"))
    if replacement:
        for (context, slot), name in profile["unresolved"].items():
            ns_base = 0 if context == 0 else PEER_BASE
            put(ns_base + (NS_WORDS[context] - (slot + 1) * 4) * 4, name)
    for address, code, caps in zip(
            (0x2000, SYSTEM_BASE, SR_BASE, PMM_BASE, 0x1A000),
            (boot, system, sr, pmm, peer), cap_lists):
        put(address, code)
        put(address + (len(code) - len(caps)) * 4, caps)
    # Old body's canonical self reference is internal to the retiring body.
    # It is not an external root. Its immutable admitted copy includes slack.
    old = list(body)
    old[-2:] = [gt(5), make_gt(2, PERM_MASK_E, 6, 0)]
    put(BASE, old)
    put(ORIGINAL, old)
    if repeated:
        original_second = list(changed)
        original_second[-2:] = [rounds[0]["own"], rounds[0]["lazy"]]
        put(ORIGINAL + CAPACITY * 4, original_second)
    put(STATE, state)
    for address, size, entry in (
            (LOCAL_THREAD, 1024, gt(3)), (LOCAL_SUSPENDED, 256, gt(3)),
            (PEER_THREAD, 256, gt(3))):
        caps = size - 12
        put(address, [thread_header(size)])
        put(address + 17 * 4, [0xA0001000 | (caps - 3)])
        put(address + (caps - 2) * 4, [entry, 0x1000 | (0x7FFF << 13) | (caps - 1)])
        put(address + caps * 4, [entry, gt(1, 0)])

    if peer_home:
        put(PEER_THREAD + (256 - 12 + 2) * 4, [gt(5, PERM_MASK_R)])
    if local_home:
        put(LOCAL_SUSPENDED + (256 - 12 + 2) * 4, [gt(5, PERM_MASK_R)])
    if escaped_pool:
        put(LOCAL_SUSPENDED + (256 - 12 + 2) * 4, [gt(17, PERM_MASK_R | PERM_MASK_W)])
    if local_alias:
        put(LOCAL_SUSPENDED + (256 - 12 + 2) * 4, [gt(24, PERM_MASK_R)])
    for requested, address in ((peer_frame, PEER_THREAD), (local_frame, LOCAL_SUSPENDED)):
        if requested:
            caps = 256 - 12
            put(address + 17 * 4, [0xA0001000 | (caps - 5)])
            put(address + (caps - 4) * 4, [gt(5), 0x1000 | (caps - 3)])
    raw = struct.pack("<32768I", *words)
    metadata = image_metadata(raw, system_slot=7, sr_slot=4)
    if replacement:
        assert int(metadata["boot_namespace"], 16) == namespace
    if repeated or interruption:
        from hardware.native_reuse_lifecycle import instruction_map
        profile["instruction_map"] = instruction_map(
            pmm_source if interruption == "clearing" else source,
            PMM_BASE if interruption == "clearing" else SR_BASE)
        if repeated:
            profile["instruction_map"].update(instruction_map(system_source, SYSTEM_BASE))
    return raw, metadata, profile, source
