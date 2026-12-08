"""Editable ascending Namespace design. Never publishes executable image bytes."""
import copy
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import tempfile
from server.binding_cleanup import serialized
from server.boot_image import THREAD_SUPPORTED_BODY_WORDS

FORMAT = "ascending-nst-metadata-slot0-v1"
PHASE1_FORMAT = "phase1-nst-metadata-slot0-v1"

# Approved V1 hardware definition, not a RAM allocation or activation grant.
# Source: docs/reviews/boot-services-artix-device-approval.md, section 2.
ARTIX7_MMIO_V1 = {"address": 0x40000000, "limit": 0x3FF}
PINS = [
    (7, "WukongCallHome", "WukongCallHome.1.7084172e.lump",
     "549aa4138bf722b48c2ff304ec628af0139d70685ea99e66dfb3200ad0055738", 20, "232f0de4"),
    (10, "CapabilityTest", "CapabilityTest.1.1feaf30b.lump",
     "e41b861a87a13066e4a7cb76e5a01d39c62857bfddfffc5e3f2ffdcb12dd8c21", 45, "17fc5571"),
]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_authoring(target, kind):
    """Authoring is design intent, independent of artifact placement/admission.

    A source may be unfinished or not yet created. Never resolve by pet name or
    consult a catalog here, and never add associations while reading saved rows.
    """
    if not isinstance(target, dict):
        raise ValueError("Invalid Namespace authoring target")
    target_kind = target.get("kind")
    if target_kind == "source":
        path = target.get("path")
        if (set(target) != {"kind", "path"} or kind != "lump" or
                not isinstance(path, str) or len(path) > 512 or
                not re.fullmatch(r"simulator/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.cloomc", path)):
            raise ValueError("Authoring source must be a local simulator/*.cloomc path on a LUMP row")
    elif target_kind in ("assigned-artifact", "namespace-table", "entry"):
        if set(target) != {"kind"}:
            raise ValueError("Unexpected Namespace authoring target fields")
        if target_kind == "assigned-artifact" and kind != "lump":
            raise ValueError("Only LUMP rows can target an assigned artifact")
        if target_kind == "namespace-table" and kind not in ("namespace", "lump"):
            raise ValueError("Namespace table target requires a Namespace or LUMP row")
    else:
        raise ValueError("Unknown Namespace authoring target kind")


def seed(legacy):
    rows = [
        dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
        dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident", sequence=0, words=256),
    ]
    for slot, name, filename, binary_hash, revision, token in PINS:
        rows.append(dict(slot=slot, name=name, kind="lump", policy="Resident", sequence=0,
                         selection=dict(filename=filename, binaryHash=binary_hash,
                                        token=token, revision=revision),
                         boot=slot == 10))
    for slot, name in [(11, "Thread.2"), (12, "Thread.3")]:
        rows.append(dict(slot=slot, name=name, kind="thread", policy="Resident", sequence=0, words=256))
    for slot, name, address, limit, seq in [
        (3, "LED_DEV", 0x40000000, 4, 0), (4, "BTN_DEV", 0x40000028, 0, 0),
        (5, "TIMER_DEV", 0x4000002c, 4, 0), (8, "UART_DEV", 0x40000014, 2, 1),
        (13, "M_BIT_DEV", 0xffffff1c, 0, 0),
    ]:
        rows.append(dict(slot=slot, name=name, kind="mmio", policy="Hardware",
                         sequence=seq, address=address, limit=limit))
    # Associations are explicit data in a new design, not a navigation lookup.
    for row in rows:
        row["authoring"] = dict(kind="assigned-artifact" if row["kind"] == "lump"
                               else "namespace-table" if row["kind"] == "namespace" else "entry")
    # Carry existing non-core design membership, never silently discard it.
    names = {r["name"] for r in rows}
    used = {r["slot"] for r in rows}
    for old in legacy.get("abstractions", []):
        # Historical demo membership must not silently reintroduce SelfTest
        # into a newly generated design. Explicit persisted designs are read
        # unchanged; a programmer may still deliberately add this artifact.
        if old["name"] == "SelfTest":
            continue
        if old["name"] in names:
            continue
        slot = old["slot"]
        if slot < 3 or slot in used:
            raise ValueError(f"Saved design member {old['name']} conflicts with new slot {slot}; resolve explicitly")
        selection = copy.deepcopy(old.get("selection"))
        if not selection and old.get("filename") and old.get("binary_hash"):
            selection = dict(filename=old["filename"], binaryHash=old["binary_hash"],
                             token=old.get("token", ""), revision=old.get("lump_version"))
        row = dict(slot=slot, name=old["name"], kind="lump", policy="Lazy",
                   sequence=old.get("seq", 0))
        if selection:
            row["selection"] = selection
        rows.append(row)
        used.add(slot)
        names.add(old["name"])
    return dict(format=FORMAT, capacityWords=16384, slotCount=64,
                outputProfile="api", rows=sorted(rows, key=lambda r: r["slot"]))


