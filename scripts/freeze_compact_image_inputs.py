#!/usr/bin/env python3
"""Freeze exact saved image inputs using GET only; never bind, install or start.

This is an inspection bundle, not an image generator or an admission decision.
It refuses changed inputs and records why an executable image cannot yet be
delivered instead of filling missing authority from another revision.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import html
import json
from pathlib import Path
import re
import struct
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.symbolic_binding import embedded_api

DESIGNS = (
    ("Boot.Services", "37c6f22c3540415885135de72f3a9ba1"),
    ("AliceMallory.Application", "4f5a2e9f240c40908c902ca3ab79fbb7"),
)


def digest(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def get_json(url):
    request = urllib.request.Request(url, method="GET",
                                    headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            message = json.loads(body).get("error", f"HTTP {exc.code}")
        except (ValueError, AttributeError):
            message = f"HTTP {exc.code}"
        raise ValueError(message) from exc


def checked_document(response):
    document = response.get("document")
    if (response.get("ok") is not True or response.get("persisted") is not True
            or not isinstance(document, dict)
            or response.get("fingerprint") != digest(document)):
        raise ValueError("Saved Namespace response lacks an exact persisted fingerprint")
    from server.namespace_design_v1 import validate
    validate(document)
    return document


def checked_artifact(row, response):
    selection = row["selection"]
    filename = selection["filename"]
    if (Path(filename).name != filename or not re.fullmatch(
            r"[A-Za-z_][\w.-]*\.lump", filename)):
        raise ValueError("Selected filename is not a regular LUMP locator")
    words = response.get("words")
    if (not isinstance(words, list) or not words
            or any(type(w) is not int or not 0 <= w <= 0xffffffff for w in words)):
        raise ValueError(f"{row['name']}: invalid exact word response")
    raw = struct.pack(f">{len(words)}I", *words)
    actual = hashlib.sha256(raw).hexdigest()
    if (actual != selection["binaryHash"] or response.get("binary_hash") != actual
            or response.get("filename") != filename):
        raise ValueError(f"{row['name']}: exact selected binary identity changed")
    header = words[0]
    size, cw, cc = 1 << (((header >> 23) & 15) + 6), (header >> 10) & 8191, header & 255
    if (header >> 27 != 31 or size != len(words)
            or (header >> 8) & 3 != 0 or 1 + cw + cc > size):
        raise ValueError(f"{row['name']}: malformed executable allocation")
    api = embedded_api(words)
    if api.get("name") != row["name"]:
        raise ValueError(f"{row['name']}: embedded abstraction name differs")
    contract = api.get("symbolic_binding") or {}
    dependencies = [
        {"name": dep.get("name") or dep.get("N"), "rights": dep.get("rights", []),
         "self": dep.get("symbolic_self") is True,
         "relocationRow": dep.get("relocation_row")}
        for dep in contract.get("dependencies", [])
    ]
    return raw, dict(name=row["name"], slot=row["slot"], policy=row["policy"],
                     boot=bool(row.get("boot")), selection=selection,
                     bytes=len(raw), codeWords=cw, clistWords=cc,
                     dependencies=dependencies,
                     methods=api.get("methods", []),
                     calls=contract.get("calls", []),
                     symbolicContractPresent=bool(contract),
                     serverReportedTrusted=response.get("trusted") is True,
                     admissionVerified=False)


def inspect_snapshot(members):
    blockers = []
    for member in members:
        document = member["document"]
        names = {r["name"] for r in document["rows"]}
        for artifact in member["artifacts"]:
            missing = [d["name"] for d in artifact["dependencies"]
                       if not d["self"] and d["name"] not in names]
            artifact["unassignedDeclaredNames"] = missing
            if artifact["boot"] and missing:
                blockers.append(dict(
                    kind="startup-dependencies", namespace=member["name"],
                    message=f"{artifact['name']} declares unassigned names: {', '.join(missing)}. "
                            "Exact call-site execution must determine the first used dependency."))
            # This is exact static evidence, not a claim of native execution.
            # If the method begins at an unresolved named CALL, there is no
            # earlier method-body instruction that could supply its target.
            entries = [m for m in artifact["methods"] if m.get("index") == 0]
            for entry in entries if artifact["boot"] else []:
                for call in artifact["calls"]:
                    if call.get("word_offset") != entry.get("branchOffset"):
                        continue
                    dependency = next((d for d in artifact["dependencies"]
                                       if d["relocationRow"] == call.get("row")), {})
                    if dependency.get("name") in missing:
                        blockers.append(dict(
                            kind="entry-call-unassigned", namespace=member["name"],
                            message=f"{artifact['name']}.{entry['name']} begins with "
                                    f"{call.get('full_name')}, whose target is unassigned. "
                                    "No replacement service or binding was invented."))
        for row in document["rows"]:
            if row["kind"] == "thread":
                # A dormant allocation is legal, not itself a preparation failure.
                member.setdefault("threads", []).append(dict(
                    name=row["name"], slot=row["slot"],
                    state="boot-entry" if row["slot"] == 2 else
                          "explicit-startup" if row.get("preparedThread") else "dormant",
                    preparedThread=row.get("preparedThread")))
        if member.get("bindingError"):
            blockers.append(dict(kind="saved-binding", namespace=member["name"],
                                 message=member["bindingError"]))
    return blockers


def freeze(origin, output, fetch=get_json):
    parsed = urllib.parse.urlsplit(origin)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("Source must be an HTTPS origin without credentials")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("Source must be an origin, not a path or query")
    origin = origin.rstrip("/")
    output = Path(output)
    # Refuse clobbering an earlier snapshot or following a linked destination.
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists; choose a fresh snapshot directory")
    members = []
    tasks = []
    for name, ident in DESIGNS:
        query = urllib.parse.urlencode(dict(profile="ascending", design=ident))
        url = origin + "/api/namespace/design-v1?" + query
        document = checked_document(fetch(url))
        member = dict(name=name, designId=ident, sourceUrl=url,
                      fingerprint=digest(document), document=document, artifacts=[])
        try:
            preview = fetch(url + "&binding_preview=1")
            if checked_document(preview) != document:
                raise ValueError("Saved pair changed during binding inspection")
            member["bindingReport"] = preview.get("bindingReport")
        except ValueError as exc:
            member["bindingError"] = str(exc)
        members.append(member)
        for row in document["rows"]:
            if row["kind"] != "lump":
                continue
            if not row.get("selection"):
                raise ValueError(f"{name}: {row['name']} has no exact selected artifact")
            selected = row["selection"]
            url = (origin + "/api/lump/" + urllib.parse.quote(selected["token"], safe="") +
                   "/words?" + urllib.parse.urlencode(dict(exact_filename=selected["filename"])))
            tasks.append((member, row, url))

    def load(task):
        member, row, url = task
        raw, facts = checked_artifact(row, fetch(url))
        return member, row, raw, facts

    with ThreadPoolExecutor(max_workers=4) as pool:
        loaded = list(pool.map(load, tasks))
    # A failed bind does not save browser drafts. Capture only server-saved state.
    for member in members:
        if checked_document(fetch(member["sourceUrl"])) != member["document"]:
            raise ValueError("Saved Namespace changed during capture; no snapshot emitted")
    for member, row, _raw, facts in loaded:
        member["artifacts"].append(facts)
    blockers = inspect_snapshot(members)
    report = dict(
        format="church.compact-image-input-inspection/v1",
        status="blocked-before-image-generation", imageGenerated=False,
        installationAllowed=False, activationAllowed=False, hardwareChanged=False,
        snapshotIdentity=digest([dict(id=m["designId"], fingerprint=m["fingerprint"])
                                 for m in members]),
        namespaces=members, blockers=blockers,
        reloadContract=dict(protocol="genesis-framed-v1", imageBytes=131072,
                            imageFormat="Namespace Header V2, tail-anchored table",
                            designFormat=members[0]["document"]["format"],
                            compatibleAsSerialized=False,
                            explanation="Saved ascending designs are not serialized V2 images. "
                            "A software image-generation handoff is required; no FPGA change is proposed."),
        nextAction="Review startup software and exact bindings before generating a reloadable image.",
    )
    output.mkdir(parents=True, exist_ok=False)
    for member, row, raw, _facts in loaded:
        folder = output / member["designId"]
        folder.mkdir(exist_ok=True)
        (folder / row["selection"]["filename"]).write_bytes(raw)
    for member in members:
        (output / member["designId"] / "design.json").write_text(
            json.dumps(member["document"], indent=2) + "\n")
    (output / "inspection.json").write_text(json.dumps(report, indent=2) + "\n")
    (output / "review.html").write_text(render_report(report))
    return report


def render_report(report):
    esc = lambda value: html.escape(str(value))
    sections = []
    for ns in report["namespaces"]:
        rows = "".join(
            f"<tr><td>{esc(a['slot'])}</td><td>{esc(a['name'])}</td>"
            f"<td>{esc(a['policy'])}{' · startup' if a['boot'] else ''}</td>"
            f"<td>{esc(a['selection']['revision'])}</td><td>{esc(a['bytes'])}</td>"
            f"<td>{esc(', '.join(a['unassignedDeclaredNames']) or 'None found')}</td></tr>"
            for a in ns["artifacts"])
        threads = ", ".join(f"{t['name']}: {t['state']}" for t in ns.get("threads", []))
        sections.append(f"<h2>{esc(ns['name'])}</h2><p>{esc(threads)}</p>"
                        "<table><tr><th>Slot</th><th>LUMP</th><th>Policy</th>"
                        "<th>Revision</th><th>Saved bytes</th><th>Unassigned declarations</th></tr>"
                        f"{rows}</table><p>Saved fingerprint: <code>{esc(ns['fingerprint'])}</code></p>")
    issues = "".join(f"<li><b>{esc(b['namespace'])}:</b> {esc(b['message'])}</li>"
                     for b in report["blockers"])
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>First compact image — input review</title><style>"
            "body{font:16px system-ui;background:#12131a;color:#eee;margin:32px;max-width:1200px}"
            "h1,h2{color:#e6c16d}table{border-collapse:collapse;width:100%;font-size:14px}"
            "td,th{border:1px solid #555;padding:8px;text-align:left}code{overflow-wrap:anywhere}"
            "li{margin:12px 0}.status{padding:16px;border:2px solid #e6c16d}</style>"
            "<h1>First compact image: frozen input review</h1>"
            "<p class='status'><b>Blocked before image generation.</b> This is an inspection "
            "bundle, not an executable image. No FPGA, saved design or board state was changed.</p>"
            f"<p>Snapshot: <code>{esc(report['snapshotIdentity'])}</code></p>"
            "<h2>Blocking findings</h2><ul>" + issues + "</ul>" + "".join(sections) +
            "<h2>Existing reload route</h2><p>Genesis framed reload expects exactly 128 KiB "
            "with Namespace Header V2 and a tail-anchored table. The saved designs use ascending "
            "tables. These formats must not be relabelled as interchangeable. Resolve this in "
            "software; retain the existing FPGA.</p>"
            "<h2>Test checklist after a candidate passes preparation</h2><ol>"
            "<li>Review the exact image hash, both memory allocations, startup bindings and Lazy payload hashes.</li>"
            "<li>With separate physical authorization, install the complete image and require confirmed READY.</li>"
            "<li>Issue a separately authorized START for that exact image.</li>"
            "<li>Observe the named initially absent LUMP requested, received and installed.</li>"
            "<li>Verify original native execution continues; a transfer acknowledgement alone is not success.</li>"
            "</ol><p>Server-reported trust is recorded only as inspection evidence; this tool "
            "does not verify compiler signatures or authorize any artifact.</p></html>")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    report = freeze(args.origin, args.output)
    print(json.dumps({k: report[k] for k in (
        "status", "snapshotIdentity", "imageGenerated", "blockers")}, indent=2))
    return 2  # No executable image has passed preparation.


if __name__ == "__main__":
    raise SystemExit(main())
