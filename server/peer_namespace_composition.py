"""Private, exact two-design bindings. Never activates or uses live Namespace state."""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile

from server.binding_cleanup import serialized
from server.namespace_design_v1 import digest

FORMAT = "church.peer-namespace-composition/v1"


def has_peers(document):
    return any(r["kind"] == "namespace-reference" for r in document["rows"])


def _regular(path):
    path = Path(path)
    if (path.is_symlink() or not path.is_file() or path.resolve() != path.absolute()
            or path.stat().st_nlink != 1):
        raise ValueError(f"Missing or linked composition input: {path.name}. Reload and Bind again.")
    return path.read_bytes()


def _identity(store):
    from server.namespace_design_copies import copies_root
    root = copies_root(store.legacy_path)
    if store.path.parent.parent == root:
        return dict(profile="phase1" if store.phase1 else "ascending",
                    designId=store.path.parent.name)
    return dict(profile="phase1" if store.phase1 else "ascending", designId="")


def receipt_is_current(record, directory):
    """Check saved identities without rebinding or changing either design.

    Called with the binding lock held. Missing/changed designs retire a receipt;
    unreadable or invalid surviving inputs abort cleanup conservatively.
    """
    from server.namespace_design_copies import resolve_store
    directory = Path(directory)
    members = record["context"]["namespaces"]
    stores = []
    for ns in members:
        identity = ns["identity"]
        design_path = directory / "design-drafts" / (
            "phase1.json" if identity["profile"] == "phase1" else "ascending-v1.json")
        if identity["designId"]:
            design_path = directory / "design-drafts" / "copies" / identity["designId"] / "design.json"
        if not os.path.lexists(design_path):
            return False
        store = resolve_store(identity["profile"], identity["designId"],
                              directory, directory / "ns-state.json")
        if not os.path.lexists(store.path):
            return False
        document = json.loads(_regular(store.path))
        if digest(document) != ns["fingerprint"]:
            return False
        stores.append((store, document))
    # Include artifacts and naming context, not merely the two document hashes.
    return digest(_capture(*stores[0])[0]) == record["key"]


def read_retention_receipt(path):
    """Fail closed on unrecognized receipts before cleanup plans any unlink."""
    path = Path(path)
    if path.stat().st_nlink != 1:
        raise ValueError("Binding cleanup refused a linked peer receipt")
    record = json.loads(_regular(path))
    try:
        context = record["context"]
        members = context["namespaces"]
        valid = (context["format"] == FORMAT and len(members) == 2
                 and record["key"] == path.stem == digest(context)
                 and isinstance(record["reports"], list)
                 and len(record["reports"]) == 2
                 and hashlib.sha256(bytes.fromhex(record["image"])).hexdigest()
                     == record["imageHash"])
        for ns in members:
            valid = valid and ns["fingerprint"] == digest(ns["document"])
            valid = valid and ns["identity"]["profile"] in ("ascending", "phase1")
            valid = valid and isinstance(ns["identity"]["designId"], str)
            valid = valid and (not ns["identity"]["designId"] or
                               re.fullmatch(r"[a-f0-9]{32}", ns["identity"]["designId"]) is not None)
        if not valid:
            raise ValueError("Invalid peer receipt")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Malformed peer receipt; cleanup stopped") from exc
    return record


def _capture(store, document):
    from server.namespace_design_copies import resolve_store
    from server.design_simulation import bindings
    from server.namespace_binding_targets import naming_context
    identity = _identity(store)
    members = [(store, copy.deepcopy(document), identity)]
    targets = {digest(identity): 0}
    for current, doc, _ in members:
        current.validate_profile(doc)
        for row in doc["rows"]:
            if row["kind"] != "namespace-reference":
                continue
            target = resolve_store(row["peer"]["profile"], row["peer"]["designId"],
                                   store.lumps, store.legacy_path)
            if target.path.resolve() == current.path.resolve():
                raise ValueError("Peer Namespace reference cannot target its own design.")
            key = digest(row["peer"])
            if key not in targets:
                if len(members) == 2:
                    raise ValueError("Only one pair of Namespaces is supported; a third design was referenced.")
                raw = _regular(target.path)
                target_doc = target.validate_profile(json.loads(raw))
                targets[key] = len(members)
                members.append((target, target_doc, row["peer"]))
    if len(members) != 2:
        raise ValueError("Select one saved peer Namespace before binding a composition.")
    context = dict(format=FORMAT, naming=naming_context(), namespaces=[])
    cursor = 0
    for member, doc, ident in members:
        for row in doc["rows"]:
            if row["kind"] == "mmio" and (
                    type(row["address"]) is not int or
                    not (0x40000000 <= row["address"] <= 0x7fffffff or
                         row["address"] == 0xffffff1c)):
                raise ValueError(f"NS[{row['slot']}]: MMIO address is not in the candidate hardware device range.")
        evidence = bindings(doc, store.lumps)
        context["namespaces"].append(dict(
            identity=ident, fingerprint=digest(doc), document=doc,
            baseWord=cursor, capacityWords=doc["capacityWords"],
            artifactBindings=evidence))
        cursor += doc["capacityWords"]
    # Each saved design declares its complete allocation; do not silently shrink
    # these allocations to the display's known-used-size estimate.
    context["capacityWords"] = cursor
    return context, members, targets