def phase1_seed():
    document = seed({})
    document.update(format=PHASE1_FORMAT, slotCount=256)
    for slot, name in [(9, "ide.Mint"), (14, "nstab"), (15, "pkverify"),
                       (16, "ide.Alice"), (17, "ide.Mallory")]:
        document["rows"].append(dict(slot=slot, name=name, kind="lump",
                                     policy="Resident", sequence=0))
    sources = {
        7: "simulator/examples/wukong_callhome.cloomc",
        9: "simulator/cloomc/mint.cloomc",
        10: "simulator/examples/capability_test.cloomc",
        16: "simulator/examples/alice.cloomc",
        17: "simulator/examples/mallory.cloomc",
    }
    for row in document["rows"]:
        if row["slot"] in sources:
            row["authoring"] = dict(kind="source", path=sources[row["slot"]])
        elif row["slot"] == 14:
            row["authoring"] = dict(kind="namespace-table")
    document["rows"].sort(key=lambda row: row["slot"])
    return document


def validate(document):
    if not isinstance(document, dict) or set(document) - {"faultHandlerSlot"} != {
        "format", "capacityWords", "slotCount", "outputProfile", "rows"
    }:
        raise ValueError("Expected a complete Namespace design")
    count = document["slotCount"]
    if (document["format"] not in (FORMAT, PHASE1_FORMAT) or
            document["capacityWords"] != 16384 or document["outputProfile"] != "api" or
            type(count) is not int or
            not 16 <= count <= 4096):
        raise ValueError("Expected 16–4096 slots, 16384 words and API-only output for the selected Namespace format")
    rows = document["rows"]
    if not isinstance(rows, list) or len(rows) > count - 1:
        raise ValueError("Invalid Namespace member count")
    slots, names = set(), set()
    for row in rows:
        if not isinstance(row, dict) or set(row) - {
            "slot", "name", "kind", "policy", "sequence", "selection", "boot",
            "words", "address", "limit", "authoring", "preparedThread", "peer",
            "heapReservations",
        }:
            raise ValueError("Unexpected Namespace row fields")
        slot, name = row.get("slot"), row.get("name")
        if type(slot) is not int or not 1 <= slot < count or slot in slots:
            raise ValueError(f"Choose a unique slot from 1 to {count - 1}; slot 0 is metadata")
        if not isinstance(name, str) or not name.strip() or name != name.strip() or len(name) > 128 or re.search(r"[\x00-\x1f\x7f]", name) or name in names:
            raise ValueError("Each row requires a unique, nonempty pet name")
        slots.add(slot)
        names.add(name)
        if type(row.get("sequence")) is not int or not 0 <= row["sequence"] <= 511:
            raise ValueError("Invalid Namespace generation")
        kind = row.get("kind")
        if kind not in ("namespace", "namespace-reference", "thread", "mmio", "lump"):
            raise ValueError("Invalid member kind")
        if kind == "namespace-reference":
            peer = row.get("peer")
            if (slot < 3 or not isinstance(peer, dict) or
                    set(peer) != {"profile", "designId"} or
                    peer["profile"] not in ("ascending", "phase1") or
                    not isinstance(peer["designId"], str) or
                    not re.fullmatch(r"[a-f0-9]{32}", peer["designId"])):
                raise ValueError("Peer Namespace reference requires a named saved design")
            if any(k in row for k in ("selection", "address", "limit", "words", "preparedThread")):
                raise ValueError("Peer Namespace reference cannot allocate or bind an object")
        elif "peer" in row:
            raise ValueError("Only a peer Namespace reference can name a peer design")
        if "authoring" in row:
            validate_authoring(row["authoring"], kind)
        if row.get("policy") not in ("Resident", "Lazy", "Hardware"):
            raise ValueError("Invalid load policy")
        if kind != "lump" and row["policy"] != ("Hardware" if kind == "mmio" else "Resident"):
            raise ValueError("Architectural objects retain their residency")
        if kind == "thread" and (type(row.get("words")) is not int or
                                 row["words"] not in THREAD_SUPPORTED_BODY_WORDS):
            raise ValueError("Thread allocation must be one of " +
                             ", ".join(map(str, THREAD_SUPPORTED_BODY_WORDS)) + " words")
        if "preparedThread" in row:
            binding = row["preparedThread"]
            if (kind != "thread" or slot == 2 or not isinstance(binding, dict)
                    or "entrySlot" not in binding
                    or set(binding) - {"entrySlot", "actorSlot", "entryNia"}
                    or any(type(binding[k]) is not int for k in binding)):
                raise ValueError("Prepared Thread requires an explicit entry slot and optional actor slot on a non-entry Thread")
            if "entryNia" in binding and not 0 <= binding["entryNia"] < 0x7fff:
                raise ValueError("Prepared Thread entry NIA must be 0–32766")
            if any(not 0 < binding[key] <= 65535
                   for key in ("entrySlot", "actorSlot") if key in binding):
                raise ValueError("Prepared Thread slots must fit the GT index field (1–65535)")
        if kind == "mmio":
            if name == "Artix7":
                for field, expected in ARTIX7_MMIO_V1.items():
                    actual = row.get(field)
                    if actual is not None and (type(actual) is not int or actual != expected):
                        raise ValueError(
                            f"Artix7 hardware definition conflict: {field} must be "
                            f"0x{expected:08X}; the supplied value was not replaced")
                # Old drafts omitted hardware-owned fields. Resolve them from
                # the definition on read/preparation and persist on normal save.
                row.update(ARTIX7_MMIO_V1)
            unresolved = all(k in row and row[k] is None for k in ("address", "limit"))
            if not unresolved and any(type(row.get(k)) is not int or not 0 <= row[k] <= 0xffffffff for k in ("address", "limit")):
                raise ValueError("Invalid MMIO address/limit")
        if kind == "namespace" and slot != 1:
            raise ValueError("Namespace self belongs at slot 1")
        if "boot" in row and (type(row["boot"]) is not bool or row["boot"] and kind != "lump"):
            raise ValueError("Only an executable design member may be the boot target")
        selected = row.get("selection")
        if selected is not None:
            if not isinstance(selected, dict):
                raise ValueError("Invalid saved artifact selection")
            filename = selected.get("filename")
            if filename is not None and (not isinstance(filename, str) or not re.fullmatch(r"[^/\\]+\.lump", filename) or ".." in filename):
                raise ValueError("Selection filename must be a local LUMP basename")
            for field, width in (("binaryHash", 64), ("token", 8)):
                value = selected.get(field)
                if value and (not isinstance(value, str) or not re.fullmatch(rf"[0-9a-fA-F]{{{width}}}", value)):
                    raise ValueError(f"Invalid selection {field}")
    by_slot = {r["slot"]: r for r in rows}
    # Legacy saved metadata: retain its schema for exact document round trips.
    # It does not select runtime fault entry; Boot.Thread retains continuation.
    if "faultHandlerSlot" in document:
        handler_slot = document["faultHandlerSlot"]
        if type(handler_slot) is not int or not 0 < handler_slot <= 65535:
            raise ValueError("Fault handler slot must fit the GT index field (1–65535)")
    # Do not predict whether an authored GT will succeed. Absent entries, target
    # types, residency, and executable bounds are checked by the machine on use.
    if (by_slot.get(1, {}).get("name"), by_slot.get(1, {}).get("kind"),
        by_slot.get(2, {}).get("name"), by_slot.get(2, {}).get("kind"),
        by_slot.get(2, {}).get("sequence")) != ("Boot.NS", "namespace", "Boot.Thread", "thread", 0):
        raise ValueError("Slot 1 must be Namespace self; slot 2 must be entry Thread version 0")
    if sum(bool(r.get("boot")) for r in rows) != 1:
        raise ValueError("Keep exactly one selected boot target")
    _validate_heap_reservations(rows, by_slot)
    return document


