#!/usr/bin/env python3
"""Disposable native CALL/wait/worker diagnostic; never contacts a board."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hardware.fixed_install_trial import constant, name_words
from scripts.prepare_minimal_lazy_image import (
    NS_WORDS, SLOTS, TARGET_BASE, compile_words, descriptor, gt,
    replace_exact, trial_sources,
)
from scripts.prepare_dual_namespace_preflight import BOOT_SOURCE, fresh_thread
from scripts.prepare_minimal_lazy_uart import uart_source
from shared.genesis_image import image_metadata
from shared.namespace_header import encode_namespace_header

USER_THREAD, WORKER_THREAD = 8, 9
USER_CODE, WORKER_CODE, PROGRESS_SLOT = 10, 11, 17


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def log(tag, stage, text=None):
    return uart_source(text or f"FR1|{tag}|{stage}\n", stage)


def sources(tag, namespace):
    native, payload, target_caps = trial_sources(namespace, payload_revision="changed")
    target_descriptor = descriptor(TARGET_BASE // 4, len(payload) // 4, 7)
    sr = native["sr"]
    # Unlike the earlier manual receiver test, CALL needs a valid descriptor
    # for the nonresident target. SR must validate that exact initial binding.
    for index, (old, new) in enumerate(zip(name_words("test.Installed"), target_descriptor)):
        prefix = (constant("DR15", NS_WORDS - 24 + index) +
                  "DREAD DR2, CR11, #0, DR15\n")
        sr = replace_exact(sr, prefix + constant("DR3", old),
                           prefix + constant("DR3", new))

    system = replace_exact(
        native["system"],
        "test.Setup RW, test.Installed E }",
        "test.Setup RW, test.Installed E, test.RequesterThread, "
        "test.WorkerThread, test.Progress RW }")
    handoff = (
        " LOAD CR1, CR6, #6\n MCMP DR0, #1\n CHANGE CR1\n"
        " BRANCHNE system_bad\n MCMP DR5, #5\n BRANCHNE system_bad\n" +
        constant("DR9", gt(USER_THREAD, 0)) +
        " MCMP DR6, DR9\n BRANCHNE system_bad\n" +
        log(tag, "REQUEST", f"FR1|{tag}|REQUEST|slot=5\n"))
    system = replace_exact(system, "method Run() {\n", "method Run() {\n" + handoff)
    system = replace_exact(
        system, " LOAD CR2, CR6, #3\nwait_receipt:\n",
        log(tag, "ARMED") + " LOAD CR2, CR6, #3\nwait_receipt:\n")
    system = replace_exact(system, " BRANCHNE wait_receipt\n",
                           " BRANCHNE yield_wait_worker\n")
    begin = system.index(" LOAD CR1, CR6, #5\n CALL CR1, #0\n")
    end = system.index("system_bad:\n", begin)
    system = system[:begin] + log(tag, "RELEASED") + """
steady:
 LOAD CR1, CR6, #6
 MCMP DR0, #1
 CHANGE CR1
 LOAD CR1, CR6, #7
 MCMP DR0, #1
 CHANGE CR1
 BRANCH steady
yield_wait_worker:
 LOAD CR1, CR6, #7
 MCMP DR0, #1
 CHANGE CR1
 BRANCH wait_receipt
