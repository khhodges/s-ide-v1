"""Read-only, content-addressed inspection of retained private build evidence.

No compiler, live application import, database, queue, or hardware operation is
needed to read a review. Snapshot publication is an offline Python operation;
there is deliberately no HTTP write endpoint.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile

SCHEMA = "church.private-build-review/v1"
ID = re.compile(r"[0-9a-f]{64}")
MAX_JSON = 32 * 1024 * 1024
MAX_IMAGE = 8 * 1024 * 1024


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _read(path, limit=MAX_JSON):
    path = Path(path)
    if (path.is_symlink() or path.absolute() != path.resolve()
            or not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError(f"Missing or linked review evidence: {path.name}. Regenerate the private review.")
    if path.stat().st_size > limit:
        raise ValueError(f"Review evidence exceeds its size limit: {path.name}.")
    return path.read_bytes()


def _json(path):
    value = json.loads(_read(path))
    if not isinstance(value, dict):
        raise ValueError("Review evidence must be a JSON object.")
    return value


def _words(raw, order="<"):
    if not raw or len(raw) % 4:
        raise ValueError("Review binary must contain whole 32-bit words.")
    return list(struct.unpack(f"{order}{len(raw)//4}I", raw))


def root_for(backend):
    explicit = getattr(backend, "PRIVATE_BUILD_REVIEWS_DIR", None)
    return (Path(explicit) if explicit else
            Path(backend.__file__).resolve().parents[1] /
            "generated-artifacts/private-build-reviews")


def _directory(root, identifier):
    if not isinstance(identifier, str) or not ID.fullmatch(identifier):
        raise ValueError("Select a valid retained build review.")
    root = Path(root)
    folder = root / identifier
    if root.absolute() != root.resolve() or folder.is_symlink():
        raise ValueError("Linked review storage is not allowed.")
    return folder


def read_review(root, identifier):
    folder = _directory(root, identifier)
    manifest = _json(folder / "manifest.json")
    raw_json = _read(folder / "review.json")
    raw_image = _read(folder / "image.bin", MAX_IMAGE)
    if (_sha(raw_json) != manifest.get("reviewSha256")
            or _sha(raw_image) != identifier
            or manifest.get("imageSha256") != identifier):
        raise ValueError("Retained review integrity failed. Regenerate the private review; nothing was changed.")
    value = json.loads(raw_json)
    if (value.get("schema") != SCHEMA or value.get("id") != identifier
            or value.get("artifact", {}).get("sha256") != identifier
            or value.get("artifact", {}).get("sizeBytes") != len(raw_image)
            or value.get("imageWords") != _words(raw_image)):
        raise ValueError("Retained review identity differs from its exact image.")
    # A display name is mutable metadata, never part of the frozen evidence or
    # binary identity. Keep the original label available when exporting.
    display_path = folder / "display.json"
    if display_path.exists() or display_path.is_symlink():
        display = _json(display_path)
        name = display.get("name")
        if (not isinstance(name, str) or not name.strip() or len(name) > 120
                or any(ord(c) < 32 for c in name)):
            raise ValueError("Invalid retained review display name.")
        value["originalLabel"] = value["label"]
        value["label"] = name.strip()
    return value


def catalog(root):
    root = Path(root)
    if not root.exists():
        return []
    if root.absolute() != root.resolve():
        raise ValueError("Linked review storage is not allowed.")
    entries = []
    for folder in root.iterdir():
        if not ID.fullmatch(folder.name):
            continue
        record = read_review(root, folder.name)
        entries.append(dict(
            id=record["id"], label=record["label"], createdAt=record["createdAt"],
            imageFormat=record["artifact"]["imageFormat"],
            imageSize=record["artifact"]["sizeBytes"],
            genesisCompatible=record["status"]["genesisCompatible"],
            namespaceNames=[ns["name"] for ns in record["namespaces"]],
            unresolvedReferences=record["bindingSummary"]["unresolvedReferences"]))
    return sorted(entries, key=lambda entry: entry["createdAt"], reverse=True)


def publish_review(root, review, raw_image):
    """Retain a new immutable record; never overwrite an earlier review."""
    root = Path(root)
    identifier = _sha(raw_image)
    destination = _directory(root, identifier)
    if review.get("id") != identifier:
        raise ValueError("Review identity does not match its image.")
    if destination.exists():
        read_review(root, identifier)
        return identifier
    root.mkdir(parents=True, exist_ok=True)
    data = json.dumps(review, ensure_ascii=False, separators=(",", ":")).encode()
    if len(data) > MAX_JSON or len(raw_image) > MAX_IMAGE:
        raise ValueError("Private review exceeds the supported evidence size.")
    temporary = Path(tempfile.mkdtemp(prefix=".review-", dir=root))
    try:
        (temporary / "review.json").write_bytes(data)
        (temporary / "image.bin").write_bytes(raw_image)
        (temporary / "manifest.json").write_text(json.dumps(dict(
            reviewSha256=_sha(data), imageSha256=identifier)))
        temporary.rename(destination)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    read_review(root, identifier)
    return identifier


def create_pair_review(directory, inspect_lump):
    """Project exact retained ascending-pair evidence, not a new preparation."""
    from hardware.integrity32 import integrity32
    from hardware.thread_design import THREAD_STO_OFFSET, thread_layout
    from server.symbolic_binding import embedded_api
    from shared.namespace_header import NAMESPACE_HEADER_V2_TAG

    directory = Path(directory)
    result = _json(directory / "result.json")
    receipt = _json(directory / "private-pair-receipt.json")
    assessment = _json(directory / "current-review.json")
    image = _read(directory / "peer-composition.NOT-GENESIS.bin", MAX_IMAGE)
    identifier = _sha(image)
    words = _words(image)
    if (identifier != result.get("sha256") or identifier != receipt.get("imageHash")
            or image != bytes.fromhex(receipt.get("image", ""))
            or len(image) != result.get("size")):
        raise ValueError("Retained pair evidence has inconsistent image identities.")
    if receipt.get("context", {}).get("format") != "church.peer-namespace-composition/v1":
        raise ValueError("This review exporter requires the explicit ascending pair format.")
    sources = {row["designId"]: row for row in result["source_designs"]}
    namespaces, threads, compilations = [], [], result["compilations"]
    totals = dict(boundReferences=0, unresolvedReferences=0, totalReferences=0,
                  boundLumps=0, unresolvedLumps=0)
    templates = {(0, result["thread_template"]["slot"]): result["thread_template"]}
    templates.update({(1, t["slot"]): t for t in result.get("application_thread_templates", [])})
    members = receipt["context"]["namespaces"]
    if len(members) != len(receipt["reports"]):
        raise ValueError("Retained Namespace and binding-report counts differ.")
    for index, (member, report) in enumerate(zip(members, receipt["reports"])):
        document, base = member["document"], member["baseWord"]
        source = sources[member["identity"]["designId"]]
        if base < 0 or base + document["capacityWords"] > len(words):
            raise ValueError("Retained Namespace exceeds the image.")
        binding_items = {item["slot"]: item for item in report["lists"]}
        slots = []
        for definition in document["rows"]:
            slot, kind = definition["slot"], definition["kind"]
            at = base + slot * 4
            descriptor = words[at:at + 4]
            if len(descriptor) != 4:
                raise ValueError("Retained descriptor exceeds the image.")
            location, authority, seal, token = descriptor
            empty = not any(descriptor)
            limit = authority & 0x1fffff
            mmio = kind == "mmio"
            item = binding_items.get(slot)
            binding, lump = None, None
            if item is not None:
                rows = [dict(
                    index=row["index"], name=row.get("name") or "Unnamed declaration",
                    permissions=row.get("permissions") or "", status=row["status"],
                    previousGT=row.get("previousGT"), newGT=row.get("newGT"),
                    targetSlot=row.get("targetSlot")) for row in item.get("rows", [])]
                for row in rows:
                    totals["totalReferences"] += 1
                    totals["boundReferences" if row["status"] == "bound"
                           else "unresolvedReferences"] += 1
                totals["boundLumps" if item["status"] == "bound" else "unresolvedLumps"] += 1
                binding = dict(status=item["status"], reason=item.get("reason", ""),
                               rows=rows, calls=item.get("calls", []),
                               derivativeHash=item.get("derivativeHash"))
            if kind == "lump":
                selected = definition["selection"]
                filename = selected["filename"]
                if Path(filename).name != filename:
                    raise ValueError("Retained LUMP filename is not local.")
                canonical_raw = _read(directory / filename)
                if _sha(canonical_raw) != selected["binaryHash"]:
                    raise ValueError("Retained canonical LUMP hash differs from its selection.")
                canonical = _words(canonical_raw, ">")
                if item is None or canonical != item.get("sourceWords"):
                    raise ValueError("Retained canonical bytes differ from binding evidence.")
                intrinsic = inspect_lump(canonical_raw) or {}
                runtime = [] if empty else words[location:location + limit + 1]
                if not empty and (location < base or location + limit + 1 > base + document["capacityWords"]):
                    raise ValueError("Retained executable exceeds its Namespace allocation.")
                entry = next((row for row in compilations
                              if row["namespace"] == source["name"] and row["slot"] == slot), None)
                lump = dict(
                    filename=filename, binaryHash=selected["binaryHash"],
                    canonicalWordCount=len(canonical), codeWordCount=(canonical[0] >> 10) & 8191,
                    clistRowCount=canonical[0] & 255,
                    api=intrinsic.get("api_definition") or embedded_api(canonical),
                    embeddedSource=intrinsic.get("source"),
                    sourceNote=("Exact source embedded in the frozen canonical LUMP."
                                if isinstance(intrinsic.get("source"), str) else
                                "No source text embedded in these frozen bytes; source artifact and hash are retained. No newer source was substituted."),
                    compilation=entry, canonicalWords=canonical,
                    boundWords=item.get("boundWords", []), runtimeWords=runtime)
            row = dict(
                slot=slot, name=definition["name"], kind=kind, policy=definition["policy"],
                sequence=definition["sequence"], boot=bool(definition.get("boot")),
                resident=not empty and kind not in ("mmio", "namespace-reference"),
                preparedThread=definition.get("preparedThread"),
                descriptor=dict(
                    words=descriptor, storedWordOffset=at, location=location,
                    byteAddress=None if empty else location if mmio else location * 4,
                    limitWords=limit, sequence=(authority >> 21) & 511,
                    sealValid=not empty and integrity32(location, authority) == seal,
                    empty=empty, cacheToken=token, locationUnit="byte" if mmio else "word"),
                binding=binding, lump=lump)
            slots.append(row)
            if kind == "thread" and not empty:
                body = words[location:location + limit + 1]
                size = 1 << (((body[0] >> 23) & 15) + 6)
                stack = (body[0] >> 10) & 8191
                layout = thread_layout(size, stack)
                if not layout["valid"] or len(body) != size:
                    raise ValueError("Retained Thread geometry differs from its descriptor.")
                caps = body[layout["caps_start"]:layout["caps_start"] + 12]
                sto = body[THREAD_STO_OFFSET] & 0xfff
                if sto + 2 >= len(body):
                    raise ValueError("Retained Thread frame exceeds its body.")
                template = templates.get((index, slot), {})
                sha = _sha(struct.pack(f">{len(body)}I", *body))
                target = next((r["name"] for r in document["rows"] if r["slot"] == caps[0] & 65535), "Unassigned slot")
                threads.append(dict(
                    namespaceIndex=index, namespaceName=source["name"],
                    slot=slot, name=definition["name"], sizeWords=size, stackWords=stack,
                    entryName=template.get("entryName", target), entrySlot=caps[0] & 65535,
                    entryNia=(body[sto + 2] >> 13) & 0x7fff,
                    actorName=template.get("actorName"), actorSlot=template.get("actorSlot"),
                    bodySha256=sha, expectedSha256=template.get("sha256"),
                    exactTemplateMatch=sha == template["sha256"] if template else None,
                    capabilityRegisters=caps,
                    dataRegisters=body[layout["dr_start"]:layout["dr_start"] + 16],
                    protectedStoWord=body[THREAD_STO_OFFSET], resumeFrame=body[sto + 1:sto + 3],
                    rootFrame=body[layout["stack_end"] - 1:layout["stack_end"] + 1],
                    poisonRootPreserved=(body[layout["stack_end"]] >> 13) & 0x7fff == 0x7fff))
        namespaces.append(dict(
            index=index, name=source["name"], identity=member["identity"],
            fingerprint=member["fingerprint"], sourceDesignSha256=source["sha256"],
            baseWord=base, capacityWords=document["capacityWords"],
            tableWords=document["slotCount"] * 4, slotCount=document["slotCount"], slots=slots))
    regression = assessment.get("regression_tests", {})
    selected_lumps = [row for row in compilations if row["kind"] == "lump"]
    exact_selected = all(row.get("origin") == "selected-saved-binary"
                         and row.get("sourceBinaryHash") == row.get("binaryHash")
                         for row in selected_lumps)
    checks = [
        dict(name="Selected saved LUMP binaries", state="passed" if exact_selected else "failed",
             detail=(f"{len(selected_lumps)} selected LUMP binaries were used byte-for-byte as canonical inputs. "
                     "No source recompilation was performed." if exact_selected else
                     "At least one LUMP input was not the exact selected saved binary.")),
        dict(name="Private pair preparation", state="passed", detail="The retained ascending pair passed its own preparation checks; not Genesis admission."),
        dict(name="Capability resolution", state="failed" if totals["unresolvedReferences"] else "passed",
             detail=f"{totals['unresolvedReferences']} unresolved references remain NULL. No grants, objects, or automatic fetch guarantees were invented."),
        dict(name="Genesis V2 format", state="failed", detail=result.get("error", "V2 validation has not passed.")),
        dict(name="Regression tests", state=("not-run" if not regression else
                                            "baseline-failure" if regression.get("failed") else "passed"),
             detail=f"{regression.get('passed', 0)} passed; {regression.get('failed', 0)} failed. {regression.get('existing_failure', '')}"),
        dict(name="Physical execution", state="not-run", detail="No installation, START, or physical-board execution was performed."),
    ]
    review = dict(
        schema=SCHEMA, id=identifier, label="Boot.Services + AliceMallory — private preparation",
        createdAt=datetime.now(timezone.utc).isoformat(),
        status=dict(phase=result["phase"], summary="Ascending pair prepared; not Genesis-loadable",
                    imagePrepared=True, genesisCompatible=False, v2BuildStatus="not-built",
                    installed=False, started=False, physicalExecutionVerified=False),
        artifact=dict(sha256=identifier, sizeBytes=len(image), imageFormat=result["image_format"],
                      byteOrder="little-endian", headerWords=words[:16],
                      genesisError=result.get("error"), expectedGenesisHeaderTag=NAMESPACE_HEADER_V2_TAG),
        preservation=dict(savedInputsUnchanged=result["lump_inputs_unchanged"],
                          liveHierarchyUnchanged=result["live_hierarchy_unchanged"]),
        checks=checks, namespaces=namespaces, threads=threads, compilations=compilations,
        bindingSummary=totals,
        warnings=[
            "Frozen private evidence, not the current live catalog and not installation evidence.",
            "Genesis V2 construction has not been completed; this older layout must not be loaded as a V2 image.",
            "A successful binding operation does not mean every reference resolved. Inspect the NULL/unresolved rows.",
            "The existing Tunnel source requests unsupported RX and unqualified transmission behavior; the UART view only covers TX/STATUS.",
            "Template bytes do not prove that Amoeba executed or initialized a running Thread.",
        ],
        imageWords=words, evidence=dict(
            sourceDesigns=result["source_designs"], uartCorrection=result["uart_correction"],
            systemThreadTemplate=result["thread_template"],
            applicationThreadTemplates=result.get("application_thread_templates", []),
            roleValidation="Boot/SYSTEM/SR Genesis role admission has not been reached.",
            regressionTests=regression, preparationFlags=dict(
                pairPrepared=result.get("pair_prepared", False), genesisReady=result.get("prepared", False))))
    return review, image


def register(app, backend):
    from flask import jsonify

    def response(value, status=200):
        result = jsonify(value)
        result.status_code = status
        result.headers["Cache-Control"] = "no-store"
        return result

    @app.get("/api/development-image/private-reviews")
    def private_review_catalog():
        try:
            return response(dict(ok=True, entries=catalog(root_for(backend))))
        except (OSError, ValueError, KeyError, TypeError, struct.error) as error:
            return response(dict(ok=False, error=str(error), dataChanged=False), 409)

    @app.get("/api/development-image/private-reviews/<identifier>")
    def private_review_detail(identifier):
        try:
            return response(dict(ok=True, **read_review(root_for(backend), identifier)))
        except (OSError, ValueError, KeyError, TypeError, struct.error) as error:
            return response(dict(ok=False, error=str(error), dataChanged=False), 409)