def _validate_heap_reservations(rows, by_slot):
    from hardware.thread_design import thread_layout
    reserved_lumps = set()
    for row in rows:
        if "heapReservations" not in row:
            continue
        if row.get("kind") != "thread":
            raise ValueError("CR5 heap reservations are only valid on Thread rows")
        reservations = row["heapReservations"]
        if not isinstance(reservations, list) or len(reservations) > 64:
            raise ValueError("CR5 heap reservations must be a list of at most 64 entries")
        layout = thread_layout(row["words"], 32)
        if not layout["valid"]:
            raise ValueError("Thread geometry is invalid for CR5 heap reservations")
        max_words = min(layout["heap_words"], 1024)
        spans = []
        for entry in reservations:
            if not isinstance(entry, dict) or set(entry) != {
                "slot", "name", "filename", "binaryHash", "baseOffset", "words", "policy"
            }:
                raise ValueError("CR5 heap reservation requires exact slot, name, filename, binaryHash, baseOffset, words, and policy")
            target_slot = entry["slot"]
            if type(target_slot) is not int or target_slot not in by_slot:
                raise ValueError("CR5 heap reservation must reference an existing Namespace slot")
            target = by_slot[target_slot]
            selection = target.get("selection") or {}
            if (target.get("kind") != "lump"
                    or entry["name"] != target.get("name")
                    or not selection.get("filename")
                    or entry["filename"] != selection.get("filename")
                    or entry["binaryHash"] != selection.get("binaryHash")):
                raise ValueError(f"NS[{target_slot}] CR5 heap reservation does not match its exact selected LUMP")
            if target_slot in reserved_lumps:
                raise ValueError(f"NS[{target_slot}] has duplicate CR5 heap reservations")
            reserved_lumps.add(target_slot)
            base_offset, words = entry["baseOffset"], entry["words"]
            if type(base_offset) is not int or base_offset < 0 or type(words) is not int or words < 1:
                raise ValueError(f"NS[{target_slot}] CR5 heap reservation requires nonnegative baseOffset and positive words")
            if entry["policy"] != "initialize":
                raise ValueError(f"NS[{target_slot}] CR5 heap reservation policy must be 'initialize'")
            end = base_offset + words
            if end > max_words:
                raise ValueError(f"NS[{target_slot}] CR5 heap reservation ({base_offset}..{end - 1}) exceeds Thread heap/immediate limit ({max_words} words)")
            if any(base_offset < hi and end > lo for lo, hi in spans):
                raise ValueError(f"NS[{target_slot}] CR5 heap reservation overlaps another reservation in {row['name']}")
            spans.append((base_offset, end))


