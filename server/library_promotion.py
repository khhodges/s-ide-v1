"""Exact saved-design transfer. No compilation, binding, activation or hardware I/O."""
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

from server.namespace_design_v1 import validate

FORMAT = "church-saved-library-promotion-v1"
MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 2048


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    if not isinstance(name, str) or "\\" in name:
        return False
    p = PurePosixPath(name)
    if p.is_absolute() or any(x in ("", ".", "..") for x in name.split("/")):
        return False
    return bool(re.fullmatch(r"design-drafts/copies/[a-f0-9]{32}/(design|metadata)\.json", name)
                or re.fullmatch(r"[^/.][^/]*\.(lump|json)", name)
                and name not in {"manifest.json", "ns-state.json", "boot-config.json",
                                 "boot-image.provenance.json"})


def read_file(root, name):
    path = Path(root) / name
    if not safe_name(name) or path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError("Unsafe library path")
    return path.read_bytes()


def unpack(package):
    if not isinstance(package, dict) or set(package) != {"format", "files", "catalog"}:
        raise ValueError("Expected a saved-library promotion package")
    if package["format"] != FORMAT or not isinstance(package["files"], dict):
        raise ValueError("Unknown promotion format")
    if not 1 <= len(package["files"]) <= MAX_FILES:
        raise ValueError("Invalid promotion file count")
    files, total = {}, 0
    for name, entry in package["files"].items():
        if not safe_name(name) or not isinstance(entry, dict) or set(entry) != {"sha256", "base64"}:
            raise ValueError("Invalid promotion file")
        raw = base64.b64decode(entry["base64"], validate=True)
        total += len(raw)
        if total > MAX_BYTES or sha(raw) != entry["sha256"]:
            raise ValueError("Promotion exceeds size limit or failed its file hash check")
        files[name] = raw
    if not isinstance(package["catalog"], list):
        raise ValueError("Invalid LUMP catalog")
    catalog = package["catalog"]
    filenames = [r.get("filename") for r in catalog if isinstance(r, dict)]
    if len(filenames) != len(catalog) or len(set(filenames)) != len(filenames):
        raise ValueError("Duplicate or invalid catalog entries")
    for filename in filenames:
        if not isinstance(filename, str) or not filename.endswith(".lump") or filename not in files:
            raise ValueError("Catalog binary is missing from the package")
    designs = {}
    selected = set()
    for name, raw in files.items():
        if name.startswith("design-drafts/") and name.endswith("/design.json"):
            document = json.loads(raw)
            validate(document)
            identifier = name.split("/")[2]
            metadata_name = f"design-drafts/copies/{identifier}/metadata.json"
            if metadata_name not in files:
                raise ValueError("Namespace metadata is missing")
            metadata = json.loads(files[metadata_name])
            if (metadata.get("id") != identifier or metadata.get("profile") not in ("ascending", "phase1")
                    or not isinstance(metadata.get("name"), str) or not metadata["name"].strip()):
                raise ValueError("Invalid Namespace metadata")
            designs[identifier] = (metadata, document)
            for row in document["rows"]:
                selection = row.get("selection")
                if row["kind"] == "lump" and selection and selection.get("filename"):
                    filename = selection["filename"]
                    if filename not in files or sha(files[filename]) != selection.get("binaryHash"):
                        raise ValueError(f"{metadata['name']} NS[{row['slot']}]: selected binary is missing or changed")
                    selected.add(filename)
    if not designs:
        raise ValueError("No named Namespace design is included")
    for _, document in designs.values():
        for row in document["rows"]:
            if row["kind"] == "namespace-reference":
                peer = designs.get(row["peer"]["designId"])
                if not peer or peer[0]["profile"] != row["peer"]["profile"]:
                    raise ValueError("A peer Namespace dependency is missing")
    # Only exact selected binaries, their matching sidecars, and design records.
    allowed = {n for n in files if n.startswith("design-drafts/copies/")}
    allowed |= selected | {n[:-5] + ".json" for n in selected}
    for record in catalog:
        bundle_id = record.get("variant_bundle_id")
        if bundle_id:
            if not isinstance(bundle_id, str) or not re.fullmatch(r"[a-f0-9]{64}", bundle_id):
                raise ValueError("Invalid exact source-companion identity")
            name = bundle_id + ".variants.json"
            allowed.add(name)
            if name not in files:
                raise ValueError("Exact saved source companion is missing")
            bundle = json.loads(files[name])
            unsigned = {k: v for k, v in bundle.items() if k != "bundle_id"}
            if (bundle.get("bundle_id") != bundle_id
                    or sha(json.dumps(unsigned, sort_keys=True).encode()) != bundle_id
                    or bundle.get("primary_sha256") != sha(files[record["filename"]])):
                raise ValueError("Source companion does not match the selected binary")
    if set(files) - allowed or set(filenames) != selected:
        raise ValueError("Package contains files outside the selected dependency closure")
    return files, designs