""" + system[end:]
    user = """abstraction test.Requester {
capabilities { SELF E, test.Installed E, test.SystemThread, test.Progress RW, test.Setup RW }
method Run() {
 LOAD CR1, CR6, #1
again:
 CALL CR1, #0
 MCMP DR1, #0
 BRANCHNE bad
 MCMP DR2, #78
 BRANCHNE bad
 IADD DR8, DR8, #1
 LOAD CR2, CR6, #3
 DWRITE DR8, CR2, #1
""" + log(tag, "CALL_RETURNED") + """
 LOAD CR1, CR6, #2
 MCMP DR0, #1
 CHANGE CR1
 LOAD CR1, CR6, #1
 BRANCH again
bad:
 HARDFAULT "requester result mismatch"
}
}"""
    worker = """abstraction test.Worker {
capabilities { SELF E, test.SystemThread, test.Progress RW, test.Unused, test.Setup RW }
method Run() {
again:
 IADD DR8, DR8, #1
 LOAD CR2, CR6, #2
 DWRITE DR8, CR2, #0
""" + log(tag, "WORKER") + """
 LOAD CR1, CR6, #1
 MCMP DR0, #1
 CHANGE CR1
 BRANCH again
}
}"""
    return dict(system=system, sr=sr, user=user, worker=worker,
                boot=BOOT_SOURCE, payload=native["payload"], peer=native["peer"]), payload, target_caps


def build(tag="0102030405060708"):
    if not re.fullmatch("[0-9a-f]{16}", tag):
        raise ValueError("Run tag must be exactly 16 lowercase hex digits")
    root = descriptor(0, SLOTS * 4, 7)
    namespace = (0x02070000 | root[1] << 64)
    authored, payload, target_caps = sources(tag, namespace)
    code = {name: compile_words(source) for name, source in authored.items()}
    words = [0] * 32768
    regions = []
    cursor = 16

    def entry(slot, value, base=0):
        at = base + NS_WORDS - (slot + 1) * 4
        words[at:at + 4] = value

    def put(slot, body, version, name, caps=None):
        nonlocal cursor
        body = list(body)
        if caps is not None:
            if body[0] & 255 != len(caps):
                raise ValueError(f"{name}: unexpected capability count")
            body[-len(caps):] = caps
        if cursor + len(body) > TARGET_BASE // 4:
            raise ValueError("Diagnostic residents overlap the target reservation")
        at = cursor
        words[at:at + len(body)] = body
        entry(slot, descriptor(at, len(body), version))
        regions.append(dict(name=name, startWord=at, endWord=at + len(body)))
        cursor += len(body)
        return at

    boot_gt, system_gt, system_thread = gt(3, version=3), gt(7, version=3), gt(2, 0)
    put(1, fresh_thread(boot_gt, gt(1, 0, 11), boot=True), 11, "Boot.Thread")
    put(2, fresh_thread(system_gt, system_thread), 0, "SYSTEM.Thread")
    put(USER_THREAD, fresh_thread(gt(USER_CODE, version=3), gt(USER_THREAD, 0)),
        0, "Requester.Thread")
    put(WORKER_THREAD, fresh_thread(gt(WORKER_CODE, version=3), gt(WORKER_THREAD, 0)),
        0, "Worker.Thread")
    boot_at = put(3, code["boot"], 3, "Boot",
                  [boot_gt, system_thread])
    put(7, code["system"], 3, "SYSTEM",
        [system_gt, gt(4, version=7), 0, gt(14, 3), gt(14, 3),
         target_caps[0], gt(USER_THREAD, 0), gt(WORKER_THREAD, 0), gt(PROGRESS_SLOT, 3)])
    put(4, code["sr"], 7, "SecurityRegulator",
        [gt(4, version=7), gt(13, 2), gt(12, 3, 46), gt(14, 3), gt(14, 3)])
    user_at = put(USER_CODE, code["user"], 3, "Requester",
                  [gt(USER_CODE, version=3), target_caps[0], system_thread,
                   gt(PROGRESS_SLOT, 3), gt(14, 3)])
    worker_at = put(WORKER_CODE, code["worker"], 3, "Worker",
                    [gt(WORKER_CODE, version=3), system_thread, gt(PROGRESS_SLOT, 3),
                     0, gt(14, 3)])
    progress_at = put(PROGRESS_SLOT, [0, 0], 0, "Progress")
    entry(0, root)
    entry(5, descriptor(TARGET_BASE // 4, len(payload) // 4, 7))
    # cw=0 means nonresident, but the retained allocation/header must remain
    # structurally valid. An all-zero header is malformed, not a Lazy request.
    absent_header = struct.unpack_from("<I", payload)[0] & ~(0x1fff << 10)
    words[TARGET_BASE // 4] = absent_header
    entry(6, name_words("test.LazyPeer"))
    entry(12, descriptor(0, NS_WORDS, 46))
    entry(13, descriptor(0xffffff1c, 1))
    entry(14, descriptor(0x40000000, 1024))
    words[:16] = encode_namespace_header(0, NS_WORDS, SLOTS, boot_at * 4)
    # Keep the second Namespace structurally valid but inactive in this test.
    peer = NS_WORDS
    peer_boot = peer + 16 + 1024
    peer_thread = fresh_thread(system_gt, gt(1, 0, 11), boot=True)
    words[peer + 16:peer + 16 + len(peer_thread)] = peer_thread
    peer_code = list(code["peer"])
    peer_code[-1] = system_gt
    words[peer_boot:peer_boot + len(peer_code)] = peer_code
    entry(0, descriptor(peer, 256, 7), peer)
    entry(1, descriptor(peer + 16, 1024, 11), peer)
    entry(7, descriptor(peer_boot, len(peer_code), 3), peer)
    words[peer:peer + 16] = encode_namespace_header(peer * 4, NS_WORDS, SLOTS, peer_boot * 4)
    raw = struct.pack("<32768I", *words)
    metadata = image_metadata(raw, system_slot=7, sr_slot=4)
    return raw, payload, dict(
        format="church.free-running-lazy-diagnostic/v1", runTag=tag,
        scope="fixed-target missing CALL, delayed delivery, second USER progress, original CALL resume",
        artifactSha256=digest(raw), payloadSha256=digest(payload),
        namespaceIdentity=f"{namespace:024x}", metadataHex=metadata["metadata_bytes"].hex(),
        systemSlot=7, srSlot=4, targetSlot=5, targetBase=TARGET_BASE,
        userCodeBase=user_at * 4, workerCodeBase=worker_at * 4,
        progressBase=progress_at * 4, regions=regions, sources=authored,
        absentHeader=absent_header,
        initiallyAbsent=((absent_header >> 10) & 0x1fff) == 0 and
                        not any(raw[TARGET_BASE + 4:TARGET_BASE + len(payload)]),
        installationAllowed=False, activationAllowed=False,
        hardwareChanged=False, physicalCommandsSent=0,
    )


def write_bundle(output, tag):
    output = Path(output)
    if output.exists():
        raise ValueError("Candidate output is immutable; choose a new directory")
    raw, payload, report = build(tag)
    output.mkdir(parents=True)
    (output / "image.bin").write_bytes(raw)
    (output / "payload.le.bin").write_bytes(payload)
    from hardware.direct_receive_protocol import frame
    from scripts.export_genesis_image_bundle import export_bundle
    packet = frame(namespace=int(report["namespaceIdentity"], 16), slot=5,
                   session=9, request=4, ticket=1, payload=payload)
    (output / "delivery.drx1").write_bytes(packet)
    bundle = export_bundle(dict(
        source_image_base64=base64.b64encode(raw).decode("ascii"),
        artifact_sha256=digest(raw),
        lazy_packet_base64=base64.b64encode(packet).decode("ascii"),
        lazy_packet_sha256=digest(packet),
        namespace_base=0, system_slot=7, sr_slot=4),
        f"Free-running Lazy CALL diagnostic — {tag}")
    (output / "free-running-lazy-image.json").write_text(json.dumps(bundle, indent=2) + "\n")
    report = dict(report)
    authored = report.pop("sources")
    report["sourceHashes"] = {name: digest(source.encode()) for name, source in authored.items()}
    report["lazyPacketSha256"] = digest(packet)
    for name, source in authored.items():
        (output / f"{name}.cloomc").write_text(source)
    (output / "candidate.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--run-tag", required=True)
    args = parser.parse_args()
    print(json.dumps(write_bundle(args.output, args.run_tag), indent=2))
