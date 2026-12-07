"""Admit only PocketLab's exact saved selection to private simulation.

No installed image, Namespace document, LUMP library or hardware is changed.
The emitted private candidate is not an FPGA-ready/released image.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from publish_pocket_library import Client, namespace_snapshot

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server.symbolic_binding import embedded, validate

OUT = Path("generated-artifacts/pocketlab")


def qualify():
    before = namespace_snapshot()
    receipt = json.loads((OUT / "creation.json").read_text())
    client = Client("https://" + os.environ["REPLIT_DEV_DOMAIN"] + ":5000")
    suffix = "?design=" + receipt["designId"]
    document = client.request("/api/namespace/design-v1?profile=ascending&design=" + receipt["designId"])
    expected = {
        "example.PocketV1": "89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36",
        "calculator.Pocket": "a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544",
    }
    assert {r["name"]: r["selection"]["binaryHash"] for r in document["document"]["rows"]
            if r["kind"] == "lump"} == expected
    review = client.request("/api/simulation/design/ascending/prepare" + suffix,
                            dict(namespaceFingerprint=document["fingerprint"]))
    assert review["hardwareCertified"] is False
    ids = {key: review[key] for key in ("preparationId", "configurationHash")}
    approved = client.request("/api/simulation/design/ascending/approve" + suffix, ids)
    assert approved["approved"] is True and approved["imageHash"] == review["imageHash"]
    active = client.request("/api/simulation/design/ascending/activate" + suffix, ids)
    assert active["activated"] is True and active["hardwareCertified"] is False
    assert active["imageHash"] == review["imageHash"]
    import struct
    raw = struct.pack(f"<{len(active['words'])}I", *active["words"])
    assert hashlib.sha256(raw).hexdigest() == review["imageHash"]
    # The normal frontend uses this same record and image constructor.
    private = dict(words=active["words"], slotCount=review["slotCount"],
                   imageHash=review["imageHash"], designId=receipt["designId"],
                   sourceFingerprint=document["fingerprint"], hardwareCertified=False)
    (OUT / "private-simulation.json").write_text(json.dumps(private) + "\n")
    result = subprocess.run(["node", "scripts/replay_pocketlab_image.cjs"], check=False)
    diagnosis = json.loads((OUT / "qualification.json").read_text())
    fault = diagnosis.get("firstFault") or {}
    history = fault.get("instrHistory") or []
    if history and fault.get("faultRawWord") == 0xF7000000:
        slot = fault["faultingAbstractionSlot"]
        physical = history[-1]["physicalPC"]
        relative = physical - active["words"][slot * 4]
        inspection = client.request("/api/namespace/design-v1?profile=ascending&binding_preview=1&design="
                                    + receipt["designId"])
        item = next(i for i in inspection["bindingReport"]["lists"] if i["slot"] == slot)
        contract = validate(embedded(item["sourceWords"]), words=item["sourceWords"])
        site = next((s for s in contract.get("tuples", {}).get("accesses", [])
                     if s["word_offset"] == relative), None)
        if site and active["words"][physical] == item["boundWords"][relative] == 0xF7000000:
            diagnosis["sourceCorrelation"] = dict(
                abstraction=item["name"], filename=item["filename"],
                sourceHash=item["sourceHash"], derivativeHash=item["derivativeHash"],
                instructionWordOffset=relative, tupleAccess=site,
                basis="Exact source contract, saved binding and admitted image agree",
                reason="Unprepared Thread/local-instance CR5 tuple relocation")
            (OUT / "qualification.json").write_text(json.dumps(diagnosis, indent=2) + "\n")
            print("First fault correlated to saved tuple access:", diagnosis["sourceCorrelation"])
    assert namespace_snapshot() == before
    return result.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate", action="store_true")
    if not parser.parse_args().simulate:
        parser.error("--simulate and explicit owner approval are required")
    raise SystemExit(qualify())
