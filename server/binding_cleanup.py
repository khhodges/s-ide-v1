"""Delete unreachable derived bindings on authorized writes, never on GET."""
import contextlib
import fcntl
import functools
import inspect
import json
from pathlib import Path
import re
import threading
import tempfile
import hashlib

_mutex = threading.RLock()
_local = threading.local()


@contextlib.contextmanager
def binding_lock(root):
    root = Path(root)
    with _mutex:
        held = getattr(_local, "held", set())
        key = str(root.resolve())
        if key in held:
            yield
            return
        lock_path = Path(tempfile.gettempdir()) / (
            "binding-cleanup-" + hashlib.sha256(key.encode()).hexdigest() + ".lock")
        with lock_path.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            _local.held = held | {key}
            try:
                yield
            finally:
                _local.held = held


def serialized(parameter):
    def decorate(fn):
        signature = inspect.signature(fn)
        @functools.wraps(fn)
        def wrapped(*args, **kwargs):
            root = signature.bind(*args, **kwargs).arguments[parameter]
            if parameter == "self":
                root = root.lumps
            with binding_lock(root):
                return fn(*args, **kwargs)
        return wrapped
    return decorate


def cleanup_bindings(root, *, reference_paths=(), frozen_root=None, dry_run=False):
    """Report private retention without writes when dry_run is true.

    ``deleted`` remains the legacy candidate list on successful dry runs.
    Reason counts overlap: one file can have several retention reasons.
    A blocked report is incomplete and has no deletion candidates; its counts
    describe only files inspected before the first invalid input.
    """
    report = dict(retained=[], blockers=[], counts=dict(
        receiptsInspected=0, snapshotsInspected=0), complete=False)
    context = dict(stage="reference_scan", source=str(root))
    try:
        result = _cleanup_bindings(
            root, reference_paths=reference_paths, frozen_root=frozen_root,
            dry_run=dry_run, report=report, context=context)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        if not dry_run:
            raise
        report["blockers"].append(dict(
            reason="invalid_input", **context, message=str(exc)))
        result = dict(ok=False, deleted=[], reason=str(exc), dryRun=True)
    if dry_run:
        reasons = dict.fromkeys((
            "exact_saved_pair", "prepared_image_evidence",
            "transitive_receipt_reference", "saved_design", "explicit_reference",
            "unrecognized_snapshot_name", "linked_snapshot"), 0)
        kinds = dict(receipt=0, snapshot=0)
        for item in report["retained"]:
            kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
            for reason in {r["reason"] for r in item["reasons"]}:
                reasons[reason] = reasons.get(reason, 0) + 1
        report["counts"].update(
            retained=len(report["retained"]), candidates=len(result["deleted"]),
            blockers=len(report["blockers"]), retainedByReason=reasons,
            retainedByKind=kinds)
        result.update(report)
    return result