def _leaves(ns, context, targets):
    from server.namespace_binding_targets import non_lump_rows
    doc = copy.deepcopy(ns["document"])
    doc["rows"] = [r for r in doc["rows"] if r["kind"] != "namespace-reference"]
    rows = non_lump_rows(doc)
    for row in rows:
        row["compositionIdentity"] = digest(context)
        row["namespaceIdentity"] = ns["identity"]
    for row in ns["document"]["rows"]:
        if row["kind"] == "namespace-reference":
            target = context["namespaces"][targets[digest(row["peer"])]]
            rows.append(dict(slot=row["slot"], name=row["name"], seq=row["sequence"],
                type="Namespace", rights=[], address=target["baseWord"],
                limit=target["document"]["slotCount"] * 4 - 1,
                peer=target["identity"], peerFingerprint=target["fingerprint"],
                compositionIdentity=digest(context), namespaceIdentity=ns["identity"]))
    return rows


def _assemble(context, reports, directory, targets):
    from server.design_simulation import stage, configuration
    from server.boot_image import pack_ns_word1, integrity32
    memory = [0] * context["capacityWords"]
    for index, ns in enumerate(context["namespaces"]):
        doc = copy.deepcopy(ns["document"])
        bodies = {}
        items = {r["slot"]: r for r in reports[index]["lists"]}
        for row in doc["rows"]:
            if row["kind"] != "lump" or row["policy"] != "Resident":
                continue
            item = items.get(row["slot"], {})
            if item.get("status") not in ("bound", "unresolved") or not item.get("boundWords"):
                raise ValueError(f"Namespace {index + 1} NS[{row['slot']}] {row['name']}: "
                                 f"{item.get('reason', 'Resident binding unavailable')}. Nothing prepared.")
            bodies[row["slot"]] = struct.pack(f">{len(item['boundWords'])}I", *item["boundWords"])
        boot = next(r for r in doc["rows"] if r.get("boot"))
        if boot["slot"] not in bodies:
            raise ValueError(f"Namespace {index + 1}: select a resident boot LUMP before Prepare.")
        doc["rows"] = [r for r in doc["rows"] if r["kind"] != "namespace-reference"]
        self_row = next(r for r in doc["rows"] if r["slot"] == 1)
        self_sequence = self_row["sequence"]
        self_row["sequence"] = 0  # Existing local codec's reset contract; restore below.
        raw, staged, _ = stage(configuration(doc), doc, directory, boot["slot"],
                               saved_bound_bodies=bodies)
        words = list(struct.unpack(f"<{len(raw)//4}I", raw))
        base = ns["baseWord"]
        words[1] = base * 4  # SWITCH checks byte-addressed metadata base.
        definitions = {r["slot"]: r for r in doc["rows"]}
        for row in staged:
            definition = definitions[row["slot"]]
            if row.get("unresolved"):
                if definition["policy"] != "Lazy":
                    raise ValueError(f"Namespace {index + 1} NS[{row['slot']}]: resident object is unprepared.")
                continue
            offset = row["slot"] * 4
            if definition["kind"] != "mmio":
                words[offset] += base  # Resident descriptor locations are words.
            if row["slot"] == 1:
                words[offset + 1] = pack_ns_word1(doc["slotCount"] * 4 - 1, gt_seq=self_sequence)
            words[offset + 2] = integrity32(words[offset], words[offset + 1])
        for row in ns["document"]["rows"]:
            if row["kind"] != "namespace-reference":
                continue
            target = context["namespaces"][targets[digest(row["peer"])]]
            location, limit = target["baseWord"], target["document"]["slotCount"] * 4 - 1
            authority = pack_ns_word1(limit, gt_seq=row["sequence"])
            offset = row["slot"] * 4
            words[offset:offset + 4] = [location, authority, integrity32(location, authority), 0]
            words[2] += 1
        memory[base:base + len(words)] = words
    raw = struct.pack(f"<{len(memory)}I", *memory)
    validate_composition(raw, context)
    return raw, image_regions(raw, context)


