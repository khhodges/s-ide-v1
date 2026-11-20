#!/usr/bin/env python3
"""Read-only setup classification, never image admission or image preparation."""
import argparse
from collections import Counter
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.check_namespace_authority import audit
from server.namespace_authority import namespace_fingerprint, validate_namespace_design_rows
from server.boot_image import _require_approved_executable_lump

LUMPS = "server/lumps/"
STATE = LUMPS + "ns-state.json"
IMAGE = LUMPS + "boot-image.bin"
PROVENANCE = LUMPS + "boot-image.provenance.json"
MANIFEST = LUMPS + "manifest.json"
APPROVALS = LUMPS + "approvals.json"
RECEIPT = "server/alice-mallory-thread-selection.json"
CONFIG = "server/boot-config.json"


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   stderr=subprocess.PIPE)


def tree(root, ref):
    # No directory/extension allowlist: launchers can execute or include files
    # of any name anywhere. Only review_catalog_delta may establish irrelevance.
    entries = {}
    for line in git(root, "ls-tree", "-rz", "--full-tree", ref).split(b"\0"):
        if not line:
            continue
        meta, name = line.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        name = name.decode()
        entries[name] = (mode, kind, oid)
    return entries


def blob(root, ref, path):
    return git(root, "show", f"{ref}:{path}")


def working_blob_matches(raw, committed, object_format, oid):
    """Verify hydrated LFS bytes against the committed pointer, not its Git oid."""
    prefix = b"version https://git-lfs.github.com/spec/v1\n"
    if committed.startswith(prefix):
        pointer = re.fullmatch(
            rb"version https://git-lfs.github.com/spec/v1\n"
            rb"oid sha256:([0-9a-f]{64})\nsize (0|[1-9][0-9]*)\n",
            committed)
        return bool(pointer and len(raw) == int(pointer[2])
                    and hashlib.sha256(raw).hexdigest().encode() == pointer[1])
    digest = hashlib.new(object_format, b"blob " + str(len(raw)).encode() + b"\0" + raw)
    return digest.hexdigest() == oid


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def local_file(root, name):
    path = root / name
    if path.is_symlink() or not path.is_file() or path.resolve() != path.absolute():
        raise ValueError(f"Missing or non-regular evidence: {name}")
    return path


def verify_lump_alias(root, name, current_tree, object_format):
    """Verify historical alias links, not approval to use them as selected evidence.

    Every hop must be a committed sibling LUMP. The ordinary tree pass verifies
    the terminal body's bytes (including hydrated LFS); local_file still rejects
    aliases wherever selected admission evidence requires a regular file.
    """
    seen = set()
    while True:
        if name in seen:
            raise ValueError(f"Cyclic LUMP alias: {name}")
        seen.add(name)
        if (not name.startswith(LUMPS)
                or not re.fullmatch(r"[A-Za-z0-9_.-]+\.lump", name[len(LUMPS):])):
            raise ValueError(f"Unsafe LUMP alias path: {name}")
        entry = current_tree.get(name)
        if not entry or entry[1] != "blob":
            raise ValueError(f"Untracked LUMP alias target: {name}")
        mode, _, oid = entry
        if mode in ("100644", "100755"):
            local_file(root, name)
            return
        if mode != "120000":
            raise ValueError(f"Non-regular LUMP alias target: {name}")
        path = root / name
        if path.parent.resolve() != path.parent.absolute() or not path.is_symlink():
            raise ValueError(f"Missing or redirected LUMP alias: {name}")
        raw = os.fsencode(os.readlink(path))
        digest = hashlib.new(object_format, b"blob " + str(len(raw)).encode() + b"\0" + raw)
        if digest.hexdigest() != oid:
            raise ValueError(f"Working alias differs from committed link: {name}")
        target = os.fsdecode(raw)
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.lump", target):
            raise ValueError(f"Unsafe LUMP alias target: {name}")
        name = LUMPS + target


