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
        def visit(value):
            if isinstance(value, dict):
                if value.get("format") in (FORMAT, PHASE1_FORMAT) and not has_peers(value):
                    report = binding_report(value, root, digest(value), bind_now=False)
                    keys.update(item["snapshotKey"] for item in report["lists"]
                                if item.get("snapshotKey"))
                # Legacy executable Namespace uses the same symbolic key.
                if isinstance(value.get("abstractions"), list):
                    rows = value["abstractions"]
                    try:
                        selected = artifact_bindings(rows, root)
                    except (ValueError, KeyError, FileNotFoundError):
                        selected = []  # This document cannot load a binding.
                    for binding in selected:
                        if (binding.get("portableBinding") or {}).get("schema") == "church.symbolic-lump-binding/v1":
                            keys.add(symbolic_snapshot_key(binding, rows, selected))
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)
        # Receipts are graph nodes, not roots: otherwise their own keys (and
        # embedded old designs) keep every past composition alive forever.
        pair_folder = root / ".peer-bindings"
        if pair_folder.is_symlink():
            raise ValueError("Binding cleanup refused linked peer receipt storage")
        receipts = {}
        for path in pair_folder.glob("*.json"):
            receipts[path.stem] = (path, read_retention_receipt(path))
        for name, text in documents.items():
            if Path(name).parent == pair_folder:
                continue
            visit(json.loads(text))
            keys.update(re.findall(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", text))
        retained = {key for key, (_, record) in receipts.items()
                    if receipt_is_current(record, root)}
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
            for key in pending:
                keys.update(re.findall(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])",
                                       json.dumps(receipts[key][1])))
            expanded.update(pending)
        # Remove receipts first: interruption may leave extra local snapshots,
        # never a surviving receipt whose dependencies we just deleted.
        candidates = [path for key, (path, _) in receipts.items() if key not in retained]
        for name in (".symbolic-bindings", ".binding-previews"):
            folder = root / name
            if folder.is_symlink():
                raise ValueError("Binding cleanup refused a linked snapshot directory")
            for path in folder.glob("*.json"):
                if (re.fullmatch(r"[0-9a-f]{64}", path.stem)
                        and path.stem not in keys
                        and not path.is_symlink() and path.stat().st_nlink == 1):
                    candidates.append(path)
        deleted = []
        for path in candidates:
            if not dry_run:
                try:
                    path.unlink()
                except OSError as exc:
                    return dict(ok=False, deleted=deleted, reason=str(exc), dryRun=False)
            deleted.append(str(path.relative_to(root)))
        return dict(ok=True, deleted=deleted, dryRun=dry_run)