def image_regions(raw, context):
    """Map from exact bytes, including absent Lazy rows, never persisted labels alone."""
    words = struct.unpack(f"<{len(raw)//4}I", raw)
    regions = []
    for index, ns in enumerate(context["namespaces"]):
        for row in ns["document"]["rows"]:
            offset = ns["baseWord"] + row["slot"] * 4
            location, authority, seal, cache = words[offset:offset + 4]
            present = any((location, authority, seal, cache))
            kind = row["kind"]
            allocated = present and kind not in ("mmio", "namespace-reference")
            regions.append(dict(namespaceIndex=index, namespaceIdentity=ns["identity"],
                slot=row["slot"], name=row["name"], kind=kind,
                type={"lump": "Inform", "thread": "Thread", "mmio": "Data",
                      "namespace": "Namespace", "namespace-reference": "Namespace"}[kind],
                policy=row["policy"], sequence=row["sequence"],
                byteAddress=(location if kind == "mmio" else location * 4) if present else None,
                byteLength=((authority & 0x1fffff) + 1) * 4 if allocated else 0,
                resident=allocated,
                **({"targetTableWords": (authority & 0x1fffff) + 1} if kind == "namespace-reference" else {})))
    return regions


def validate_composition(raw, context):
    """Decode each table independently; reuse the codec on de-relocated regions."""
    from server.namespace_ascending_image import validate_image, FORMAT as LOCAL_FORMAT
    from server.boot_image import pack_ns_word1, integrity32
    if len(raw) != context["capacityWords"] * 4:
        raise ValueError("Composed image capacity mismatch.")
    memory = list(struct.unpack(f"<{len(raw)//4}I", raw))
    cursor = 0
    targets = {digest(n["identity"]): n for n in context["namespaces"]}
    for ns in context["namespaces"]:
        base, size, doc = ns["baseWord"], ns["capacityWords"], ns["document"]
        if base != cursor or size != doc["capacityWords"]:
            raise ValueError("Composed Namespace allocations overlap or have invalid bounds.")
        cursor += size
        words = memory[base:base + size]
        if words[1] != base * 4:
            raise ValueError("Peer metadata base differs from its physical address.")
        words[1] = 0
        for row in doc["rows"]:
            offset = row["slot"] * 4
            location, authority, seal, cache = words[offset:offset + 4]
            if not any((location, authority, seal, cache)):
                if row["policy"] != "Lazy":
                    raise ValueError("A required composition descriptor is absent.")
                continue
            if seal != integrity32(location, authority):
                raise ValueError("Composition descriptor integrity mismatch.")
            if (authority >> 21) & 511 != row["sequence"]:
                raise ValueError("Composition descriptor generation mismatch.")
            if row["kind"] == "namespace-reference":
                target = targets[digest(row["peer"])]
                expected = pack_ns_word1(target["document"]["slotCount"] * 4 - 1,
                                         gt_seq=row["sequence"])
                if (location, authority, cache) != (target["baseWord"], expected, 0):
                    raise ValueError("Peer descriptor does not describe the exact target table.")
                words[offset:offset + 4] = [0] * 4
                words[2] -= 1
                continue
            if row["kind"] != "mmio":
                if not base <= location < base + size:
                    raise ValueError("Local body escapes its Namespace allocation.")
                words[offset] -= base
            if row["slot"] == 1:
                words[offset + 1] = pack_ns_word1(doc["slotCount"] * 4 - 1, gt_seq=0)
            words[offset + 2] = integrity32(words[offset], words[offset + 1])
        validate_image(struct.pack(f"<{size}I", *words), image_format=LOCAL_FORMAT)
    if cursor != len(memory):
        raise ValueError("Unowned composition memory.")


