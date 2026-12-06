"""Explicit isolated packaging attempt; GET only reads retained evidence.

No binder, reservation, initialization, runtime, or physical operation.
"""
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import zlib

from server.offline_preparation import offline_backend
from server.portability_evidence import sections

ROOT = Path(__file__).parent / "heap-counter-review"
FORMAT = "church.heap-counter-packaging/v1"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def response_data(response, expected, operation):
    data = response.get_json()
    if response.status_code != expected:
        raise ValueError(f"{operation}: HTTP {response.status_code}: {data}")
    return data


def validate_artifact(report):
    artifact = report["artifact"]
    from server.lump_file import unpack_lump
    raw = bytes.fromhex(artifact["fileHex"])
    decoded = unpack_lump(raw)
    words = struct.pack(f">{len(artifact['words'])}I", *artifact["words"])
    layout = sections(artifact["words"])
    costs = {key: {"words": len(value["words"]), "bytes": 4*len(value["words"])}
             for key, value in layout["sections"].items()}
    if (sha(raw) != artifact["fileSha256"] or sha(decoded) != artifact["binarySha256"]
            or words != decoded or layout != artifact["layout"]
            or costs != artifact["costs"] or artifact["totalBytes"] != len(decoded)
            or artifact["storedBytes"] != len(raw) or artifact["totalWords"]*4 != len(decoded)
            or sum(c["bytes"] for c in costs.values()) != len(decoded)
            or layout["header"]["allocationWords"] != artifact["totalWords"]
            or json.loads(layout["embeddedAPI"]) != artifact["api"]):
        raise ValueError("Counter binary evidence integrity failed")
    source_frame = layout["sections"]["embeddedSource"]["words"]
    if not source_frame:
        raise ValueError("Counter full source frame missing")
    packed = struct.pack(f">{len(source_frame)-1}I", *source_frame[1:])[:source_frame[0]]
    if layout["embeddedSource"]["encoding"] == "raw-deflate":
        packed = zlib.decompress(packed, -15)
    if packed.decode() != report["source"]:
        raise ValueError("Counter embedded source differs from reviewed source")
    contract = artifact["api"]["symbolic_binding"]
    from server.named_tuples import symbols
    symbols(contract["tuples"], layout["header"]["instructionWords"], artifact["words"])
    if (artifact["api"]["name"] != "heap.counter" or contract["owner"] != "heap.counter"
            or any(layout["sections"]["clist"]["words"])
            or any(artifact["words"][s["word_offset"]] != 0xF7000000 for s in contract["calls"])):
        raise ValueError("Counter portable references were changed or localized")
    record = report["compileSave"]["compilerRecord"]
    if record["binary_hash"] != artifact["binarySha256"] or record["source_hash"] != report["sourceSha256"]:
        raise ValueError("Counter compiler provenance identities differ")