def review_catalog_delta(root, parent, changed, selected):
    """Only additive, unselected catalog records/bytes may use this exception."""
    old_manifest = json.loads(blob(root, parent, MANIFEST))
    new_manifest = json.loads(local_file(root, MANIFEST).read_bytes())
    if not isinstance(old_manifest, list) or not isinstance(new_manifest, list):
        raise ValueError("Manifest must be a list")
    before = Counter(canonical(row) for row in old_manifest)
    after = Counter(canonical(row) for row in new_manifest)
    if before - after:
        raise ValueError("Existing catalog records changed or disappeared")
    protected = {
        key: {row[key] for row in selected if row.get(key)}
        for key in ("filename", "token", "name")
    }
    for encoded in (after - before).elements():
        row = json.loads(encoded)
        if not isinstance(row, dict):
            raise ValueError("Invalid added catalog record")
        if (row.get("filename") in protected["filename"]
                or row.get("token") in protected["token"]
                or row.get("abstraction") in protected["name"]
                or row.get("dot_name") in protected["name"]):
            raise ValueError("Added catalog record overlaps a selected object")
    old_approvals = json.loads(blob(root, parent, APPROVALS))
    new_approvals = json.loads(local_file(root, APPROVALS).read_bytes())
    if ({k: v for k, v in old_approvals.items() if k != "approvals"}
            != {k: v for k, v in new_approvals.items() if k != "approvals"}):
        raise ValueError("Approval ledger policy changed")
    old_records, new_records = old_approvals["approvals"], new_approvals["approvals"]
    if not isinstance(old_records, dict) or not isinstance(new_records, dict):
        raise ValueError("Invalid approval ledger")
    if any(new_records.get(key) != value for key, value in old_records.items()):
        raise ValueError("Existing approval evidence changed or disappeared")
    for row in selected:
        if row.get("filename"):
            digest = row.get("binary_hash")
            if not digest or digest not in old_records or old_records[digest] != new_records.get(digest):
                raise ValueError("Selected approval evidence is missing or changed")
    selected_bundles = {
        row["variant_bundle_id"] + ".variants.json" for row in old_manifest
        if row.get("filename") in protected["filename"] and row.get("variant_bundle_id")
    }
    for path in changed - {MANIFEST, APPROVALS, STATE}:
        if not path.startswith(LUMPS) or "/" in path[len(LUMPS):]:
            raise ValueError(f"Image dependency or validation policy changed: {path}")
        if not path.endswith((".lump", ".variants.json")):
            raise ValueError(f"Unclassified catalog change: {path}")
        if path[len(LUMPS):] in selected_bundles:
            raise ValueError("Selected artifact variant evidence changed")
        if git(root, "ls-tree", parent, "--", path).strip():
            raise ValueError(f"Existing artifact changed: {path}")
        local_file(root, path)