@serialized("self")
def composition(self, document, *, bind_now=False, progress=None):
    store = self
    context, members, targets = _capture(store, document)
    key = digest(context)
    path = store.lumps / ".peer-bindings" / (key + ".json")
    if bind_now:
        from server.namespace_binding_report import binding_report
        reports = [binding_report(ns["document"], store.lumps, ns["fingerprint"],
            bind_now=True, progress=progress if i == 0 else None,
            composition_leaves=_leaves(ns, context, targets))
            for i, ns in enumerate(context["namespaces"])]
        raw, regions = _assemble(context, reports, store.lumps, targets)
        record = dict(context=context, key=key, reports=reports, regions=regions,
                      image=raw.hex(), imageHash=hashlib.sha256(raw).hexdigest())
        # Reject concurrent changes before the sole composition commit point.
        for member, doc, _ in members[1:]:
            if digest(member.read_document()) != digest(doc):
                raise ValueError("Peer changed during binding. Bind again; no composition was committed.")
        if _capture(store, document)[0] != context:
            raise ValueError("Composition inputs changed during binding. Bind again.")
        path.parent.mkdir(exist_ok=True)
        if path.parent.is_symlink():
            raise ValueError("Linked composition storage is not allowed.")
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".peer-")
        try:
            with os.fdopen(fd, "w") as out:
                json.dump(record, out)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    else:
        if not path.exists():
            raise ValueError("No binding for this exact Namespace pair. Either design or its artifacts changed; Bind again.")
        record = json.loads(_regular(path))
        if record.get("key") != key or record.get("context") != context:
            raise ValueError("Peer binding identity mismatch. Bind again.")
        raw = bytes.fromhex(record["image"])
        if hashlib.sha256(raw).hexdigest() != record["imageHash"]:
            raise ValueError("Peer binding image integrity failed. Bind again.")
        validate_composition(raw, context)
        if record.get("regions") != image_regions(raw, context):
            raise ValueError("Peer binding memory map differs from its image. Bind again.")
        if _capture(store, document)[0] != context:
            raise ValueError("Peer changed during preparation. Bind again.")
    summary = dict(key=key, capacityWords=context["capacityWords"],
        namespaces=[dict({k: n[k] for k in ("identity", "fingerprint", "baseWord", "capacityWords")},
                         tableWords=n["document"]["slotCount"] * 4)
                    for n in context["namespaces"]], installed=False)
    report = dict(record["reports"][0], composition=summary,
                  peerReports=record["reports"][1:])
    return raw, record, report


def prepare_saved_pair(backend, identifier, document, store=None):
    """Prepare only the previously bound pair; do not invoke latest compilation."""
    from server.namespace_design_v1 import DesignStore, PHASE1_FORMAT
    root = Path(backend.NS_STATE_PATH).parent
    candidates = [root / "design-drafts" / "ascending-v1.json",
                  root / "design-drafts" / "phase1.json"]
    candidates.extend((root / "design-drafts" / "copies").glob("*/design.json"))
    matches = [p for p in ([store.path] if store else candidates) if p.is_file() and
               "design:" + hashlib.sha256(_regular(p)).hexdigest() == identifier]
    if len(matches) != 1:
        raise ValueError("Saved pair root is missing or ambiguous. Open the exact named design again.")
    store = DesignStore(matches[0], root, backend.NS_STATE_PATH,
                        phase1=document["format"] == PHASE1_FORMAT)
    raw, record, report = composition(store, document)
    if digest(store.read_document()) != digest(document):
        raise ValueError("Root design changed during preparation. Reload and Bind again.")
    # No UART profile is assigned: the existing installer is a different,
    # single-Namespace 64 KiB contract. This task does not extend Load.
    return raw, dict(ok=True, queued=False, profile=None, preparation_only=True,
        image_format=FORMAT, artifact_sha256=record["imageHash"], size=len(raw),
        artifact_identity=FORMAT + ":" + record["imageHash"],
        namespace_revision_id=identifier, namespace_fingerprint=digest(document),
        composition=report["composition"], hardware_certified=False,
        bindings_changed=False, saved_namespace_changed=False,
        source_kind="bound-peer-composition", freshness_policy="exact-bound-pair",
        transfer_blocker="Two-Namespace image prepared only. The current single-Namespace UART installer cannot load this format.",
        memory_map=dict(artifact_sha256=record["imageHash"], namespace_revision_id=identifier,
                        size=len(raw), address_unit="byte", regions=record["regions"]),
        layout_rows=record["regions"], trace_rows={})
