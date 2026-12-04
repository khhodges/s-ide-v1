#!/usr/bin/env python3
"""Build a disposable two-Namespace Lazy trial for the unchanged Genesis FPGA.

Only software/data is generated. No backend import, saved-library write, serial
access, install, START, RTL export, vendor build or board operation is performed.
This fixed diagnostic is not the Alice/Mallory application or a generic linker.
"""
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hardware.fixed_install_trial import constant, name_words, payload_profile, sources
from hardware.hw_types import GT_TYPE_INFORM, PERM_MASK_E, make_gt
from hardware.integrity32 import integrity32
from hardware.direct_receive_protocol import frame as direct_frame
from shared.genesis_image import IMAGE_BYTES, image_metadata
from shared.namespace_header import encode_namespace_header

NS_WORDS = 16384
SLOTS = 64
TARGET_BASE = 0xE000
TARGET_SLOT, SYSTEM_SLOT, SR_SLOT = 5, 7, 4
THREAD_WORDS = 1024
VERSIONS = dict(root=7, thread=11, system=3, sr=7, target=7)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def compile_words(source):
    script = """const C=require('./simulator/cloomc_compiler');
const B=require('./simulator/lump_builder');
const c=new C().compile(JSON.parse(require('fs').readFileSync(0,'utf8')),[]);
if(c.errors.length)throw Error(JSON.stringify(c.errors));
console.log(JSON.stringify(Array.from(B.buildLump(c).words)));"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT,
                            input=json.dumps(source), text=True, capture_output=True,
                            timeout=30, check=True)
    return json.loads(result.stdout)


def replace_exact(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError("Native trial source changed; review the software adaptation")
    return text.replace(old, new)


def receiver_source(source, registers):
    """Use ordinary source-level bank-selector MMIO, never rewrite ISA words."""
    def rewrite(match):
        op, data, cr, index = match.groups()
        selector = constant("DR15", (registers[cr] << 8) | int(index))
        selector += f"DWRITE DR15, {cr}, #9\n"
        port = 8 if op == "DREAD" and int(index) == 0 else 7
        if op == "DWRITE" and int(index) == 0:
            port = 10
        return selector + f"{op} {data}, {cr}, #{port}"
    return re.sub(
        rf"\b(DREAD|DWRITE) (DR\d+), ({'|'.join(registers)}), #(\d+)(?!\d)",
        rewrite, source)


def descriptor(location, words, version=0):
    authority = (words - 1) | version << 21
    return [location, authority, integrity32(location, authority), 0]


def gt(slot, rights=PERM_MASK_E, version=0):
    return make_gt(GT_TYPE_INFORM, rights, slot, version)


def trial_sources(namespace, *, payload_revision="original"):
    """Adapt the existing one-payload trial in software, with M held only by SR."""
    payload_source, expected_result = payload_profile(payload_revision)
    payload_words = compile_words(payload_source)
    sr, system, payload, caps = sources(
        payload_words, namespace, payload_revision=payload_revision)
    # Reuse the qualified native fixed-profile checks, changing only source
    # constants for this software image's V2 table and reserved destination.
    for slot in (5, 6):
        for i in range(4):
            sr = replace_exact(
                sr, f"DREAD DR2, CR11, #{slot*4+i}\n",
                constant("DR15", NS_WORDS - (slot + 1) * 4 + i) +
                "DREAD DR2, CR11, #0, DR15\n")
    sr = replace_exact(sr, "IADD DR9, DR0, #20\n",
                       constant("DR9", NS_WORDS - 24))
    sr = replace_exact(sr, constant("DR3", 0x8000), constant("DR3", TARGET_BASE))
    sr = replace_exact(sr, constant("DR4", 0x8000 // 4),
                       constant("DR4", TARGET_BASE // 4))
    system = replace_exact(system, constant("DR2", 0x8000),
                           constant("DR2", TARGET_BASE))

    # The controller no longer manufactures a GT under M. Genesis supplies an
    # ordinary target E-GT in its private C-list. It LOADs that GT only after SR
    # publication and custody release, so no pre-install target use is hidden.
    begin = system.index("method Run() {") + len("method Run() {")
    end = system.index(" LOAD CR3, CR6, #4\n", begin)
    system = system[:begin] + "\n" + system[end:]
    system = replace_exact(
        system,
        "SELF E, ide.SecurityRegulator E, ide.MControl W, test.Evidence R, test.Setup RW",
        "SELF E, ide.SecurityRegulator E, test.Unused, test.Evidence R, test.Setup RW, test.Installed E")
    system = replace_exact(system, """ IADD DR1, DR0, #1
 LOAD CR11, CR6, #1
 CALL CR11, #8
 MCMP DR1, #0
 BRANCHNE system_bad
