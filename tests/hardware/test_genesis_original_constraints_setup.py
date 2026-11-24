"""Exercise the unchanged original XDCs with initially empty timing context."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

WORKSPACE = Path(__file__).resolve().parents[2]
ROOT = WORKSPACE / "generated-artifacts/genesis-bitstream-original-constraints-2026-11-24"
spec = importlib.util.spec_from_file_location(
    "previous_bitstream_setup_tests", Path(__file__).with_name("test_genesis_bitstream_trial_setup.py"))
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)


def harness():
    stub = previous.harness()
    stub = stub.replace("set sim_actual [dict create]",
                        "set sim_actual [dict create]\nset sim_clock_loaded 0")
    stub = stub.replace("proc get_clocks {args} {", '''proc get_clocks {args} {
    global sim_clock_loaded
    if {!$sim_clock_loaded} {return {}}
''')
    start = stub.index("proc read_xdc {name}")
    end = stub.index("proc get_drc_checks", start)
    stub = stub[:start] + '''proc read_xdc {name} {
    global fail
    if {$name ni {wukong_xc7a100t.xdc genesis_wukong_v3_sd_candidate.xdc}} {
        error "Unexpected constraint file"
    }
    record load:$name
    if {$fail eq "missing_baseline" && $name eq "wukong_xc7a100t.xdc"} {return}
    if {$fail eq "missing_sd" && $name eq "genesis_wukong_v3_sd_candidate.xdc"} {return}
    source $name
}
proc create_clock {args} {
    global sim_clock_loaded fail
    if {$args ne "-add -name sys_clk_pin -period 20.00 -waveform {0 10} clk"} {
        error "Unexpected authored clock"
    }
    if {$sim_clock_loaded} {error "Duplicate primary clock"}
    record original_clock
    if {$fail ne "missing_clock"} {set sim_clock_loaded 1}
}
proc set_false_path {args} {
    if {$args ni {{-from rst_n} {-from uart_rx_pin}}} {
        error "Unexpected exception"
    }
    record exception:$args
}
''' + stub[end:]
    return stub


@unittest.skipUnless((ROOT / "profile.json").is_file(),
                     "Requires locally prepared original-constraint engineering trial")
class OriginalConstraintsTests(unittest.TestCase):
    def execute(self, failure="none"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("implement.tcl", "clock_guard.tcl", "wukong_xc7a100t.xdc",
                         "genesis_wukong_v3_sd_candidate.xdc"):
                (root / name).write_bytes((ROOT / name).read_bytes())
            (root / "stub.tcl").write_text(harness())
            result = subprocess.run(["tclsh", "stub.tcl", failure], cwd=root,
                                    capture_output=True, text=True, timeout=10)
            files = {p.name: p.read_text() for p in root.iterdir() if p.is_file()}
            return result, files

    def test_original_files_create_missing_clock_and_only_original_exceptions(self):
        result, files = self.execute()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("CLOCKS_BEFORE_ORIGINAL_XDC=\n", result.stdout)
        self.assertIn("CLOCKS_AFTER_ORIGINAL_XDC=sys_clk user_clk feedback_clk", result.stdout)
        self.assertIn("experimental-genesis.bit", files)
        self.assertEqual(files["commands.txt"].splitlines(), [
            "load:wukong_xc7a100t.xdc", "original_clock",
            "exception:-from rst_n", "exception:-from uart_rx_pin",
            "load:genesis_wukong_v3_sd_candidate.xdc",
            "opt", "place", "route", "checkpoint", "bit"])
        self.assertIn("DRC_POLICY_AFTER rule=NSTD-1 enabled=1 severity=Error", result.stdout)
        self.assertIn("DRC_POLICY_AFTER rule=UCIO-1 enabled=1 severity=Error", result.stdout)

    def test_missing_or_bad_context_and_failed_stages_block_generation(self):
        for failure in ("missing_clock", "missing_baseline", "missing_sd", "pins", "clock",
                        "severity", "disabled", "config", "opt", "place", "route",
                        "checkpoint", "bit", "negative", "no_timing", "drc"):
            with self.subTest(failure=failure):
                result, files = self.execute(failure)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("experimental-genesis.bit", files)
                self.assertNotIn("IMPLEMENTATION_TRIAL_COMPLETE", result.stdout.splitlines())

    def test_clock_reports_survive_the_clock_guard_failure(self):
        result, files = self.execute("missing_clock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Board input: expected exactly one clock", result.stderr)
        self.assertIn("input-clocks.txt", files)
        self.assertIn("input-exceptions.txt", files)
        self.assertNotIn("opt", files["commands.txt"].splitlines())

    def test_exact_pinned_controls_reject_additional_clock_or_constraint_load(self):
        code = '''
import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]);sys.path.insert(0,str(root))
from control_policy import validate_implementation
profile=json.loads((root/'profile.json').read_text())
for n,d in profile['payloadSha256'].items():
 assert hashlib.sha256((root/n).read_bytes()).hexdigest()==d
for n,d in profile['originalConstraintFiles'].items():
 assert profile['oldHashes'][n]==d
text=(root/'implement.tcl').read_text()
forbidden=('read_xdc','set_property','write_bitstream','create_clock','set_false_path','exec')
validate_implementation(text,forbidden)
for extra in ('\\nread_xdc extra.xdc','\\ncreate_clock -period 80 clk',
              '\\nset_false_path -from sd_miso','\\nset_property SEVERITY Warning NSTD-1'):
 try:validate_implementation(text+extra,forbidden)
 except AssertionError:pass
 else:raise AssertionError('Additional command admitted')
assert profile['bitstreamAuthorized'] and not profile['boardOperationsAuthorized']
assert profile['maximumSeconds']==5400 and profile['workerThreads']==2
'''
        result = subprocess.run([sys.executable, "-c", code, str(ROOT)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
