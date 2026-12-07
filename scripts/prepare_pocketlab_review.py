"""Create the explicitly requested PocketLab copy through normal IDE routes.

Selects frozen saved inputs, saves and attempts binding for review only.
Does not compile, publish LUMPs, prepare/activate an image or operate hardware.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from publish_pocket_library import Client, namespace_snapshot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "generated-artifacts/pocketlab"
INPUTS = (
    ("example.PocketV1", "example.PocketV1.1.dca1d286.lump",
     "89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36"),
    ("calculator.Pocket", "calculator.Pocket.1.cb5251ef.lump",
     "a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544"),
)


def create():
    client = Client("https://" + os.environ["REPLIT_DEV_DOMAIN"] + ":5000")
    copies = client.request("/api/namespace/design-copies")["copies"]
    if any(c["name"].casefold() == "pocketlab" for c in copies):
        raise RuntimeError("PocketLab already exists; inspect it rather than overwrite it.")
    before = namespace_snapshot()
    library = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
               for p in (ROOT / "server/lumps").iterdir()
               if p.is_file() and (p.suffix == ".lump" or p.name in ("manifest.json", "approvals.json"))}
    selections = []
    for name, filename, digest in INPUTS:
        rows = client.request("/api/lumps/list?abstraction=" + name)
        selected = next((r for r in rows if r.get("filename") == filename), None)
        if (not selected or selected.get("binary_hash") != digest or
                not selected.get("approved") or not selected.get("binary_valid")):
            raise RuntimeError(f"{name}: exact approved saved input is unavailable.")
        selections.append(dict(filename=filename, binaryHash=digest,
                               token=selected["token"], revision=1))
    original = client.request("/api/namespace/design-v1")
    copied = client.request("/api/namespace/design-copies", dict(
        profile="ascending", sourceId="", fingerprint=original["fingerprint"], name="PocketLab"))
    identifier = copied["copy"]["id"]
    OUT.mkdir(parents=True, exist_ok=True)
    receipt = dict(name="PocketLab", designId=identifier, originalSnapshot=before,
                   prepared=False, activated=False, hardwareCommands=0)
    (OUT / "creation.json").write_text(json.dumps(receipt, indent=2) + "\n")
    path = "/api/namespace/design-v1?profile=ascending&design=" + identifier
    current = client.request(path)
    document = dict(format=current["document"]["format"], capacityWords=16384,
        slotCount=64, outputProfile="api", rows=[
            dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
            dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident", sequence=0, words=1024),
            *[dict(slot=slot, name=name, kind="lump", policy="Resident", sequence=0,
                   boot=slot == 3, selection=selection,
                   authoring={"kind": "assigned-artifact"})
              for slot, ((name, _, _), selection) in enumerate(zip(INPUTS, selections), 3)]
        ])
    saved = client.request(path, dict(fingerprint=current["fingerprint"],
        document=document, bind=True), method="PUT")
    (OUT / "saved-review.json").write_text(json.dumps(saved, indent=2) + "\n")
    after = namespace_snapshot()
    unchanged = all(after.get(name) == digest for name, digest in before.items())
    library_after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in (ROOT / "server/lumps").iterdir()
                     if p.is_file() and (p.suffix == ".lump" or p.name in ("manifest.json", "approvals.json"))}
    if not unchanged or library_after != library:
        raise RuntimeError("Existing Namespace/image/library state changed; inspect before continuing.")
    receipt.update(existingNamespacesUnchanged=True, libraryUnchanged=True,
                   fingerprint=saved["fingerprint"],
                   bindingStatus=saved["bindingReport"]["status"])
    (OUT / "creation.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print("Created PocketLab", identifier)
    for item in saved["bindingReport"]["lists"]:
        print(item["name"], item["status"], item.get("reason"))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    if not parser.parse_args().create:
        parser.error("--create and explicit owner approval are required")
    create()
