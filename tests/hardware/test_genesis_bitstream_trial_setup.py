"""Offline tests of the exact fresh checkpoint-to-BIT controls, no vendor calls."""
import ast
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

WORKSPACE = Path(__file__).resolve().parents[2]
ROOT = WORKSPACE / "generated-artifacts/genesis-bitstream-attempt-2026-11-24"
PREVIOUS = WORKSPACE / "generated-artifacts/genesis-implementation-trial-constrained-2026-11-24"


def harness():
    tree = ast.parse((PREVIOUS / "test_setup.py").read_text())
    stub = next(ast.literal_eval(n.value) for n in tree.body
                if isinstance(n, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "STUB" for t in n.targets))
    stub = stub.replace("set sim_actual [dict create]", '''set sim_actual [dict create]
set sim_rules [dict create NSTD-1 {Critical Warning} UCIO-1 Warning]
set sim_config [dict create CFGBVS UNSET CONFIG_VOLTAGE UNSET BITSTREAM.CONFIG.SPI_BUSWIDTH UNSET BITSTREAM.CONFIG.CONFIGRATE UNSET]''')
    stub = stub.replace("global sim_actual fail", "global sim_actual fail sim_rules sim_config")
    stub = stub.replace("        NAME {return $object}", '''        CFGBVS -
        CONFIG_VOLTAGE -
        BITSTREAM.CONFIG.SPI_BUSWIDTH -
        BITSTREAM.CONFIG.CONFIGRATE {return [dict get $sim_config $key]}
        NAME {return $object}''')
    stub = stub.replace("IS_ENABLED {return 1}", 'IS_ENABLED {return [expr {$fail ne "disabled"}]}')
    stub = stub.replace("proc get_clocks {args} {", '''proc get_clocks {args} {
    global fail
    if {$fail eq "absent_clock"} {return {}}
''')
    stub = stub.replace('SEVERITY {if {$fail eq "severity"} {return Warning};return Error}',
                        'SEVERITY {return [dict get $sim_rules $object]}')
    stub = stub.replace("SLACK {return 0.25}",
                        'SLACK {if {$fail eq "negative"} {return -0.25};return 0.25}')
    stub = stub.replace("    global sim_actual\n", '''    global sim_actual sim_rules sim_config fail
    set key [lindex $args 0]
    if {$key eq "SEVERITY"} {
        if {$fail ne "severity"} {dict set sim_rules [lindex $args 2] [lindex $args 1]}
        return
    }
    if {[dict exists $sim_config $key]} {
        if {$fail ne "config"} {dict set sim_config $key [lindex $args 1]}
        return
    }
''')
    stub = stub.replace("proc get_drc_checks {name} {return $name}",
                        "proc get_drc_checks {args} {return [lindex $args end]}")
    stub = stub.replace("proc get_drc_violations {args} {return {}}", '''proc get_drc_violations {args} {
    global fail
    if {$fail eq "drc"} {return violation}
    return {}
}''')
    stub = stub.replace("proc get_timing_paths {args} {return timing_path}", '''proc get_timing_paths {args} {
    global fail
    if {$fail eq "no_timing"} {return {}}
    return timing_path
}''')
    stub = stub.replace("source implement.tcl", '''proc write_bitstream {name} {
    record bit
    set f [open $name w];puts $f experimental;close $f
}
source implement.tcl''')
    return stub


@unittest.skipUnless((ROOT / "profile.json").is_file() and (PREVIOUS / "test_setup.py").is_file(),
                     "Requires the retained local engineering trial bundle; never starts a vendor job")
class BitstreamSetupTests(unittest.TestCase):
    def execute(self, failure="none"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("implement.tcl", "clock_guard.tcl", "deferred-implementation.xdc"):
                (root / name).write_bytes((ROOT / name).read_bytes())
            (root / "stub.tcl").write_text(harness())
            result = subprocess.run(["tclsh", "stub.tcl", failure], cwd=root,
                                    text=True, capture_output=True, timeout=10)
            files = {p.name: p.read_text() for p in root.iterdir() if p.is_file()}
            return result, files

    def test_rebuilds_incomplete_project_context_before_implementation(self):
        result, files = self.execute()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DRC_POLICY_BEFORE rule=NSTD-1 enabled=1 severity=Critical Warning", result.stdout)
        self.assertIn("DRC_POLICY_AFTER rule=NSTD-1 enabled=1 severity=Error", result.stdout)
        self.assertIn("PROJECT_CONFIG_BEFORE property=CFGBVS actual=UNSET", result.stdout)
        self.assertIn("PROJECT_CONFIG_AFTER property=CFGBVS actual=VCCO", result.stdout)
        self.assertEqual(files["commands.txt"].splitlines(),
                         ["load", "opt", "place", "route", "checkpoint", "bit"])
        self.assertIn("experimental-genesis.bit", files)
        self.assertEqual(json.loads(files["phase.json"])["phase"], "complete")

    def test_unsafe_context_and_stage_failures_never_generate_bitstream(self):
        for failure in ("missing", "pins", "clock", "absent_clock", "severity", "disabled",
                        "config", "opt", "place", "route", "checkpoint", "bit"):
            with self.subTest(failure=failure):
                result, files = self.execute(failure)
                self.assertNotEqual(result.returncode, 0, failure)
                self.assertNotIn("experimental-genesis.bit", files)
                self.assertNotIn("IMPLEMENTATION_TRIAL_COMPLETE", result.stdout.splitlines())

    def test_bad_or_missing_timing_and_drc_block_bitstream(self):
        for failure in ("negative", "no_timing", "drc"):
            with self.subTest(failure=failure):
                result, files = self.execute(failure)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Bitstream blocked", result.stderr)
                self.assertIn("routed-design.dcp", files)
                self.assertNotIn("bit", files["commands.txt"].splitlines())
                self.assertNotIn("experimental-genesis.bit", files)

    def test_pinned_payloads_and_restricted_policy(self):
        sys.path.insert(0, str(ROOT))
        try:
            from control_policy import validate_implementation
            from trial_outcome import classify_vendor
            from hashlib import sha256
            profile = json.loads((ROOT / "profile.json").read_text())
            for name, digest in profile["payloadSha256"].items():
                self.assertEqual(sha256((ROOT / name).read_bytes()).hexdigest(), digest)
            forbidden = ("read_xdc", "set_property", "write_bitstream", "create_clock",
                         "set_false_path", "exec", "write_cfgmem", "program_hw_devices")
            text = (ROOT / "implement.tcl").read_text()
            validate_implementation(text, forbidden)
            for suffix in ("\nset_property SEVERITY Warning [get_drc_checks NSTD-1]",
                           "\nwrite_bitstream second.bit", "\nset_false_path -from clk"):
                with self.assertRaises(AssertionError):
                    validate_implementation(text + suffix, forbidden)
            for marker in ('puts "IMPLEMENTATION_TRIAL_COMPLETE"', '# IMPLEMENTATION_TRIAL_COMPLETE'):
                self.assertNotEqual(classify_vendor(0, marker, True, True)[0], "bitstream-complete")
            self.assertNotEqual(classify_vendor(0, "IMPLEMENTATION_TRIAL_COMPLETE", True, False)[0],
                                "bitstream-complete")
            self.assertIn("first failure", classify_vendor(
                1, "ERROR: first failure\nIMPLEMENTATION_TRIAL_COMPLETE", True, True)[1])
        finally:
            sys.path.remove(str(ROOT))


if __name__ == "__main__":
    unittest.main()
