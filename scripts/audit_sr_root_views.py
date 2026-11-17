#!/usr/bin/env python3
"""Read-only design inventory. Never imports the server or certifies native access."""
import argparse
import hashlib
import json
from pathlib import Path


def read_copy(directory, expected_name):
    directory = Path(directory)
    metadata = json.loads((directory / "metadata.json").read_text())
    raw = (directory / "design.json").read_bytes()
    design = json.loads(raw)
    if metadata.get("name") != expected_name:
        raise ValueError(f"Expected explicitly selected copy {expected_name}")
    count = design.get("slotCount")
    if type(count) is not int or count < 4 or count & (count - 1):
        raise ValueError("Invalid Namespace slot count")
    rows = design.get("rows")
    if not isinstance(rows, list):
        raise ValueError("Missing design rows")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid design row")
        slot = row.get("slot")
        if type(slot) is not int or not 0 <= slot < count or slot in seen:
            raise ValueError("Invalid or duplicate local slot")
        seen.add(slot)
    return {
        "name": expected_name,
        "source": str(directory / "design.json"),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "designProfile": metadata.get("profile"),
        "slotCount": count,
        "rows": rows,
    }


def audit(boot_directory, application_directory):
    candidate_path = Path(__file__).resolve().parents[1] / "docs/phase-2/sr-inspection-binding-review.json"
    boot_target = json.loads(candidate_path.read_text())["approvedTarget"]["bootSlotCount"]
    if type(boot_target) is not int or boot_target < 4 or boot_target & (boot_target - 1):
        raise ValueError("Invalid approved Boot.Services planning slot count")
    names = ("Boot.Services", "AliceMallory.Application")
    copies = [read_copy(boot_directory, names[0]),
              read_copy(application_directory, names[1])]
    views, findings, sources = [], [], []
    for copy in copies:
        name = copy["name"]
        rows = copy["rows"]
        sources.append({k: v for k, v in copy.items() if k != "rows"})
        def flag(code, detail):
            findings.append({"namespace": name, "code": code, "detail": detail})
        if name == names[0] and copy["slotCount"] != boot_target:
            flag("BOOT_SLOT_COUNT_DRIFT",
                 f"Approved Boot.Services planning budget has {boot_target} slots; saved copy differs.")
        self_rows = [r for r in rows if r["slot"] == 1 and r.get("kind") == "namespace"]
        if len(self_rows) != 1 or self_rows[0].get("name") != name:
            flag("SELF_IDENTITY_UNRECONCILED", "Self-entry is not reconciled with the selected design name.")
        peer = names[1] if name == names[0] else names[0]
        # Presence of a label would still NOT establish a valid peer binding.
        if not any(r.get("name") == peer for r in rows):
            flag("PEER_ROW_NOT_DECLARED", f"No row names the required peer {peer}.")
        legacy = [r.get("name") for r in rows
                  if r.get("name") in ("ide.PkVerify", "ide.MintCleaner")]
        if legacy:
            flag("LEGACY_ROWS", ", ".join(legacy))
        views.append({
            "namespace": name, "subject": "Namespace table",
            "objectWords": copy["slotCount"] * 4,
            "nativeBinding": None, "physicalOrderVerified": False,
        })
        for row in rows:
            if row.get("kind") != "thread":
                continue
            words = row.get("words")
            known = type(words) is int and words > 18
            if not known:
                flag("THREAD_EXTENT_UNRESOLVED", f"Slot {row['slot']} lacks a usable declared extent.")
            views.append({
                "namespace": name, "subject": row.get("name"), "slot": row["slot"],
                "objectWords": words if known else None,
                # These are read-set requirements, not a hardware grant or
                # evidence that the runtime header actually has this geometry.
                "requiredHeaderWords": [0, 17],
                "requiredHomes": [words - 12, words] if known else None,
                "liveFrameRange": None, "nativeGeometryVerified": False,
                "nativeBinding": None,
            })
        flag("NATIVE_BINDING_UNPROVEN",
             "Design rows do not establish admitted R views, Namespace provenance or safe current cache state.")
    return {
        "status": "BLOCKED_NATIVE_BINDINGS",
        "nativeReady": False,
        "scope": "Explicitly selected saved design copies only; not an admitted image or a runtime scan.",
        "sources": sources, "requiredViews": views, "findings": findings,
        "uncoveredClasses": [
            "Live cached authority and its validated discard/inspection path",
            "Capability-bearing storage beyond the declared Thread rows",
            "Maintenance-grant confinement and asynchronous writers",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boot-copy", required=True, type=Path)
    parser.add_argument("--application-copy", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    # Never let a report replace an input or any file inside the saved copies.
    output = args.output.resolve()
    for source in (args.boot_copy.resolve(), args.application_copy.resolve()):
        if output == source or source in output.parents:
            parser.error("Report output must be outside both saved design copies")
        for filename in ("metadata.json", "design.json"):
            input_file = source / filename
            if output == input_file.resolve() or (
                    output.exists() and input_file.exists() and output.samefile(input_file)):
                parser.error("Report output must not replace an input through an alias")
    try:
        report = audit(args.boot_copy, args.application_copy)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(str(error))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{report['status']}: {len(report['requiredViews'])} required table/Thread views; "
          f"{len(report['findings'])} findings. No saved design changed.")
    return 2  # Inventory is never itself admission or a successful safety proof.


if __name__ == "__main__":
    raise SystemExit(main())
