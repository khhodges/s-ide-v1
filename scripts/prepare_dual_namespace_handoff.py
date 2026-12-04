#!/usr/bin/env python3
"""Build private software-only handoff fixtures. Never contacts a board/server."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hardware.fixed_install_trial import name_words
from scripts.dual_namespace_handoff_sources import (
    BUFFER_SLOT, CASES, MAILBOX_BASE, MAILBOX_SLOT, native_sources,
)
from scripts.prepare_dual_namespace_preflight import (
    BOOT_SOURCE, NS_WORDS, SLOTS, fresh_thread,
)
from scripts.prepare_minimal_lazy_image import TARGET_BASE, compile_words, descriptor, gt
from shared.genesis_image import image_metadata
from shared.namespace_header import encode_namespace_header


def build(case="valid", *, run_tag=None):
    native = native_sources(case, run_tag=run_tag)
    boot = compile_words(BOOT_SOURCE)
    words = [0] * 32768
    regions, progress = [], {}
    count = len(native["payload"]) // 4

    def put(at, body, label, namespace, allocation=None):
        size = len(body) if allocation is None else allocation
        if size < len(body) or at < 0 or at + size > len(words) or any(
                at < r["endWord"] and r["startWord"] < at + size for r in regions):
            raise ValueError(f"Invalid or overlapping allocation: {label}")
        words[at:at + len(body)] = body
        regions.append(dict(name=label, namespace=namespace, startWord=at,
                            endWord=at + size))

    def entry(base, slot, desc):
        at = base + NS_WORDS - (slot + 1) * 4
        words[at:at + 4] = desc

    for number, label in enumerate(("primary", "peer")):
        base, cursor = number * NS_WORDS, number * NS_WORDS + 16
        boot_gt, system_gt, sr_gt = gt(3, version=3), gt(7, version=3), gt(4, version=7)
        system_thread = gt(2, rights=0)
        system_caps = (
            [system_gt, sr_gt, 0, gt(14, 3), gt(14, 3), 0,
             gt(MAILBOX_SLOT, 2), gt(16, 8), gt(17, 3)]
            if number == 0 else
            [system_gt, sr_gt, gt(16, 8), gt(17, 3), gt(5, version=7)])
        sr_caps = [sr_gt, gt(13, 2), gt(12, 1 if number == 0 else 3, 46)] + (
            [gt(14, 3), gt(14, 3)] if number == 0 else
            [gt(MAILBOX_SLOT, 1), gt(BUFFER_SLOT, 1)])
        programs = [
            (1, fresh_thread(boot_gt, gt(1, 0, 11), boot=True), 11, "Boot.Thread"),
            (2, fresh_thread(system_gt, system_thread), 0, "SYSTEM.Thread"),
            (3, list(boot[:-2]) + [boot_gt, system_thread], 3, "test.DualBoot"),
        ]
        for key, slot, caps, version in (
                (label, 7, system_caps, 3), (label + "_sr", 4, sr_caps, 7)):
            body = list(native["code"][key])
            if body[0] & 255 != len(caps):
                raise ValueError(f"Unexpected {key} C-list shape")
            body[-len(caps):] = caps
            programs.append((slot, body, version, key))
        programs += [
            (16, [gt(15, 0, 7)], 0, "test.SwitchTargets"),
            (17, [0], 0, "test.Progress"),
        ]
        for slot, body, sequence, name in programs:
            limit = MAILBOX_BASE // 4 if number == 0 else base + NS_WORDS - SLOTS * 4
            if cursor + len(body) > limit:
                raise ValueError("Residents overlap a reserved allocation")
            put(cursor, body, name, label)
            entry(base, slot, descriptor(cursor, len(body), sequence))
            if slot == 3:
                boot_at = cursor
            if slot == 17:
                progress[label] = cursor * 4
            cursor += len(body)
        put(base, encode_namespace_header(base * 4, NS_WORDS, SLOTS, boot_at * 4),
            "Namespace header", label)
        table = base + NS_WORDS - SLOTS * 4
        put(table, words[table:base + NS_WORDS], "Namespace table", label)
        for slot, desc in (
                (0, descriptor(base, 256, 7)),
                (12, descriptor(base, NS_WORDS, 46)),
                (13, descriptor(0xffffff1c, 1)),
                (15, descriptor((1 - number) * NS_WORDS, 256, 7)),
                (MAILBOX_SLOT, descriptor(MAILBOX_BASE // 4, len(native["record"])))):
            entry(base, slot, desc)
        if number == 0:
            entry(base, 14, descriptor(0x40000000, 1024))
        else:
            entry(base, BUFFER_SLOT, descriptor(TARGET_BASE // 4, count))
        for slot, name in ((5, "test.Installed"), (6, "test.LazyPeer")):
            entry(base, slot, name_words(name))

    put(MAILBOX_BASE // 4, [0] * len(native["record"]), "protected handoff", "shared")
    put(TARGET_BASE // 4, [], "absent peer payload; one-shot receive lease",
        "shared", count)
    raw = struct.pack("<32768I", *words)
    metadata = image_metadata(raw, system_slot=7, sr_slot=4)
    image_metadata(raw, namespace_base=65536, system_slot=7, sr_slot=4)
    if int(metadata["boot_namespace"], 16) != native["namespace"]:
        raise ValueError("Compiled receive identity differs from admitted Namespace")
    report = dict(
        format="church.dual-namespace-loader-handoff/v1", case=case,
        artifactSha256=hashlib.sha256(raw).hexdigest(),
        payloadSha256=hashlib.sha256(native["payload"]).hexdigest(),
        imageBytes=len(raw), targetBase=TARGET_BASE, payloadWords=count,
        mailboxBase=MAILBOX_BASE, handoffRecord=native["record"],
        localizedWords=native["localized"], sources=native["source"],
        methodSelectors=native["methods"],
        regions=sorted(regions, key=lambda r: r["startWord"]),
        progressByteAddresses=progress, expectedNativeProgress=[31, 41, 32],
        namespaceIdentity=metadata["boot_namespace"], expectedResult=78,
        peerEntryByteAddress=(NS_WORDS * 2 - 24) * 4,
        primaryEntryByteAddress=(NS_WORDS - 24) * 4,
        peerDescriptor=descriptor(TARGET_BASE // 4, count, 7),
        boundary="Preloaded image; real native core, RAM and framed Lazy ingress. Not physical evidence.",
        applicationImagePrepared=False, installationAllowed=False, activationAllowed=False,
        savedDesignsChanged=False, hardwareChanged=False, physicalCommandsSent=0,
        authority=dict(receiverNamespace="primary", peerReceiverGranted=False,
                       primaryPeerTableWrite=False, mailboxWriter="primary SYSTEM",
                       mailboxReader="peer SecurityRegulator", peerBufferRights="R",
                       primaryNamespaceDataRights="R", peerNamespaceDataRights="RW",
                       reservation="fixed, dedicated, never reused in this one-shot fixture"),
        runTag=run_tag, uartRecords=native["uart_records"],
    )
    return raw, native["payload"], report


def write_bundle(output, case="valid"):
    output = Path(output)
    generated = (ROOT / "generated-artifacts").resolve()
    if not output.resolve().is_relative_to(generated) or output.resolve() == generated:
        raise ValueError("Output must be a new generated-artifacts subdirectory")
    if output.exists() or output.is_symlink():
        raise ValueError("Retained evidence is immutable")
    raw, payload, report = build(case)
    from scripts.dual_namespace_handoff_probe import delivery_bytes, probe
    packet, wire = delivery_bytes(payload, report)
    report["deliveryPacketSha256"] = hashlib.sha256(packet).hexdigest()
    report["framedInputSha256"] = hashlib.sha256(wire).hexdigest()
    output.mkdir(parents=True)
    (output / "image.bin").write_bytes(raw)
    (output / "payload.le.bin").write_bytes(payload)
    (output / "delivery.drx1").write_bytes(packet)
    (output / "framed-input.bin").write_bytes(wire)
    for name, source in report["sources"].items():
        (output / (name + ".cloomc")).write_text(source)
    (output / "candidate.json").write_text(json.dumps(report, indent=2))
    result = probe(raw, payload, report)
    (output / "native-result.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--case", choices=CASES, default="valid")
    args = parser.parse_args()
    result = write_bundle(args.output, args.case)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 2)
