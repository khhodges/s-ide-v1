"""Explicitly approved, unassigned Pocket library publication via normal HTTP.

Never edits LUMP/approval bytes, Namespace designs, images or hardware directly.
Run with --publish only after owner approval. No automatic retry of commits.
"""
import argparse
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import subprocess
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "generated-artifacts/pocket-library-publication"
NAMES = ("calculator.Pocket", "example.PocketV1")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def namespace_snapshot():
    paths = {ROOT / name for name in (
        "server/lumps/ns-state.json", "server/lumps/boot-image.bin", "server/boot-config.json")}
    drafts = ROOT / "server/lumps/design-drafts"
    if drafts.exists():
        paths.update(p for p in drafts.rglob("*") if p.is_file())
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) if p.exists() else None
            for p in sorted(paths)}


class Client:
    def __init__(self, base):
        self.base = base
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, path, payload=None, confirmation=None, method=None):
        # Like the existing CLI design publisher, this is a non-browser API
        # client, not an invented browser Origin (proxy ports can differ).
        headers = {"Content-Type": "application/json",
                   "X-Requested-With": "NamespaceDesign"}
        if confirmation:
            headers["X-Change-Confirmation"] = confirmation
        request = urllib.request.Request(self.base + path, headers=headers,
            data=json.dumps(payload).encode() if payload is not None else None,
            method=method)
        try:
            with self.opener.open(request, timeout=120) as response:
                body = json.load(response)
        except urllib.error.HTTPError as exc:
            try:
                body = json.load(exc)
            except (ValueError, UnicodeDecodeError):
                raise RuntimeError(
                    f"{path}: HTTP {exc.code}, non-JSON response; no automatic commit retry") from None
            # This is the ordinary pre-commit review challenge, not retrying a
            # committed or uncertain write. Keep its session cookie in memory.
            if exc.code == 428 and not confirmation:
                return self.request(path, payload, body["change_confirmation"]["id"], method=method)
            raise RuntimeError(f"{path}: HTTP {exc.code}: {body.get('error', 'request rejected')}") from None
        if isinstance(body, dict) and body.get("ok") is False:
            raise RuntimeError(f"{path}: {body.get('error', 'request rejected')}")
        return body


def publish():
    # This multi-artifact workspace maps the IDE to external port 5000; port
    # 80 belongs to a different artifact. Use its configured development route.
    client = Client("https://" + os.environ["REPLIT_DEV_DOMAIN"] + ":5000")
    manifest = json.loads((ROOT / "server/lumps/manifest.json").read_text())
    if any(row.get("abstraction", row.get("name")) in NAMES for row in manifest):
        raise RuntimeError("A Pocket entry already exists; inspect it before creating another revision.")
    reviewed = json.loads((ROOT / "generated-artifacts/pocket-v1-review/build-report.json").read_text())
    sources = (
        subprocess.check_output(["node", "-e",
            "process.stdout.write(require('./scripts/pocket_native_source').buildSource())"],
            cwd=ROOT).decode(),
        (ROOT / "simulator/cloomc/pocket_v1_named_values.cloomc").read_text(),
    )
    expected = {entry["name"]: entry["sourceSha256"] for entry in reviewed["candidates"]}
    for name, source in zip(NAMES, sources):
        if sha(source.encode()) != expected[name]:
            raise RuntimeError(f"{name}: source differs from the reviewed candidate.")
    before = namespace_snapshot()
    receipt = {"scope": "unassigned library revisions only", "artifacts": [],
               "namespaceBefore": before, "namespaceUnchanged": None}
    OUTPUT.mkdir(parents=True, exist_ok=True)

    def record():
        (OUTPUT / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")

    record()
    try:
        for name, source in zip(NAMES, sources):
            compiled = client.request("/api/compile",
                dict(source=source, language="javascript", tier=0))
            evidence = compiled["compiler_record"]
            metadata = dict(abstraction=name, language="javascript", content_type="code",
                artifact_only=True, grants=["E"], capabilities=compiled["capabilities"],
                submitted_source=None, original_source=source,
                source_required=True, save_variants=True,
                trust_origin=compiled["trust_origin"], compiler_record=evidence,
                compiler_identity=evidence["compiler_identity"],
                compiler_version=evidence["compiler_version"])
            candidate = dict(binary=compiled["words"], metadata=metadata)
            plan = client.request("/api/lumps/save-plan", candidate)
            intent = client.request("/api/lumps/approval-intent", dict(
                digest=plan["digest"], action=plan["action"], plan_id=plan["plan_id"],
                confirmation=True, approval=dict(grants=["E"], capability_type="inform")))
            metadata.update(save_plan_id=plan["plan_id"], approval_intent=intent["intent"])
            if plan.get("compiler_record"):
                metadata["compiler_record"] = plan["compiler_record"]
            candidate["binary"] = plan["final_binary"]
            saved = client.request("/api/lumps/save", candidate)
            item = {key: saved.get(key) for key in
                    ("filename", "token", "binary_hash", "lump_version")}
            item.update(name=name, sourceSha256=sha(source.encode()), verified=False)
            receipt["artifacts"].append(item)
            record()  # Preserve a successful first commit if the second fails.
            latest = client.request("/api/lumps/latest-primary/" + name)
            if (latest.get("source") != source or not latest.get("verified_bundle_source")
                    or latest.get("words") != plan["final_binary"]):
                raise RuntimeError(f"{name}: exact source/binary reopen check failed after save.")
            rows = client.request("/api/lumps/list?abstraction=" + name)
            entry = next(row for row in rows if row.get("filename") == saved["filename"])
            if entry.get("ns_slot") is not None or entry.get("boot_resident") is True:
                raise RuntimeError(f"{name}: saved entry is unexpectedly assigned/resident.")
            if entry.get("binary_valid") is not True:
                raise RuntimeError(f"{name}: catalog binary validation failed.")
            if entry.get("approved") is not True:
                raise RuntimeError(f"{name}: saved bytes lack normal library approval.")
            item.update(verified=True, unassigned=True,
                        variantBundle=entry.get("variant_bundle_id"))
            record()
            print(f"Saved and reopened {name}: {saved['filename']} (unassigned)", flush=True)
    finally:
        receipt["namespaceAfter"] = namespace_snapshot()
        receipt["namespaceUnchanged"] = before == receipt["namespaceAfter"]
        record()
        if not receipt["namespaceUnchanged"]:
            raise RuntimeError("Namespace/image snapshot changed; inspect before any further action.")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if not args.publish:
        parser.error("--publish and explicit owner approval are required")
    publish()