def export_package(root, identifier):
    root = Path(root)
    if not re.fullmatch(r"[a-f0-9]{32}", identifier or ""):
        raise ValueError("Select a saved named Namespace before exporting")
    manifest = json.loads((root / "manifest.json").read_text())
    files, catalog, seen = {}, {}, set()

    def add(name):
        raw = read_file(root, name)
        files[name] = dict(sha256=sha(raw), base64=base64.b64encode(raw).decode())
        return raw

    def visit(design_id):
        if design_id in seen:
            return
        if not re.fullmatch(r"[a-f0-9]{32}", design_id or ""):
            raise ValueError("Invalid peer Namespace identifier")
        seen.add(design_id)
        prefix = f"design-drafts/copies/{design_id}/"
        add(prefix + "metadata.json")
        document = json.loads(add(prefix + "design.json"))
        for row in document["rows"]:
            if row["kind"] == "namespace-reference":
                visit(row["peer"]["designId"])
            selection = row.get("selection") or {}
            if row["kind"] != "lump" or not selection.get("filename"):
                continue  # Preserve unfinished entries; never choose a replacement.
            filename = selection["filename"]
            add(filename)
            sidecar = filename[:-5] + ".json"
            if (root / sidecar).exists():
                add(sidecar)
            matches = [r for r in manifest if r.get("filename") == filename]
            if len(matches) != 1:
                raise ValueError(f"Selected binary has no unique catalog record: {filename}")
            catalog[filename] = matches[0]
            if matches[0].get("variant_bundle_id"):
                add(matches[0]["variant_bundle_id"] + ".variants.json")
    visit(identifier)
    package = dict(format=FORMAT, files=files, catalog=list(catalog.values()))
    unpack(package)
    return package


def preview(root, package):
    root = Path(root)
    files, designs = unpack(package)
    expected, conflicts, changes = {}, [], []
    for name, raw in sorted(files.items()):
        destination = root / name
        old = read_file(root, name) if destination.exists() else None
        expected[name] = sha(old) if old is not None else None
        if old == raw:
            continue
        if old is not None and not name.startswith("design-drafts/copies/"):
            raise ValueError(f"Immutable dependency conflict: {name}. Nothing was imported.")
        changes.append(name)
        if old is not None:
            conflicts.append(name)
    manifest_bytes = (root / "manifest.json").read_bytes()
    existing = json.loads(manifest_bytes)
    for row in package["catalog"]:
        matches = [r for r in existing if r.get("filename") == row["filename"]]
        identity_fields = ("filename", "token", "lump_version", "variant_bundle_id",
                           "variant_compiler_record")
        if matches and any(any(r.get(k) != row.get(k) for k in identity_fields) for r in matches):
            raise ValueError(f"Catalog conflict for {row['filename']}; no existing history was replaced")
        if not matches and any(r.get("token") == row.get("token")
                               and r.get("archived") is not True
                               and r.get("current") is not False for r in existing):
            raise ValueError(f"Active token conflict for {row['filename']}; review the official catalog before promoting")
    expected["manifest.json"] = sha(manifest_bytes)
    unfinished = [f"{meta['name']} NS[{r['slot']}] {r['name']}"
                  for meta, doc in designs.values() for r in doc["rows"]
                  if r["kind"] == "lump" and not (r.get("selection") or {}).get("filename")]
    return dict(review=sha(canonical(dict(package=package, expected=expected))),
                namespaces=[dict(id=m["id"], name=m["name"]) for m, _ in designs.values()],
                files=len(files), binaries=len(package["catalog"]), changes=changes,
                replacements=conflicts, unfinished=unfinished,
                note="Saved design transfer only. No compilation, binding, installation or execution.")


def apply(root, package, review, replace_designs=False):
    """Caller owns a transaction/lock; return writes for atomic durable publication."""
    result = preview(root, package)
    if result["review"] != review:
        raise ValueError("Destination or package changed. Review the promotion again; nothing was imported.")
    if result["replacements"] and replace_designs is not True:
        raise ValueError("Replacing existing designs requires explicit confirmation")
    files, _ = unpack(package)
    manifest = json.loads((Path(root) / "manifest.json").read_text())
    filenames = {r.get("filename") for r in manifest}
    manifest.extend(r for r in package["catalog"] if r["filename"] not in filenames)
    return dict(files, **{"manifest.json": canonical(manifest)}), result
