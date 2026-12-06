"""One normal compile/save/bind attempt, confined to a disposable library.

The first incompatibility is a result, not permission to change another input.
No hardware, live namespace save, substitute GTs or instruction edits.
"""
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from server import named_diagnostic_namespaces as diagnostic
from server.offline_preparation import offline_backend
from server.portability_evidence import compare
from server.namespace_binding_report import binding_report
from server.lump_approvals import write_approvals


def _response(response, operation, expected):
    data = response.get_json()
    if response.status_code != expected:
        raise ValueError(f"{operation}: HTTP {response.status_code}: {data}")
    return data


def _save(client, compiled, source):
    record = compiled["compiler_record"]
    metadata = dict(abstraction="test.Requester", language="english",
                    content_type="code", artifact_only=True,
                    capabilities=compiled["capabilities"], submitted_source=None,
                    original_source=source,
                    trust_origin=compiled["trust_origin"], compiler_record=record,
                    compiler_identity=record["compiler_identity"],
                    compiler_version=record["compiler_version"])
    plan = _response(client.post("/api/lumps/save-plan", json=dict(
        binary=compiled["words"], metadata=metadata)), "Save plan", 201)
    intent = _response(client.post("/api/lumps/approval-intent", json=dict(
        digest=plan["digest"], action=plan["action"], plan_id=plan["plan_id"],
        confirmation=True, approval=dict(grants=["E"], capability_type="inform"))),
        "Private approval intent", 201)
    metadata.update(compiler_record=plan.get("compiler_record", record),
                    save_plan_id=plan["plan_id"], approval_intent=intent["intent"])
    payload = dict(binary=plan["final_binary"], metadata=metadata)
    response = client.post("/api/lumps/save", json=payload)
    if response.status_code == 200:
        return _response(response, "Private save", 200)
    review = _response(response, "Private save review", 428)
    return _response(client.post("/api/lumps/save", json=payload, headers={
        "X-Change-Confirmation": review["change_confirmation"]["id"],
    }), "Private save", 200)


def run():
    namespace = diagnostic.identifier(0)
    view = diagnostic.inspect(namespace)
    reference = diagnostic.slot_artifact(namespace, 10)
    # Seed only the disposable library's bookkeeping, never copy or alter live
    # library selections. All other executable inputs remain exact image bytes.
    with TemporaryDirectory(prefix="requester-trial-seed-") as temporary:
        seed = Path(temporary)
        (seed / "manifest.json").write_text("[]")
        write_approvals(str(seed / "approvals.json"), {})
        (seed / "ns-state.json").write_text('{"abstractions":[]}')
        with offline_backend(seed) as backend:
            directory = Path(backend.LUMPS_DIR)
            with backend.app.app_context():
                response = backend.app.make_response(backend._compile_development_source(dict(
                    source=reference["source_snapshot"], language="english", tier=0)))
                compiled = _response(response, "Normal compiler", 200)
            if not compiled.get("ok"):
                raise ValueError(f"Normal compiler rejected source: {compiled.get('errors')}")
            with backend.app.test_client() as client:
                saved = _save(client, compiled, reference["source_snapshot"])
            filename = saved.get("filename") or saved["lump"]
            raw = (directory / filename).read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            report = compare(directory, namespace, 10, filename, sha)
            placement = dict(slot=10, name="test.Requester", kind="lump", sequence=3,
                             selection=dict(filename=filename, binaryHash=sha,
                                            token=saved["token"], revision=1))
            # Supply other executables only as their exact retained image bodies,
            # not as fabricated trusted portable artifacts.
            rows = [placement]
            for row in view["rows"]:
                if row["slot"] == 10 or row["kind"] == "namespace-reference":
                    continue
                item = dict(slot=row["slot"], name=row["name"], sequence=row["sequence"],
                            kind=row["kind"], address=row["location"],
                            limit=row["limit"])
                if row["kind"] == "lump":
                    original = diagnostic.slot_artifact(namespace, row["slot"])
                    original_raw = struct.pack(f">{len(original['words'])}I", *original["words"])
                    original_name = original["filename"]
                    (directory / original_name).write_bytes(original_raw)
                    item["selection"] = dict(filename=original_name,
                        binaryHash=hashlib.sha256(original_raw).hexdigest(),
                        token=original["token"], revision=1)
                rows.append(item)
            bound = binding_report(dict(rows=rows), directory, diagnostic.IMAGE_HASH, bind_now=True)
            requested = next(item for item in bound["lists"] if item["slot"] == 10)
            unchanged = (directory / filename).read_bytes() == raw
            if not unchanged:
                raise ValueError("Normal binding modified the portable artifact")
            report.update(
                format="church.requester-portable-trial/v1",
                allowedChanges=["Only test.Requester portable packaging and its explicit private binding attempt."],
                portableOriginalUnchanged=unchanged,
                compileSave=dict(state="passed", method="Normal trusted compiler and save-plan/review/save routes in disposable backend",
                                 sourceSha256=reference["source_sha256"]),
                binding=requested,
                otherBindings=[dict(slot=i["slot"], status=i["status"], reason=i.get("reason"))
                               for i in bound["lists"] if i["slot"] != 10],
                execution=dict(state="not tested", reason="No complete admitted candidate image; no instruction executed."),
                hardware=dict(commandsSent=0, state="not tested"),
                frozenReferenceImage=diagnostic.IMAGE_HASH,
                untestedClaims=["Offline execution", "Cross-FPGA portability", "Lazy loading of this complete artifact",
                                "Live RAM state", "Physical execution"],
            )
            # Do not synthesize a placed image if the ordinary binder cannot
            # resolve the frozen destination. Also report measured layout bounds.
            requester_row = next(row for row in view["rows"] if row["slot"] == 10)
            start = requester_row["byteAddress"]
            end = start + len(raw)
            overlaps = [dict(slot=row["slot"], name=row["name"], byteAddress=row["byteAddress"])
                        for row in view["rows"] if row["slot"] != 10
                        and row["kind"] in ("lump", "thread", "data")
                        and row.get("byteAddress") is not None
                        and start < row["byteAddress"] + row.get("sizeBytes", 0)
                        and row["byteAddress"] < end]
            report["placement"] = dict(startByte=start, endByte=end, overlaps=overlaps,
                                       state="blocked" if overlaps else "fits")
            report["state"] = "blocked" if requested["status"] != "bound" or overlaps else "prepared"
            unresolved = [row["name"] for row in requested["rows"] if row["status"] != "bound"]
            report["firstIncompatibility"] = (
                ("Normal destination binding left unresolved references: " + ", ".join(unresolved) +
                 ". No aliases, names, grants or other artifacts were changed.")
                if unresolved else requested.get("reason") if requested["status"] != "bound" else
                "Complete portable allocation overlaps existing assigned objects; moving them is outside this milestone."
                if overlaps else None)
            report["representations"].append(dict(name="Offline one-LUMP trial", state=report["state"],
                reason=report["firstIncompatibility"] or "Binding and placement checked; execution not tested."))
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    result = run()
    output.parent.mkdir(parents=True, exist_ok=True)
    # Evidence is generated only by this explicit offline command, not by a GET.
    with output.open("x") as target:
        json.dump(result, target, indent=2, sort_keys=True)
        target.write("\n")
    print(json.dumps({key: result[key] for key in ("state", "firstIncompatibility", "placement")}, indent=2))