def _attempt():
    """Use the ordinary trusted compiler/save routes in an empty private library."""
    source = (ROOT / "counter.cloomc").read_text()
    report = dict(
        format=FORMAT, state="blocked", source=source,
        sourceSha256=sha(source.encode()), artifact=None,
        compileSave=dict(state="not tested"), firstBlocker=None,
        contract=dict(
            name="heap.counter",
            context="heap is the active Thread CR5 context, not a fixed global data object.",
            api={"Advance": {"input": "No caller-supplied state",
                             "output": "DR1 status (0 success, nonzero failure); DR2 scalar"}},
            helper={"name": "diagnostic.Helper.Check", "state": "unbound",
                    "input": "DR2 scalar", "output": "DR1 status; DR2 unchanged scalar"},
            heap={"name": "Count", "type": "U32", "words": 1, "initial": 0},
            lifetime="One prepared session. Initialize once only during explicit fresh-session preparation, never inspection or method entry.",
            trust="Future Left/Right reservations share one Thread trust domain; named reservations are not security fences.",
            limits="Small values only; re-entry, overflow, teardown/reuse and interruption semantics need review before execution.",
        ),
        execution={"state": "not tested", "reason": "Packaging only; no native or host-emulated execution."},
        destination={"state": "unbound", "localGTsInserted": 0, "addressesInserted": 0},
        hardware={"state": "not tested", "commandsSent": 0},
        unchanged={"liveLibrary": True, "namespaceSelections": True,
                   "historicalRequester": True},
        ramInitialized=False,
        operations=[],
    )
    with TemporaryDirectory(prefix="heap-counter-seed-") as tmp:
        seed = Path(tmp)
        for name, value in (("manifest.json", []),
                            ("ns-state.json", {"abstractions": []})):
            (seed / name).write_text(json.dumps(value))
        from server.lump_approvals import write_approvals
        write_approvals(str(seed / "approvals.json"), {})
        with offline_backend(seed) as backend:
            with backend.app.app_context():
                response = backend.app.make_response(backend._compile_development_source(
                    dict(source=source, language="javascript", tier=2)))
                compiled = response_data(response, 200, "Trusted compiler")
            report["operations"].append({"operation": "trusted compile", "http": 200})
            if not compiled.get("ok"):
                report["firstBlocker"] = {"operation": "trusted compile", "diagnostic": compiled}
                return report
            report["compileSave"] = dict(state="compiled, not saved",
                                        compilerRecord=compiled["compiler_record"],
                                        warnings=compiled.get("warnings", []))
            record = compiled["compiler_record"]
            metadata = dict(abstraction="heap.counter", language="javascript",
                            content_type="code", artifact_only=True,
                            capabilities=compiled["capabilities"], original_source=source,
                            submitted_source=source, trust_origin=compiled["trust_origin"],
                            compiler_record=record, compiler_identity=record["compiler_identity"],
                            compiler_version=record["compiler_version"])
            with backend.app.test_client() as client:
                def post(url, payload, expected, headers=None):
                    response = client.post(url, json=payload, headers=headers or {})
                    report["operations"].append({"operation": url, "http": response.status_code})
                    data = response.get_json()
                    if response.status_code != expected:
                        report["firstBlocker"] = dict(operation=url, http=response.status_code,
                                                      diagnostic=data)
                        return None
                    return data

                plan = post("/api/lumps/save-plan", dict(binary=compiled["words"], metadata=metadata), 201)
                if plan is None:
                    return report
                intent = post("/api/lumps/approval-intent", dict(
                    digest=plan["digest"], action=plan["action"], plan_id=plan["plan_id"],
                    confirmation=True, approval=dict(grants=["E"], capability_type="inform")), 201)
                if intent is None:
                    return report
                metadata.update(compiler_record=plan.get("compiler_record", record),
                                save_plan_id=plan["plan_id"], approval_intent=intent["intent"])
                payload = dict(binary=plan["final_binary"], metadata=metadata)
                response = client.post("/api/lumps/save", json=payload)
                report["operations"].append({"operation": "/api/lumps/save", "http": response.status_code})
                if response.status_code == 428:
                    review = response.get_json()
                    saved = post("/api/lumps/save", payload, 200, {
                        "X-Change-Confirmation": review["change_confirmation"]["id"]})
                elif response.status_code == 200:
                    saved = response.get_json()
                else:
                    report["firstBlocker"] = dict(operation="/api/lumps/save",
                        http=response.status_code, diagnostic=response.get_json())
                    return report
                if saved is None:
                    return report
            filename = saved.get("filename") or saved["lump"]
            raw = (Path(backend.LUMPS_DIR) / filename).read_bytes()
            # Retain exact transport bytes and decoded canonical words separately.
            from server.lump_file import unpack_lump
            decoded = unpack_lump(raw)
            words = list(struct.unpack(f">{len(decoded)//4}I", decoded))
            layout = sections(words)
            api = json.loads(layout["embeddedAPI"])
            report.update(state="packaged", artifact=dict(
                filename=filename, fileSha256=sha(raw), binarySha256=sha(decoded),
                fileHex=raw.hex(), words=words, totalWords=len(words), totalBytes=len(decoded),
                storedBytes=len(raw), api=api, layout=layout,
                costs={key: {"words": len(value["words"]), "bytes": 4*len(value["words"])}
                       for key, value in layout["sections"].items()}))
            report["compileSave"].update(state="passed",
                method="Ordinary trusted compiler, save-plan, approval-intent and save in disposable backend")
            if not backend._verify_compiler_attestation(
                    record, sha(decoded), words, (words[0] >> 10) & 8191, words[0] & 255):
                raise ValueError("Saved Counter differs from trusted compiler attestation")
            report["compileSave"]["attestationVerifiedBeforeDisposal"] = True
            validate_artifact(report)
    return report


def protected_snapshot():
    """Digest live inputs without importing the serving app or revealing contents."""
    server = Path(__file__).parent
    paths = sorted(p for p in (server / "lumps").rglob("*") if p.is_file())
    paths += [server / "boot-config.json"]
    inventory = {str(p.relative_to(server)): sha(p.read_bytes()) if p.exists() else None
                 for p in paths}
    return {"files": len(inventory), "sha256": sha(json.dumps(inventory, sort_keys=True).encode())}


def run():
    before = protected_snapshot()
    report = _attempt()
    after = protected_snapshot()
    if before != after:
        raise ValueError("Live library or saved configuration changed during isolated packaging; discard evidence")
    report["unchanged"]["measurement"] = dict(before=before, after=after,
        scope="All files under the live library, including Namespace selections and historical artifacts, plus saved boot configuration")
    return report


def retained():
    """Validate retained byte identities without importing or running the compiler."""
    report = json.loads((ROOT / "evidence.json").read_text())
    if report["format"] != FORMAT or sha(report["source"].encode()) != report["sourceSha256"]:
        raise ValueError("Counter source evidence integrity failed")
    if report["source"] != (ROOT / "counter.cloomc").read_text():
        raise ValueError("Counter source differs from retained attempt")
    artifact = report["artifact"]
    if artifact:
        validate_artifact(report)
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    result = run()
    with output.open("x") as target:
        json.dump(result, target, indent=2, sort_keys=True)
        target.write("\n")
    print(json.dumps({key: result[key] for key in ("state", "firstBlocker")}, indent=2))
