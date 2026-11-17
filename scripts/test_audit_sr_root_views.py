import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from audit_sr_root_views import audit


class RootInventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.boot = Path(self.tmp.name) / "boot"
        self.app = Path(self.tmp.name) / "application"
        for directory, name in [(self.boot, "Boot.Services"), (self.app, "AliceMallory.Application")]:
            directory.mkdir()
            (directory / "metadata.json").write_text(json.dumps({"name": name, "profile": "ascending"}))
            (directory / "design.json").write_text(json.dumps({
                "slotCount": 16, "rows": [
                    {"slot": 1, "kind": "namespace", "name": name},
                    {"slot": 2, "kind": "thread", "name": "Boot.Thread", "words": 256},
                ]}))

    def change(self, fn):
        path = self.boot / "design.json"
        data = json.loads(path.read_text())
        fn(data)
        path.write_text(json.dumps(data))

    def test_namespace_qualified_inventory_never_certifies(self):
        before = {p: p.read_bytes() for p in Path(self.tmp.name).rglob("*.json")}
        report = audit(self.boot, self.app)
        self.assertFalse(report["nativeReady"])
        roots = [v for v in report["requiredViews"] if v.get("slot") == 2]
        self.assertEqual(len(roots), 2)
        self.assertNotEqual(roots[0]["namespace"], roots[1]["namespace"])
        self.assertEqual(roots[0]["requiredHomes"], [244, 256])
        self.assertTrue(all(v["nativeBinding"] is None for v in report["requiredViews"]))
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_duplicate_local_slot_rejected(self):
        self.change(lambda d: d["rows"].append(copy.deepcopy(d["rows"][1])))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            audit(self.boot, self.app)

    def test_wrong_copy_rejected(self):
        with self.assertRaisesRegex(ValueError, "explicitly selected"):
            audit(self.app, self.boot)

    def test_legacy_slot_count_flagged_without_rewriting(self):
        self.change(lambda d: d.update(slotCount=64))
        report = audit(self.boot, self.app)
        self.assertIn("BOOT_SLOT_COUNT_DRIFT", [f["code"] for f in report["findings"]])
        self.assertEqual(report["sources"][0]["slotCount"], 64)

    def test_slot_drift_uses_tracked_planning_budget(self):
        candidate = Path(__file__).resolve().parents[1] / "docs/phase-2/sr-inspection-binding-review.json"
        target = json.loads(candidate.read_text())["approvedTarget"]["bootSlotCount"]
        self.change(lambda d: d.update(slotCount=target))
        report = audit(self.boot, self.app)
        self.assertNotIn("BOOT_SLOT_COUNT_DRIFT", [f["code"] for f in report["findings"]])
        self.assertFalse(report["nativeReady"])
        other_count = target * 2
        self.change(lambda d: d.update(slotCount=other_count))
        report = audit(self.boot, self.app)
        drift = next(f for f in report["findings"] if f["code"] == "BOOT_SLOT_COUNT_DRIFT")
        self.assertIn(f"{target} slots", drift["detail"])

    def test_candidate_budget_arithmetic_does_not_certify_bindings(self):
        path = Path(__file__).resolve().parents[1] / "docs/phase-2/sr-inspection-binding-review.json"
        candidate = json.loads(path.read_text())
        core = candidate["bootSlotBudgetLowerBound"]
        support = candidate["bootSupportViewPlanningAllowance"]
        views = candidate["peerThreadBindingRequirements"]
        peer_count = sum(v["inspectionNamespace"] == candidate["approvedTarget"]["bootNamespace"]
                         for v in views)
        subtotal = (core["metadataSelfAndStarter"] + core["reciprocalNamespace"]
                    + len(core["services"]) + len(core["hardwareViews"]) + peer_count)
        self.assertEqual(subtotal, core["minimumEntriesBeforeSupportViews"])
        self.assertEqual(peer_count, core["peerThreadViews"])
        self.assertEqual(core["targetEntries"], candidate["approvedTarget"]["bootSlotCount"])
        self.assertEqual(core["fitsTarget"], subtotal <= core["targetEntries"])
        self.assertEqual(len(support["views"]), support["provisionalAdditionalEntries"])
        accounted = subtotal + len(support["views"])
        self.assertEqual(accounted, support["provisionalAccountedEntries"])
        self.assertEqual(core["targetEntries"] - accounted,
                         support["uncommittedContingencyEntries"])
        self.assertIsNone(support["declaredFreeEntries"])
        self.assertFalse(support["completeInventory"])
        self.assertFalse(candidate["nativeReady"])
        self.assertFalse(candidate["importableNamespaceDesign"])
        self.assertTrue(all(v["permissions"] == "R" and v["localSlot"] is None
                            and v["physicalBinding"] is None for v in views))

    def test_unknown_thread_extent_stays_unknown(self):
        self.change(lambda d: d["rows"][1].pop("words"))
        report = audit(self.boot, self.app)
        root = next(v for v in report["requiredViews"] if v.get("slot") == 2)
        self.assertIsNone(root["requiredHomes"])
        self.assertFalse(root["nativeGeometryVerified"])

    def test_cli_cannot_overwrite_input_or_hardlink(self):
        source = self.boot / "design.json"
        before = source.read_bytes()
        alias = Path(self.tmp.name) / "report.json"
        os.link(source, alias)
        for output in (source, alias):
            result = subprocess.run([
                sys.executable, str(Path(__file__).with_name("audit_sr_root_views.py")),
                "--boot-copy", str(self.boot), "--application-copy", str(self.app),
                "--output", str(output),
            ], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 2)
            self.assertIn("Report output must", result.stderr)
            self.assertEqual(source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