def thread_heap_reservations(document):
    """Return validated per-LUMP-slot CR5 heap reservations from a Namespace design."""
    from hardware.thread_design import thread_layout
    result = {}
    rows = document.get("rows", []) if isinstance(document, dict) else []
    by_slot = {r["slot"]: r for r in rows if isinstance(r, dict) and "slot" in r}
    _validate_heap_reservations(rows, by_slot)
    for row in rows:
        if row.get("kind") != "thread" or not row.get("heapReservations"):
            continue
        layout = thread_layout(row["words"], 32)
        for entry in row["heapReservations"]:
            result[entry["slot"]] = {
                "threadSlot": row["slot"],
                "threadName": row["name"],
                "threadWords": row["words"],
                "stackWords": 32,
                "heapStart": layout["heap_start"],
                "heapWords": layout["heap_words"],
                "slot": entry["slot"],
                "name": entry["name"],
                "filename": entry["filename"],
                "binaryHash": entry["binaryHash"],
                "baseOffset": entry["baseOffset"],
                "words": entry["words"],
                "policy": entry["policy"],
            }
    return result


def api_size(row, lumps):
    selection = row.get("selection") or {}
    filename, expected = selection.get("filename"), selection.get("binaryHash")
    if not filename or not expected:
        raise ValueError("Unfinished/unresolved LUMP — no exact saved binary selected")
    path = lumps / filename
    if path.is_symlink():
        raise ValueError("Selected artifact must not be a symlink")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Selected binary hash has changed")
    if not raw or len(raw) % 4:
        raise ValueError("Invalid binary length")
    words = struct.unpack(f">{len(raw)//4}I", raw)
    header = words[0]
    cw, cc = (header >> 10) & 8191, header & 255
    if header >> 27 != 31 or len(words) != 64 << ((header >> 23) & 15) or cw + 2 >= len(words):
        raise ValueError("Invalid LUMP header")
    frame = words[cw+1]
    length = frame & 65535
    if frame >> 24 != 0xAB or not length or cw+2+math.ceil(length/4) > len(words)-cc:
        raise ValueError("Invalid embedded API frame")
    api = json.loads(raw[(cw+2)*4:(cw+2)*4+length])
    needed = cw + cc + 2 + math.ceil(length/4)
    allocation = max(64, 1 << (needed-1).bit_length())
    warning = None if api.get("name") == row["name"] else (
        f"Embedded API names {api.get('name')}, not {row['name']}. "
        "Declare the intended abstraction in source, compile and approve Save LUMP as a new revision, "
        "then select that exact revision. Historical bytes must remain unchanged.")
    return allocation, warning