""", "")
    system = replace_exact(system, """ CALL CR1, #0
 RETURNAL #0
system_bad:
 IADD DR1, DR0, #1
 RETURNAL #0
""", """ LOAD CR1, CR6, #5
 CALL CR1, #0
 MCMP DR1, #0
 BRANCHNE system_bad
 MCMP DR2, #77
 BRANCHNE system_bad
 IADD DR15, DR0, #99
minimal_done:
 BRANCH minimal_done
system_bad:
 HARDFAULT "minimal Lazy test failed"
""")
    system = replace_exact(system, " MCMP DR2, #77\n",
                           f" MCMP DR2, #{expected_result}\n")
    sr = receiver_source(sr, {"CR2": 1, "CR3": 0})
    system = receiver_source(system, {"CR2": 0, "CR3": 2})
    idle = """abstraction test.System {
capabilities { SELF E }
method Run() {
idle:
 BRANCH idle
}
}"""
    return dict(system=system, sr=sr, payload=payload_source, peer=idle), payload, caps


def build(*, system_transform=None, payload_revision="original"):
    """Build a selected fixed software profile with an optional source transform.

    The transform runs before ordinary compilation and allocation. The default
    profile without a transform remains byte-for-byte unchanged.
    """
    _, expected_result = payload_profile(payload_revision)
    root_descriptor = descriptor(0, SLOTS * 4, VERSIONS["root"])
    namespace = ((0x02000000 | VERSIONS["root"] << 16)
                 | root_descriptor[1] << 64)
    authored, payload, target_caps = trial_sources(
        namespace, payload_revision=payload_revision)
    if system_transform is not None:
        authored["system"] = system_transform(authored["system"], namespace)
    code = {name: compile_words(source) for name, source in authored.items()}
    if payload != struct.pack(f"<{len(code['payload'])}I", *code["payload"]):
        raise ValueError("Trial payload compilation is not deterministic")
    words = [0] * (IMAGE_BYTES // 4)
    regions = []
    table_start = NS_WORDS - SLOTS * 4

    def put(start, body, name, namespace_name, *, allocated=None):
        allocated = len(body) if allocated is None else allocated
        end = start + allocated
        if len(body) > allocated or start < 0 or end > len(words):
            raise ValueError("Image allocation escapes physical RAM")
        if any(start < r["endWord"] and r["startWord"] < end for r in regions):
            raise ValueError(f"{name} overlaps another image allocation")
        words[start:start + len(body)] = body
        regions.append(dict(name=name, namespace=namespace_name,
                            startWord=start, endWord=end, bytes=allocated * 4))

    def entry(ns_base, slot, value):
        at = ns_base + NS_WORDS - (slot + 1) * 4
        words[at:at + 4] = value

    def thread(ns_base, location, size, entry_gt, version):
        body = [0] * size
        caps_at = size - 12
        body[0] = 31 << 27 | (size.bit_length() - 7) << 23 | 32 << 10 | 0x20c
        body[17] = 0xa0001000 | (caps_at - 3)
        body[caps_at - 2:caps_at + 2] = [
            entry_gt, 0x1000 | 0x7fff << 13 | (caps_at - 1),
            entry_gt, gt(1, rights=0, version=version)]
        put(location, body, "Boot.Thread", "primary" if ns_base == 0 else "peer")
        entry(ns_base, 1, descriptor(location, size, version))

    system_gt, sr_gt = gt(SYSTEM_SLOT, version=3), gt(SR_SLOT, version=7)
    system_at = 16 + THREAD_WORDS
    sr_at = system_at + len(code["system"])
    if sr_at + len(code["sr"]) > TARGET_BASE // 4:
        raise ValueError("Resident code does not fit before the reserved Lazy destination")
    peer_base = NS_WORDS
    peer_at = peer_base + 16 + 256
    headers = (
        encode_namespace_header(0, NS_WORDS, SLOTS, system_at * 4),
        encode_namespace_header(peer_base * 4, NS_WORDS, SLOTS, peer_at * 4),
    )
    for base, header, label in ((0, headers[0], "primary"), (peer_base, headers[1], "peer")):
        put(base, header, "Namespace V2 header", label)
        put(base + table_start, [0] * (SLOTS * 4), "Namespace table", label)
        entry(base, 0, descriptor(base, SLOTS * 4, 7))
    thread(0, 16, THREAD_WORDS, system_gt, 11)
    thread(peer_base, peer_base + 16, 256, system_gt, 11)
    primary_caps = {
        "system": [system_gt, sr_gt, 0, gt(14, 3), gt(14, 3), target_caps[0]],
        "sr": [sr_gt, gt(13, 2), gt(12, 3, 46), gt(14, 3), gt(14, 3)],
    }
    for key, at, slot, version in (
            ("system", system_at, SYSTEM_SLOT, 3), ("sr", sr_at, SR_SLOT, 7)):
        body = list(code[key])
        caps = primary_caps[key]
        if body[0] & 255 != len(caps):
            raise ValueError(f"{key}: compiled C-list differs from reviewed binding")
        body[-len(caps):] = caps
        put(at, body, "test.System" if key == "system" else "ide.SecurityRegulator", "primary")
        entry(0, slot, descriptor(at, len(body), version))
    peer_body = list(code["peer"])
    peer_body[-1] = system_gt
    put(peer_at, peer_body, "test.System (idle)", "peer")
    entry(peer_base, SYSTEM_SLOT, descriptor(peer_at, len(peer_body), 3))
    entry(0, 12, descriptor(0, NS_WORDS, 46))
    entry(0, 13, descriptor(0xffffff1c, 1))
    entry(0, 14, descriptor(0x40000000, 1024))
    entry(0, 15, descriptor(peer_base, SLOTS * 4, 7))
    entry(peer_base, 15, descriptor(0, SLOTS * 4, 7))
    for slot, name in ((5, "test.Installed"), (6, "test.LazyPeer")):
        entry(0, slot, name_words(name))
    put(TARGET_BASE // 4, [], "test.Installed (absent; reserved)", "primary",
        allocated=len(payload) // 4)
    raw = struct.pack(f"<{len(words)}I", *words)
    metadata = image_metadata(raw, system_slot=SYSTEM_SLOT, sr_slot=SR_SLOT)
    peer_metadata = image_metadata(raw, namespace_base=peer_base * 4)
    return raw, payload, dict(
        format="church.minimal-lazy-diagnostic/v1", status="candidate-unverified",
        scope="One active Namespace, one idle peer, one fixed direct-reception Lazy target",
        sourceKind="new disposable software; not selected saved application artifacts",
        artifactSha256=sha(raw), imageBytes=len(raw), payloadSha256=sha(payload),
        payloadBytes=len(payload), protocol="genesis-framed-v1",
        namespaceBase=0, systemSlot=SYSTEM_SLOT, srSlot=SR_SLOT,
        metadataHex=metadata["metadata_bytes"].hex(),
        namespaceIdentity=metadata["boot_namespace"],
        peerNamespaceIdentity=peer_metadata["boot_namespace"],
        target=dict(name="test.Installed", slot=TARGET_SLOT, version=7,
                    byteAddress=TARGET_BASE, session=9, request=4, ticket=1),
        payloadRevision=payload_revision,
        fixedAssignment=dict(
            payloadWords=len(payload) // 4, payloadSha256=sha(payload),
            checks="Native SYSTEM setup and SecurityRegulator fixed-profile checks",
        ),
        evidenceBoundary="software-variation candidate; offline model only",
        success=dict(statusRegister="DR15", statusValue=99, payloadResult=expected_result,
                     returnStatus=0),
        authority=dict(mControlHolder="ide.SecurityRegulator",
                       systemMControlGT=0, libraryAdmission=False),
        hardwareChanged=False, physicalOperationsPerformed=False,
        installationAllowed=False, activationAllowed=False,
        exclusions=["Alice/Mallory", "worker scheduling", "automatic library fetch",
                    "cross-Namespace switching", "fault-driven unresolved CALL resumption"],
        regions=sorted(regions, key=lambda r: r["startWord"]),
        memory=dict(liveBytes=sum(r["bytes"] for r in regions
                                 if "(absent;" not in r["name"]),
                    lazyReservedBytes=len(payload),
                    unallocatedBytes=IMAGE_BYTES - sum(r["bytes"] for r in regions)),
        sources=authored,
    )


def write_bundle(output, *, build_candidate=build):
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output directory; existing candidates are immutable")
    raw, payload, report = build_candidate()
    report = dict(report)  # Do not consume a caller's in-memory source evidence.
    output.mkdir(parents=True, exist_ok=False)
    (output / "image.bin").write_bytes(raw)
    (output / "test.Installed.le.bin").write_bytes(payload)
    packet = direct_frame(
        namespace=int(report["namespaceIdentity"], 16), slot=5,
        session=9, request=4, ticket=1, payload=payload)
    (output / "test.Installed.drx1").write_bytes(packet)
    report["deliveryPacketSha256"] = sha(packet)
    sources = report.pop("sources")
    for name, source in sources.items():
        (output / f"{name}.cloomc").write_text(source)
    report["sourceHashes"] = {name: sha(text.encode()) for name, text in sources.items()}
    (output / "candidate.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def write_review(output, evidence):
    """Publish a self-contained review/download page after exact local checks.

    Evidence is a human-readable run record, not a new admission or approval
    system. The candidate's installation/activation flags remain false.
    """
    output = Path(output)
    report = json.loads((output / "candidate.json").read_text())
    image = (output / "image.bin").read_bytes()
    payload = (output / "test.Installed.le.bin").read_bytes()
    packet = (output / "test.Installed.drx1").read_bytes()
    if (sha(image) != report["artifactSha256"] or sha(payload) != report["payloadSha256"]
            or sha(packet) != report["deliveryPacketSha256"]):
        raise ValueError("Candidate bytes changed before review")
    metadata = image_metadata(image, system_slot=7, sr_slot=4)
    if metadata["metadata_bytes"].hex() != report["metadataHex"]:
        raise ValueError("Candidate metadata changed before review")
    expected_packet = direct_frame(
        namespace=int(metadata["boot_namespace"], 16), slot=TARGET_SLOT,
        session=9, request=4, ticket=1, payload=payload)
    if packet != expected_packet:
        raise ValueError("Delivery packet does not match the fixed image assignment")
    if set(report["sourceHashes"]) != {"system", "sr", "peer", "payload"}:
        raise ValueError("Candidate source inventory changed before review")
    for name, expected in report["sourceHashes"].items():
        if sha((output / f"{name}.cloomc").read_bytes()) != expected:
            raise ValueError("Candidate source changed before review")
    if evidence.get("artifactSha256") != sha(image):
        raise ValueError("Verification record belongs to another image")
    (output / "verification.json").write_text(json.dumps(evidence, indent=2) + "\n")
    esc = lambda text: html.escape(str(text))
    revision = report.get("payloadRevision", "original")
    title = ("Changed software Lazy Load image"
             if revision == "changed"
             else "First compact Lazy Load image")

    def download(name, raw):
        uri = "data:application/octet-stream;base64," + base64.b64encode(raw).decode()
        return f'<a download="{esc(name)}" href="{uri}">Download {esc(name)}</a>'

    links = [
        download("image.bin", image), download("test.Installed.le.bin", payload),
        download("test.Installed.drx1", packet),
        download("candidate.json", (output / "candidate.json").read_bytes()),
        download("verification.json", (output / "verification.json").read_bytes()),
    ]
    rows = "".join(
        f"<tr><td>{esc(r['namespace'])}</td><td>{esc(r['name'])}</td>"
        f"<td>{r['startWord'] * 4:,}</td><td>{r['bytes']:,}</td></tr>"
        for r in report["regions"])
    page = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{esc(title)}</title><style>"
        "body{font:16px system-ui;line-height:1.55;background:#11131a;color:#eee;"
        "max-width:1100px;margin:auto;padding:24px}h1,h2{color:#e6c16d}"
        ".notice{border:1px solid #d2b261;padding:16px}a{display:inline-block;"
        "color:#f2d797;background:#28251c;padding:10px;margin:5px;border-radius:5px}"
        "table{border-collapse:collapse;width:100%}th,td{border:1px solid #555;"
        "text-align:left;padding:8px}code{overflow-wrap:anywhere}li{margin:8px 0}"
        f"</style></head><body><h1>{esc(title)}</h1>"
        "<p class='notice'><b>Separate diagnostic candidate. Not installed.</b> "
        "No FPGA changes, saved-design replacements or physical commands were made. "
        "Physical installation and START require separate authorization.</p>"
        f"<p><b>Image:</b> {len(image):,} bytes (128 KiB full reload envelope). "
        f"<b>Live allocations:</b> {report['memory']['liveBytes']:,} bytes. "
        f"<b>Absent target reservation:</b> {len(payload):,} bytes.</p>"
        f"<p><b>Fixed software revision:</b> {esc(revision)}. "
        "Software-variation evidence only; not automatic library fetching or "
        "fault-driven CALL resumption.</p>"
        f"<p>Image SHA-256: <code>{esc(sha(image))}</code></p>"
        f"<p>Payload SHA-256: <code>{esc(sha(payload))}</code></p>"
        "<h2>Downloads</h2>" + "".join(links) +
        "<h2>What the test does</h2><ol>"
        "<li>Reload a complete V2 image using the existing Genesis framed route.</li>"
        "<li>Hold execution until verified READY; START is a separate operation.</li>"
        "<li>Native test.System arms reception for the initially absent test.Installed LUMP.</li>"
        "<li>The host delivers the exact payload. Native SecurityRegulator checks the "
        "fixed assignment, localizes the C-list and publishes its descriptor.</li>"
        "<li>Native software releases custody, loads normal target E authority, calls "
        f"the target and checks that it returns result {report['success']['payloadResult']} "
        "and success status 0. "
        "The original controller then records completion 99 in DR15.</li></ol>"
        "<p>Two Namespaces have separate allocations and reciprocal references. Only "
        "the primary executes; the peer has a separate idle starter. M-control "
        "authority is held only by SecurityRegulator, not the controller.</p>"
        "<h2>Local verification record</h2><pre style='white-space:pre-wrap'>" +
        esc(json.dumps(evidence, indent=2)) + "</pre>"
        "<h2>Physical test checklist — not executed</h2><ol>"
        "<li>Authorize replacement of volatile RAM on the selected board. This "
        "discards its current software image and execution state; it does not reflash the FPGA.</li>"
        "<li>Select the exact image and its hash above through the Genesis install "
        "operation, with root base 0, SYSTEM slot 7 and SR slot 4. Do not use the "
        "older single-Namespace Load path. Require correlated READY.</li>"
        "<li>Separately authorize START of that exact READY image. Use the returned "
        "current image epoch, never a guessed or frozen epoch.</li>"
        "<li>After native receiver arming, deliver test.Installed.drx1 through the "
        "existing Genesis Lazy action for that epoch. The packet itself is not a "
        "standalone serial command.</li>"
        "<li>Require target execution and native controller completion, not only "
        "a transport acknowledgement. Retain fault evidence and stop if it fails.</li></ol>"
        "<h2>Not demonstrated by this candidate</h2><p>Automatic library fetching, "
        "fault-driven unresolved CALL resumption, worker scheduling, Alice/Mallory "
        "isolation and cross-Namespace switching remain outside this minimal test. "
        "This is newly compiled disposable diagnostic software, not the selected "
        "saved Alice/Mallory application or a general SecurityRegulator release.</p>"
        "<h2>Exact software memory map</h2><table><tr><th>Namespace</th><th>Allocation</th>"
        "<th>Byte address</th><th>Bytes</th></tr>" + rows + "</table></body></html>")
    (output / "review.html").write_text(page)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--payload-revision", choices=("original", "changed"),
                        default="original")
    args = parser.parse_args()
    print(json.dumps(write_bundle(
        args.output, build_candidate=lambda: build(
            payload_revision=args.payload_revision)), indent=2))