def reviewed_preparation(root, parents, current_tree, parent_trees):
    state = json.loads(local_file(root, STATE).read_bytes())
    receipt = json.loads(local_file(root, RECEIPT).read_bytes())
    provenance = json.loads(local_file(root, PROVENANCE).read_bytes())
    rows = state["abstractions"]
    validate_namespace_design_rows(rows)
    if (state.get("save_mode") != "table-only"
            or namespace_fingerprint(rows) != receipt["namespaceFingerprint"]):
        raise ValueError("Namespace is not the exact reviewed table-only preparation")
    # This is specifically the existing two-actor preparation, not permission
    # to discard arbitrary rows until some historical fingerprint happens to fit.
    actors = {row["slot"]: row for row in rows if row["slot"] in (16, 17)}
    if {slot: row["name"] for slot, row in actors.items()} != {
            16: "ide.Alice", 17: "ide.Mallory"}:
        raise ValueError("Reviewed actor slots are missing or ambiguous")
    prior_state = dict(state, abstractions=[r for r in rows if r["slot"] not in actors])
    if (provenance.get("version") != 1 or provenance.get("origin") != "generated"
            or namespace_fingerprint(prior_state["abstractions"])
            != provenance.get("namespace_fingerprint")):
        raise ValueError("Image provenance does not bind the exact pre-preparation Namespace")
    # Compare every merge parent, and actual working bytes, not just HEAD names.
    for parent, parent_tree in zip(parents, parent_trees):
        changed = {p for p in current_tree.keys() | parent_tree.keys()
                   if current_tree.get(p) != parent_tree.get(p)}
        selected_files = [LUMPS + row["filename"] for row in rows if row.get("filename")]
        for path in (RECEIPT, IMAGE, PROVENANCE, CONFIG, *selected_files):
            if (path not in current_tree or current_tree.get(path) != parent_tree.get(path)):
                raise ValueError(f"Required evidence changed or is missing: {path}")
        if STATE in changed:
            previous = json.loads(blob(root, parent, STATE))
            expected = dict(previous, abstractions=rows, save_mode="table-only")
            if (previous.get("abstractions") != prior_state["abstractions"]
                    or expected != state):
                raise ValueError("Namespace change is not the exact reviewed table-only transition")
        review_catalog_delta(root, parent, changed, rows)
    # Verify all selected bodies, not just Alice/Mallory; approval authentication
    # uses the existing production verifier without importing the live server.
    for row in rows:
        if not row.get("filename"):
            continue
        path = local_file(root, LUMPS + row["filename"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != row.get("binary_hash"):
            raise ValueError(f"Selected artifact hash mismatch at NS[{row['slot']}]")
        _require_approved_executable_lump(
            str(path), str(root / LUMPS), row["name"], bootstrap_binding=row)
    reviewed = audit(root / LUMPS, reviewed_design=root / RECEIPT)
    if not reviewed["ok"]:
        raise ValueError("; ".join(reviewed["errors"]))
    # Private temporary input only. No historical state is restored or written
    # into the repository, and no provenance is manufactured.
    with tempfile.TemporaryDirectory(prefix="post-merge-namespace-") as temp:
        prior_path = Path(temp) / "prior-state.json"
        prior_path.write_text(json.dumps(prior_state))
        prior = audit(root / LUMPS, state_path=prior_path)
    if not prior["ok"]:
        raise ValueError("; ".join(prior["errors"]))


def check(root):
    root = Path(root).resolve()
    try:
        parents = git(root, "rev-list", "--parents", "-n", "1", "HEAD").decode().split()[1:]
        current_tree = tree(root, "HEAD")
        parent_trees = [tree(root, parent) for parent in parents]
        changed = {p for previous in parent_trees
                   for p in current_tree.keys() | previous.keys()
                   if current_tree.get(p) != previous.get(p)}
        # Dirty tracked inputs and untracked files are not merge
        # evidence. Reject them rather than silently evaluating committed bytes.
        dirty = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
        if dirty:
            raise ValueError("Uncommitted image/catalog/policy inputs; commit or review them first")
        object_format = git(root, "rev-parse", "--show-object-format").decode().strip()
        object_sizes = {}
        object_ids = sorted({entry[2] for entry in current_tree.values()})
        metadata = subprocess.check_output(
            ["git", "-C", str(root), "cat-file", "--batch-check=%(objectname) %(objectsize)"],
            input=("\n".join(object_ids) + "\n").encode(), stderr=subprocess.PIPE)
        for line in metadata.decode().splitlines():
            object_id, size = line.split()
            object_sizes[object_id] = int(size)
        for path, (mode, kind, oid) in current_tree.items():
            if mode == "120000" and kind == "blob":
                verify_lump_alias(root, path, current_tree, object_format)
                continue
            if mode not in ("100644", "100755") or kind != "blob":
                raise ValueError(f"Non-regular dependency: {path}")
            raw = local_file(root, path).read_bytes()
            # Only fetch small committed objects: LFS pointers are small, while
            # ordinary large blobs can be verified directly by their Git oid.
            size = object_sizes[oid]
            digest = hashlib.new(object_format, b"blob " + str(len(raw)).encode() + b"\0" + raw)
            if digest.hexdigest() == oid and not raw.startswith(b"version https://git-lfs.github.com/spec/v1\n"):
                continue
            committed = git(root, "cat-file", "blob", oid) if size <= 1024 else b""
            if not working_blob_matches(raw, committed, object_format, oid):
                raise ValueError(f"Working evidence differs from committed bytes: {path}")
        if parents and not changed:
            return {"ok": True, "readOnly": True, "scope": "no image or policy inputs changed"}
        full = audit(root / LUMPS)
        if full["ok"]:
            return dict(full, scope="full image admission")
        if not parents:
            raise ValueError("No merge-parent evidence; full image admission failed: "
                             + "; ".join(full["errors"]))
        try:
            reviewed_preparation(root, parents, current_tree, parent_trees)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, StopIteration) as exc:
            return {"ok": False, "readOnly": True, "scope": "blocked",
                    "errors": full["errors"] + [f"Reviewed preparation unavailable: {exc}"]}
        return {"ok": True, "readOnly": True,
                "scope": "reviewed preparation only; existing image not certified or replaced",
                "errors": []}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.CalledProcessError) as exc:
        return {"ok": False, "readOnly": True, "scope": "blocked", "errors": [str(exc)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    result = check(args.root)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