def require_no_unbound_peers(document):
    peers = [r for r in document["rows"] if r.get("kind") == "namespace-reference"]
    if peers:
        entries = "; ".join(f"NS[{r['slot']}] {r['name']}" for r in peers)
        raise ValueError(
            f"Cannot bind peer Namespace reference(s): {entries}.\n"
            "This single-Namespace operation has no frozen peer composition. "
            "Next action: open the named Namespace design, use Bind Namespace Design, "
            "then Prepare application image to prepare the exact pair. "
            "Save design only can retain unfinished references. Nothing was activated.")


def project(document, lumps):
    validate(document)
    rows, cursor, warnings = [], 4 * document["slotCount"], []
    # Keep the reviewed resident order, then place added residents by slot.
    order = {slot: index for index, slot in enumerate([1, 2, 7, 10, 6, 11, 12])}
    for original in sorted(document["rows"], key=lambda r: (order.get(r["slot"], 100+r["slot"]))):
        row = copy.deepcopy(original)
        row["entryWord"] = row["slot"] * 4
        row["allocationWords"] = 0
        row["location"] = None
        if row["kind"] == "namespace":
            row.update(location=0, limit=4 * document["slotCount"] - 1)
        elif row["kind"] == "namespace-reference":
            row.update(limit=None, unresolved=True)
            warnings.append(f"{row['name']}: Peer Namespace reference is unbound; "
                            "no duplicate table allocated")
        elif row["kind"] == "mmio":
            row["location"] = row["address"]
            if row["address"] is None:
                row["unresolved"] = True
                warnings.append(f"{row['name']}: MMIO register range is not defined; design only")
        elif row["kind"] == "thread":
            row["allocationWords"] = row["words"]
        elif row["policy"] == "Resident":
            try:
                row["allocationWords"], warning = api_size(row, lumps)
                if warning:
                    warnings.append(f"{row['name']}: {warning}")
            except (OSError, ValueError, KeyError, IndexError, struct.error) as exc:
                warnings.append(f"{row['name']}: {exc}")
                row["unresolved"] = True
                cursor = None
        if row["allocationWords"]:
            row["location"] = cursor
            row["limit"] = row["allocationWords"] - 1
            if cursor is not None:
                cursor += row["allocationWords"]
        rows.append(row)
    if cursor is not None and cursor > document["capacityWords"]:
        warnings.append("Resident allocations exceed Namespace capacity; design remains editable")
    header = ((31 << 27) | ((14-13) << 23) | (document["slotCount"] << 10) | (1 << 8))
    return dict(rows=sorted(rows, key=lambda r: r["slot"]),
                metadataWords=[header, 0, len(rows)-1, 0], tableWords=4 * document["slotCount"],
                usedWords=cursor, warnings=warnings, activationAllowed=False,
                buildReady=False, addressesAreProposed=True,
                privateSimulationAdmission="exact-saved-design",
                privateSimulationNote="Private simulation has a separate compiler-authenticated admission path. "
                    "Candidate approval does not authorize activation, installation or hardware.")


