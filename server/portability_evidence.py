"""Read-only byte comparisons and append-only review receipts, without app imports."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import uuid
from datetime import datetime, timezone

from server import named_diagnostic_namespaces as diagnostic
from server.lump_file import unpack_lump


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sections(words):
    """Partition exact words; absent metadata is not inferred from a sidecar."""
    size = len(words)
    header = words[0]
    cw, cc = (header >> 10) & 8191, header & 255
    if cw + 1 > size - cc:
        raise ValueError("Instruction/C-list extents overlap")
    start, end = cw + 1, size - cc
    api_end = source_end = start
    api = source = None
    if start < end and words[start] >> 24 == 0xAB:
        marker = words[start]
        flags, length = (marker >> 16) & 255, marker & 65535
        if flags not in (0, 1, 3, 5, 7) or not length:
            raise ValueError("Unsupported embedded API frame")
        api_end = start + 1 + (length + 3) // 4
        if api_end > end:
            raise ValueError("Embedded API frame exceeds allocation")
        api = struct.pack(f">{api_end-start-1}I", *words[start+1:api_end])[:length].decode("utf-8")
        json.loads(api)
        source_end = api_end
        if flags & 1:
            if api_end >= end:
                raise ValueError("Missing embedded source length")
            length = words[api_end]
            source_end = api_end + 1 + (length + 3) // 4
            if source_end > end:
                raise ValueError("Embedded source exceeds allocation")
            # Retain encoded source bytes too; do not mistake a companion for embedded data.
            source = dict(encoding="raw-deflate" if flags & 4 else "utf-8", bytes=length)
    spans = dict(header=(0, 1), instructions=(1, cw+1), embeddedAPI=(start, api_end),
                 embeddedSource=(api_end, source_end), padding=(source_end, end),
                 clist=(end, size))
    return dict(header=dict(raw=header, allocationWords=1 << (((header >> 23) & 15)+6),
                            instructionWords=cw, clistWords=cc, type=(header >> 8) & 3),
                embeddedAPI=api, embeddedSource=source,
                sections={key: dict(start=a, words=words[a:b]) for key, (a, b) in spans.items()})


def candidates(directory, name):
    manifest = Path(directory) / "manifest.json"
    if not manifest.exists():
        return []
    rows = json.loads(manifest.read_text())
    return [dict(filename=r["filename"], revision=r.get("lump_version"), token=r.get("token"))
            for r in rows if r.get("abstraction") == name and not r.get("archived")]


def candidate_bytes(directory, filename):
    if not isinstance(filename, str) or not re.fullmatch(r"[^/\\]+\.lump", filename) or ".." in filename:
        raise ValueError("Select an exact candidate filename")
    root = Path(directory).resolve()
    path = (root / filename).resolve()
    if path.parent != root:
        raise ValueError("Candidate must be in the saved library")
    return unpack_lump(path.read_bytes())


def compare(directory, namespace, slot, filename=None, expected_hash=None):
    reference = diagnostic.slot_artifact(namespace, slot)
    options = candidates(directory, reference["abstraction"])
    report = dict(format="church.portability-review/v1", namespace=namespace,
                  namespaceName=reference["namespaceName"], slot=slot,
                  assignment=reference["abstraction"], candidateOptions=options,
                  reference=dict(filename=reference["filename"], sha256=reference["binary_hash"],
                                 imageSha256=reference["imageSha256"], provenance=reference["provenance"],
                                 words=reference["words"], byteOrder="little-endian image words"),
                  candidate=None, comparisons=[], allowedChanges=[],
                  results=[], untestedClaims=[
                      "Destination binding", "Generated trial image", "Live RAM contents",
                      "Board execution", "Portable transfer and Lazy execution"],
                  representations=[
                      dict(name="Namespace assignment", state="match",
                           reason="Exact retained descriptor and diagnostic label; independent of library revision."),
                      dict(name="Portable artifact contract", state="not tested",
                           reason="Matching instruction words do not establish symbolic relocations or portability."),
                      dict(name="Bound candidate bytes", state="unavailable",
                           reason="No destination derivative supplied; inspection does not bind."),
                      dict(name="Generated trial image", state="not tested",
                           reason="No trial image was generated."),
                      dict(name="Live RAM / board observation", state="unavailable",
                           reason="Historical image only; no board readback or physical operation.")])
    if not filename:
        return report
    matches = [item for item in options if item["filename"] == filename]
    if len(matches) != 1:
        raise ValueError("Candidate is not a unique saved revision of this assigned abstraction")
    raw = candidate_bytes(directory, filename)
    actual = digest(raw)
    if expected_hash and expected_hash != actual:
        raise ValueError("Candidate bytes changed; reopen the comparison. No review was retained.")
    words = list(struct.unpack(f">{len(raw)//4}I", raw))
    report["candidate"] = dict(**matches[0], sha256=actual, words=words,
                               byteOrder="big-endian saved LUMP words",
                               provenance="Exact decoded saved library bytes; not assigned, bound or executed by this review.")
    for key in ("reference", "candidate"):
        item = report[key]
        try:
            item["layout"] = sections(item["words"])
        except (ValueError, UnicodeError) as error:
            item["layoutError"] = str(error)
    report["comparisons"].append(dict(name="allocation", state="match" if len(reference["words"]) == len(words) else "differ",
                                     referenceWords=len(reference["words"]), candidateWords=len(words)))
    for name in ("header", "instructions", "embeddedAPI", "embeddedSource", "clist", "padding"):
        layouts = [report[key].get("layout") for key in ("reference", "candidate")]
        if not all(layouts):
            report["comparisons"].append(dict(name=name, state="unavailable", reason="Cannot partition malformed bytes; full words retained."))
            continue
        a, b = [layout["sections"][name] for layout in layouts]
        av, bv = a["words"], b["words"]
        differences = [dict(index=i, referenceWord=a["start"]+i if i < len(av) else None,
                            candidateWord=b["start"]+i if i < len(bv) else None,
                            reference=av[i] if i < len(av) else None,
                            candidate=bv[i] if i < len(bv) else None)
                       for i in range(max(len(av), len(bv)))
                       if i >= len(av) or i >= len(bv) or av[i] != bv[i]]
        report["comparisons"].append(dict(name=name, state="match" if av == bv else "differ",
                                         referenceWords=len(av), candidateWords=len(bv),
                                         matchingWords=sum(x == y for x, y in zip(av, bv)),
                                         differences=differences))
    return report


def review_root(state_path):
    return Path(state_path).parent / "portability-reviews"


def requester_trial(namespace, slot):
    """Read retained offline evidence; never compile, bind or prepare on GET."""
    if namespace != diagnostic.identifier(0) or slot != 10:
        return None
    path = Path(__file__).parent / "namespace-inspections" / "requester-portable-trial.json"
    if not path.exists():
        return None
    result = json.loads(path.read_text())
    if (result.get("format") != "church.requester-portable-trial/v1"
            or result.get("frozenReferenceImage") != diagnostic.IMAGE_HASH
            or result.get("namespace") != namespace or result.get("slot") != slot):
        raise ValueError("Offline trial evidence has a different reference")
    for side, order in (("reference", "<"), ("candidate", ">")):
        item = result[side]
        raw = struct.pack(f"{order}{len(item['words'])}I", *item["words"])
        if digest(raw) != item["sha256"]:
            raise ValueError("Offline trial artifact integrity failed")
    bound = result.get("binding", {})
    if bound.get("boundWords"):
        words = bound["boundWords"]
        if digest(struct.pack(f">{len(words)}I", *words)) != bound["derivativeHash"]:
            raise ValueError("Offline trial derivative integrity failed")
    return result


def retain(directory, state_path, namespace, slot, payload):
    report = compare(directory, namespace, slot, payload.get("filename"), payload.get("sha256"))
    if not report["candidate"] or payload.get("sha256") != report["candidate"]["sha256"]:
        raise ValueError("Exact reviewed candidate SHA-256 is required")
    for key in ("allowedChanges", "results", "untestedClaims"):
        values = payload.get(key, report[key])
        if not isinstance(values, list) or len(values) > 50 or any(
                not isinstance(v, str) or len(v) > 2000 for v in values):
            raise ValueError("Review notes must be lists of bounded text")
        # Notes are explicitly human statements, never machine or board evidence.
        report[key] = list(dict.fromkeys(report[key] + values))
    report["notesProvenance"] = "Reviewer statements only; not independently tested."
    report["recordedAt"] = datetime.now(timezone.utc).isoformat()
    report["id"] = uuid.uuid4().hex
    folder = review_root(state_path)
    folder.mkdir(parents=True, exist_ok=True)
    # Publish a complete file atomically; no API can replace an existing receipt.
    raw = json.dumps(report, sort_keys=True, indent=2).encode()
    temporary = folder / (report["id"] + ".tmp")
    target = folder / (report["id"] + ".json")
    try:
        with temporary.open("xb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return report


def reviews(state_path, namespace, slot):
    records = []
    for path in review_root(state_path).glob("*.json"):
        if re.fullmatch(r"[a-f0-9]{32}", path.stem):
            record = json.loads(path.read_text())
            if record["namespace"] == namespace and record["slot"] == slot:
                records.append(record)
    return sorted(records, key=lambda r: r["recordedAt"], reverse=True)


def register(app, backend):
    from flask import jsonify, request

    @app.get("/api/portability/heap-counter")
    def heap_counter_packaging():
        try:
            from server.heap_counter_review import retained
            response = jsonify(ok=True, evidence=retained())
        except (OSError, ValueError, KeyError, TypeError, struct.error) as error:
            response = jsonify(ok=False, error=str(error), dataChanged=False)
            response.status_code = 409
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.route("/api/namespace/diagnostic/<identifier>/slot/<int:slot>/portability", methods=["GET", "POST"])
    def diagnostic_portability(identifier, slot):
        try:
            # Validate the read-only assignment even when listing retained records.
            diagnostic.slot_artifact(identifier, slot)
            if request.method == "POST":
                if not getattr(backend, "_is_ide_design_request", lambda: False)():
                    return jsonify(ok=False, error="Expected a same-origin IDE design request", dataChanged=False), 403
                payload = request.get_json()
                if not isinstance(payload, dict):
                    raise ValueError("Expected exact comparison inputs and review notes")
                result = retain(backend.LUMPS_DIR, backend.NS_STATE_PATH, identifier, slot, payload)
            elif request.args.get("trial") == "1":
                result = requester_trial(identifier, slot)
            elif request.args.get("reviews") == "1":
                result = reviews(backend.NS_STATE_PATH, identifier, slot)
            else:
                result = compare(backend.LUMPS_DIR, identifier, slot, request.args.get("filename"))
            response = jsonify(ok=True, evidence=result)
        except (OSError, ValueError, KeyError, TypeError) as error:
            response = jsonify(ok=False, error=str(error), dataChanged=False)
            response.status_code = 409
        response.headers["Cache-Control"] = "no-store"
        return response