def _cleanup_bindings(root, *, reference_paths, frozen_root, dry_run, report, context):
    """Mark exact saved-design keys and explicit references before sweeping.

    Prepared/running images contain their own bytes. Snapshot readers and
    writers share this lock, so an in-flight load completes before deletion.
    Invalid legacy selections cannot consume snapshots; prepared images retain
    their own exact bytes and explicitly recorded keys remain protected.
    """
    from server.history_retention import archive_references
    from server.namespace_binding_report import binding_report
    from server.namespace_design_v1 import FORMAT, PHASE1_FORMAT, digest
    from server.peer_namespace_composition import (
        has_peers, read_retention_receipt, receipt_is_current)
    from server.simulation_preparation import artifact_bindings, symbolic_snapshot_key

    root = Path(root)
    with binding_lock(root):
        documents = archive_references(
            root, reference_paths=reference_paths, frozen_root=frozen_root)
        keys = set()
        key_reasons = {}
        receipt_reasons = {}

        def mark(key, reason, source, **details):
            keys.add(key)
            entry = dict(reason=reason, source=str(source), **details)
            reasons = key_reasons.setdefault(key, [])
            if entry not in reasons:
                reasons.append(entry)

        def hashes(text):
            return set(re.findall(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", text))

        def visit(value):
            if isinstance(value, dict):
                if value.get("format") in (FORMAT, PHASE1_FORMAT) and not has_peers(value):
                    report = binding_report(value, root, digest(value), bind_now=False)
                    for item in report["lists"]:
                        if item.get("snapshotKey"):
                            mark(item["snapshotKey"], "saved_design", context["source"])
                # Legacy executable Namespace uses the same symbolic key.
                if isinstance(value.get("abstractions"), list):
                    rows = value["abstractions"]
                    try:
                        selected = artifact_bindings(rows, root)
                    except (ValueError, KeyError, FileNotFoundError):
                        selected = []  # This document cannot load a binding.
                    for binding in selected:
                        if (binding.get("portableBinding") or {}).get("schema") == "church.symbolic-lump-binding/v1":
                            mark(symbolic_snapshot_key(binding, rows, selected),
                                 "saved_design", context["source"])
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)
        # Receipts are graph nodes, not roots: otherwise their own keys (and
        # embedded old designs) keep every past composition alive forever.
        pair_folder = root / ".peer-bindings"
        context.update(stage="receipt_validation", source=str(pair_folder))
        if pair_folder.is_symlink():
            raise ValueError("Binding cleanup refused linked peer receipt storage")
        receipts = {}
        for path in sorted(pair_folder.glob("*.json")):
            context["source"] = str(path)
            receipts[path.stem] = (path, read_retention_receipt(path))
            report["counts"]["receiptsInspected"] += 1
        for name, text in sorted(documents.items()):
            if Path(name).parent == pair_folder:
                continue
            context.update(stage="saved_reference_validation", source=name)
            visit(json.loads(text))
            for key in hashes(text):
                mark(key, "explicit_reference", name)
        retained = set()
        for key, (path, record) in receipts.items():
            context.update(stage="saved_pair_validation", source=str(path))
            if receipt_is_current(record, root):
                retained.add(key)
                receipt_reasons[key] = [dict(
                    reason="exact_saved_pair", source=str(path),
                    members=[dict(identity=ns["identity"], fingerprint=ns["fingerprint"])
                             for ns in record["context"]["namespaces"]])]
        # Evidence may refer to the receipt key or its exact prepared image.
        # Follow references transitively, but unrooted cycles cannot self-pin.
        expanded = set()
        while True:
            reachable = {key for key, (_, record) in receipts.items()
                         if key in keys or record["imageHash"] in keys} | retained
            retained = reachable
            pending = retained - expanded
            if not pending:
                break
            for key in sorted(pending):
                for dependency in hashes(json.dumps(receipts[key][1])):
                    mark(dependency, "transitive_receipt_reference", receipts[key][0])
            expanded.update(pending)
        for key in sorted(retained):
            path, record = receipts[key]
            reasons = receipt_reasons.get(key, []).copy()
            for matched_by, token in (("receiptKey", key), ("imageHash", record["imageHash"])):
                reasons.extend(dict(entry, matchedBy=matched_by,
                                    reason=("prepared_image_evidence"
                                            if entry["reason"] == "explicit_reference"
                                            else entry["reason"]))
                               for entry in key_reasons.get(token, [])
                               if entry["source"] != str(path))
            report["retained"].append(dict(
                path=str(path.relative_to(root)), kind="receipt", reasons=reasons))
        # Remove receipts first: interruption may leave extra local snapshots,
        # never a surviving receipt whose dependencies we just deleted.
        candidates = [path for key, (path, _) in receipts.items() if key not in retained]
        for name in (".symbolic-bindings", ".binding-previews"):
            folder = root / name
            context.update(stage="snapshot_validation", source=str(folder))
            if folder.is_symlink():
                raise ValueError("Binding cleanup refused a linked snapshot directory")
            for path in sorted(folder.glob("*.json")):
                context["source"] = str(path)
                report["counts"]["snapshotsInspected"] += 1
                if (re.fullmatch(r"[0-9a-f]{64}", path.stem)
                        and path.stem not in keys
                        and not path.is_symlink() and path.stat().st_nlink == 1):
                    candidates.append(path)
                else:
                    reasons = key_reasons.get(path.stem, []).copy()
                    if not re.fullmatch(r"[0-9a-f]{64}", path.stem):
                        reasons.append(dict(reason="unrecognized_snapshot_name", source=str(path)))
                    if path.is_symlink() or path.stat().st_nlink != 1:
                        reasons.append(dict(reason="linked_snapshot", source=str(path)))
                    report["retained"].append(dict(
                        path=str(path.relative_to(root)), kind="snapshot", reasons=reasons))
        report["complete"] = True
        deleted = []
        for path in candidates:
            if not dry_run:
                try:
                    path.unlink()
                except OSError as exc:
                    return dict(ok=False, deleted=deleted, reason=str(exc), dryRun=False)
            deleted.append(str(path.relative_to(root)))
        return dict(ok=True, deleted=deleted, dryRun=dry_run)