class DesignStore:
    def __init__(self, path, lumps, legacy_path, phase1=False):
        self.path, self.lumps, self.legacy_path = Path(path), Path(lumps), Path(legacy_path)
        self.phase1 = phase1

    def validate_profile(self, document):
        validate(document)
        if document["format"] != (PHASE1_FORMAT if self.phase1 else FORMAT):
            raise ValueError("Design profile does not match the selected view")
        return document

    def read_document(self):
        if self.path.exists():
            return self.validate_profile(json.loads(self.path.read_text()))
        if self.phase1:
            return self.validate_profile(phase1_seed())
        legacy = json.loads(self.legacy_path.read_text())
        return validate(seed(legacy))

    def peer_summary(self, row):
        from server.namespace_design_copies import resolve_store
        peer = row["peer"]
        target = resolve_store(peer["profile"], peer["designId"], self.lumps, self.legacy_path)
        if target.path.resolve() == self.path.resolve():
            raise ValueError("Peer Namespace reference cannot target its own design")
        # Read only the target document, never recurse through its references.
        document = target.read_document()
        metadata = json.loads((target.path.parent / "metadata.json").read_text())
        return dict(name=metadata["name"], profile=peer["profile"], designId=peer["designId"],
                    fingerprint=digest(document), slotCount=document["slotCount"],
                    tableWords=document["slotCount"] * 4)

    def response(self, document):
        projection = project(document, self.lumps)
        for row in projection["rows"]:
            if row["kind"] != "namespace-reference":
                continue
            try:
                row["peerTarget"] = self.peer_summary(row)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                row["peerError"] = str(exc)
                projection["warnings"].append(f"{row['name']}: Peer target unavailable: {exc}")
        return dict(ok=True, document=document, fingerprint=digest(document),
                    persisted=self.path.exists(), projection=projection)

    def read(self, binding_preview=False):
        document = self.read_document()
        response = self.response(document)
        if binding_preview:
            from server.namespace_binding_report import binding_report
            from server.peer_namespace_composition import has_peers, composition
            response["bindingReport"] = (composition(self, document)[2] if has_peers(document)
                else binding_report(document, self.lumps, response["fingerprint"], bind_now=False))
        return response

    @serialized("self")
    def save(self, payload, *, progress=None):
        if (not isinstance(payload, dict) or
                not {"fingerprint", "document"}.issubset(payload) or
                set(payload) - {"fingerprint", "document", "bind"}):
            raise ValueError("Expected reviewed fingerprint and design")
        bind_now = payload.get("bind", False)
        if type(bind_now) is not bool:
            raise ValueError("bind must be an explicit boolean")
        document = self.validate_profile(copy.deepcopy(payload["document"]))
        previous = self.read_document()
        for row in document["rows"]:
            if row["kind"] == "namespace-reference" and row not in previous["rows"]:
                self.peer_summary(row)  # New/edited references must name an existing peer.
        if bind_now and any(r["kind"] == "mmio" and r["address"] is None
                            for r in document["rows"]):
            raise ValueError("Define the MMIO register range before binding; design remains unchanged")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(self.path)+".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if payload["fingerprint"] != digest(self.read_document()):
                raise ValueError("Namespace design changed in another tab. Draft retained; reload before retrying")
            # All validation precedes the atomic save. Projection is advisory;
            # missing unfinished implementations do not prohibit design saves.
            response = self.response(document)
            from server.namespace_binding_report import binding_report
            if bind_now:
                from server.peer_namespace_composition import has_peers, composition
                if has_peers(document):
                    response["bindingReport"] = composition(
                        self, document, bind_now=True, progress=progress)[2]
                else:
                    response["bindingReport"] = binding_report(
                        document, self.lumps, response["fingerprint"], bind_now=True,
                        **({"progress": progress} if progress else {}))
            response["bindingRequested"] = bind_now
            fd, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=".namespace-design-")
            try:
                with os.fdopen(fd, "w") as out:
                    json.dump(document, out, indent=2)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(temporary, self.path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            response["persisted"] = True
            return response
