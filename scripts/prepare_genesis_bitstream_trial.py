"""Prepare one experimental BIT attempt from the retained synthesis checkpoint.

Preparation is local. The existing finite runner owns remote launch and cleanup.
Previous attempts, source, clocks and physical constraint files remain immutable.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

WORKSPACE = Path(__file__).resolve().parents[1]
PREVIOUS = WORKSPACE / "generated-artifacts/genesis-implementation-trial-constrained-2026-11-24"
ROOT = WORKSPACE / "generated-artifacts/genesis-bitstream-attempt-2026-11-24"

ORIGINAL_CONSTRAINTS = '''mark_phase inspecting_clock_context
puts "CLOCKS_BEFORE_ORIGINAL_XDC=[get_clocks -quiet]"
mark_phase loading_original_constraints
read_xdc wukong_xc7a100t.xdc
read_xdc genesis_wukong_v3_sd_candidate.xdc
puts "CLOCKS_AFTER_ORIGINAL_XDC=[get_clocks -quiet]"
report_clocks -file input-clocks.txt
report_exceptions -file input-exceptions.txt
'''

SETUP = '''mark_phase restoring_project_context
# Restore only settings explicitly present in the original project flow.
foreach {property expected} {
    CFGBVS VCCO CONFIG_VOLTAGE 3.3
    BITSTREAM.CONFIG.SPI_BUSWIDTH 4 BITSTREAM.CONFIG.CONFIGRATE 33
} {
    puts "PROJECT_CONFIG_BEFORE property=$property actual=[get_property $property [current_design]] expected=$expected"
    set_property $property $expected [current_design]
    set actual [get_property $property [current_design]]
    puts "PROJECT_CONFIG_AFTER property=$property actual=$actual expected=$expected"
    if {[string is double -strict $expected]} {
        if {![string is double -strict $actual] || $actual != $expected} {
            error "Project configuration mismatch: $property expected=$expected actual=$actual"
        }
    } elseif {$actual ne $expected} {
        error "Project configuration mismatch: $property expected=$expected actual=$actual"
    }
}
foreach rule {NSTD-1 UCIO-1} {
    set check [get_drc_checks -quiet $rule]
    if {[llength $check] != 1} {error "Required DRC rule missing: $rule"}
    puts "DRC_POLICY_BEFORE rule=$rule enabled=[get_property IS_ENABLED $check] severity=[get_property SEVERITY $check]"
    set_property SEVERITY Error $check
    puts "DRC_POLICY_AFTER rule=$rule enabled=[get_property IS_ENABLED $check] severity=[get_property SEVERITY $check]"
}
'''

BIT = '''mark_phase qualifying_bitstream_attempt
set setupSlack [slack_or_null max]
set holdSlack [slack_or_null min]
puts "BITSTREAM_GATE errors=$errors critical=$critical setupSlack=$setupSlack holdSlack=$holdSlack"
if {$errors != 0 || $critical != 0} {
    error "Bitstream blocked by routed DRC: errors=$errors criticalWarnings=$critical"
}
if {$setupSlack eq "null" || $holdSlack eq "null"} {
    error "Bitstream blocked: setup or hold timing evidence missing"
}
if {$setupSlack < 0 || $holdSlack < 0} {
    error "Bitstream blocked by negative timing: setup=$setupSlack hold=$holdSlack"
}
mark_phase writing_bitstream
# Experimental only: external SD timing and whole-design equivalence remain open.
write_bitstream experimental-genesis.bit
'''


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError("Unexpected retained control context: " + before[:100])
    return text.replace(before, after, 1)


def main(original_constraints=False):
    global ROOT
    failed_bitstream = ROOT
    if original_constraints:
        ROOT = WORKSPACE / "generated-artifacts/genesis-bitstream-original-constraints-2026-11-24"
    ROOT.mkdir(exist_ok=False)
    receipt_path = PREVIOUS / "results/receipt.json"
    assert sha(receipt_path) == "f23ae9525b75ff0062e8ee8164d57f55adf5ecb32276f0f3396c61d08efc458a"
    previous_receipt = json.loads(receipt_path.read_text())
    profile = json.loads((PREVIOUS / "profile.json").read_text())
    assert sha(PREVIOUS / "profile.json") == previous_receipt["profileSha256"]
    assert previous_receipt["originalRunUnchanged"] is True
    for name, info in previous_receipt["files"].items():
        assert sha(PREVIOUS / "results" / name) == info["sha256"]
    for name, digest in profile["payloadSha256"].items():
        assert sha(PREVIOUS / name) == digest
    if original_constraints:
        latest_receipt = failed_bitstream / "results/receipt.json"
        assert sha(latest_receipt) == "c27c8aa4a3500f7b5d9fb3ba6d07f6592cca86239c3047601cbb7929d380d2e9"
        latest = json.loads(latest_receipt.read_text())
        assert latest["originalRunUnchanged"] is True and latest["bitstreamGenerated"] is False
        latest_profile = json.loads((failed_bitstream / "profile.json").read_text())
        assert sha(failed_bitstream / "profile.json") == latest["profileSha256"]
        for name, info in latest["files"].items():
            assert sha(failed_bitstream / "results" / name) == info["sha256"]
        for name, digest in latest_profile["payloadSha256"].items():
            assert sha(failed_bitstream / name) == digest
        receipt_path = latest_receipt
    frozen = WORKSPACE / "generated-artifacts/genesis-candidate-preflight-2026-11-23-sv"
    expected = json.loads((WORKSPACE / "generated-artifacts/genesis-export-experiment-2026-11-24/export-summary.json").read_text())["frozenInputs"]
    assert {str(p.relative_to(frozen)): sha(p) for p in frozen.rglob("*") if p.is_file()} == expected
    inputs = WORKSPACE / "generated-artifacts/genesis-corrected-init-vendor-check-2026-11-24/inputs"
    for name in ("wukong_xc7a100t.xdc", "genesis_wukong_v3_sd_candidate.xdc"):
        assert sha(inputs / name) == profile["oldHashes"][name]
        if original_constraints:
            shutil.copyfile(inputs / name, ROOT / name)
    baseline = (inputs / "wukong_xc7a100t.xdc").read_text()
    for setting in ("CFGBVS", "CONFIG_VOLTAGE", "BITSTREAM.CONFIG.SPI_BUSWIDTH", "BITSTREAM.CONFIG.CONFIGRATE"):
        assert "set_property " + setting in baseline
    for name in ("clock_guard.tcl", "custody.py", "deferred-implementation.xdc"):
        shutil.copyfile(PREVIOUS / name, ROOT / name)

    text = (PREVIOUS / "implement.tcl").read_text()
    if original_constraints:
        text = replace_once(text, "mark_phase loading_deferred_constraints\nread_xdc deferred-implementation.xdc\n",
                            ORIGINAL_CONSTRAINTS)
    text = replace_once(text, "mark_phase checking_constraints\n", SETUP + "mark_phase checking_constraints\n")
    text = replace_once(text, '''        set check [get_drc_checks $rule]
        if {![get_property IS_ENABLED $check] || [get_property SEVERITY $check] ne "Error"} {
            error "Required default Error-severity rule is missing or downgraded: $rule"
        }''', '''        set check [get_drc_checks -quiet $rule]
        if {[llength $check] != 1} {error "Required DRC rule missing: $rule"}
        set enabled [get_property IS_ENABLED $check]
        set severity [get_property SEVERITY $check]
        puts "DRC_POLICY_VALIDATE rule=$rule enabled=$enabled severity=$severity expectedEnabled=1 expectedSeverity=Error"
        if {!$enabled || $severity ne "Error"} {
            error "Required DRC policy mismatch: rule=$rule enabled=$enabled severity=$severity"
        }''')
    text = replace_once(text, "write_checkpoint routed-design.dcp\n", "write_checkpoint routed-design.dcp\n" + BIT)
    (ROOT / "implement.tcl").write_text(text)

    # Keep the original denylist; admit only these exact restoration/BIT blocks.
    shutil.copyfile(PREVIOUS / "control_policy.py", ROOT / "baseline_policy.py")
    policy = ('from baseline_policy import validate_guard, validate_implementation as baseline_validate\n'
              f'SETUP = {SETUP!r}\nBIT = {BIT!r}\n'
              'def validate_implementation(text, forbidden):\n'
              '    for block in (SETUP, BIT):\n'
              '        assert text.count(block) == 1, "Changed approved setup/BIT block"\n'
              '        text = text.replace(block, "", 1)\n'
              '    baseline_validate(text, forbidden)\n')
    if original_constraints:
        policy = replace_once(policy, '    baseline_validate(text, forbidden)\n',
            f'    original = {ORIGINAL_CONSTRAINTS!r}\n'
            '    assert text.count(original) == 1, "Changed original-constraint loading block"\n'
            '    text = text.replace(original, "read_xdc deferred-implementation.xdc\\n", 1)\n'
            '    baseline_validate(text, forbidden)\n')
    (ROOT / "control_policy.py").write_text(policy)
    outcome = (PREVIOUS / "trial_outcome.py").read_text().replace(
        "def classify_vendor(", "def classify_implementation(")
    outcome += '''

def classify_vendor(code, console, checkpoint_exists, bitstream_exists):
    status, error = classify_implementation(code, console, checkpoint_exists)
    if error:
        return status, error
    if not bitstream_exists:
        return "implementation-failed", "Bitstream missing after successful vendor exit"
    return "bitstream-complete", None
'''
    (ROOT / "trial_outcome.py").write_text(outcome)
    supervisor = (PREVIOUS / "supervise.py").read_text()
    supervisor = replace_once(supervisor,
        '("synthesisAuthorized", "bitstreamAuthorized", "boardOperationsAuthorized"))',
        '("synthesisAuthorized", "boardOperationsAuthorized"))\n        assert profile["bitstreamAuthorized"] is True')
    supervisor = replace_once(supervisor,
        '(ROOT / "routed-design.dcp").is_file())',
        '(ROOT / "routed-design.dcp").is_file(),\n                                        (ROOT / "experimental-genesis.bit").is_file() and (ROOT / "experimental-genesis.bit").stat().st_size > 0)')
    supervisor = replace_once(supervisor, '''        artifact = ROOT / "routed-design.dcp"
        if artifact.exists():
            artifacts["routed-design.dcp"] = {"sha256": sha(artifact), "bytes": artifact.stat().st_size,
                                              "transferred": False}''', '''        for name in ("routed-design.dcp", "experimental-genesis.bit"):
            artifact = ROOT / name
            if artifact.exists():
                artifacts[name] = {"sha256": sha(artifact), "bytes": artifact.stat().st_size,
                                   "transferred": False}''')
    supervisor = replace_once(supervisor, '"bitstreamGenerated": False',
        '"bitstreamGenerated": (ROOT / "experimental-genesis.bit").is_file() and (ROOT / "experimental-genesis.bit").stat().st_size > 0')
    supervisor = replace_once(supervisor, 'return 0 if status == "implementation-complete" else 1',
                              'return 0 if status == "bitstream-complete" else 1')
    (ROOT / "supervise.py").write_text(supervisor)
    runner = (PREVIOUS / "run.py").read_text()
    runner = replace_once(runner, '("synthesisPerformed", "bitstreamGenerated", "boardOperationsPerformed"))',
                           '("synthesisPerformed", "boardOperationsPerformed"))')
    runner = replace_once(runner, '                operation["status"] = receipt["status"]',
        '''                if receipt["status"] == "bitstream-complete":
                    assert receipt["bitstreamGenerated"] is True
                    item = receipt["remoteArtifacts"]["experimental-genesis.bit"]
                    assert 0 < item["bytes"] <= profile["maximumArtifactBytes"]
                    target = results / "experimental-genesis.bit"
                    connection.scp(connection.host + ":" + remote + "/experimental-genesis.bit", str(target))
                    assert target.stat().st_size == item["bytes"] and sha(target) == item["sha256"]
                operation["status"] = receipt["status"]''')
    (ROOT / "run.py").write_text(runner)
    profile.update({
        "schema": "church.genesis-experimental-bitstream/v1",
        "authorization": 'Owner asked "can we try to make a bitstream??": one fresh bounded experimental implementation and BIT attempt from the retained checkpoint, restoring original project configuration and stronger DRC policy. No resynthesis, pin/clock changes, extra timing exceptions, DRC downgrades, board operations or automatic retry.',
        "bitstreamAuthorized": True,
        "maximumArtifactBytes": 16 * 1024**2,
        "previousAttemptReceiptSha256": sha(receipt_path),
        "frozenReferencesVerified": len(expected),
    })
    if original_constraints:
        profile["authorization"] = (
            "Owner selected Run with original constraints: one fresh 5400-second, two-thread "
            "experimental implementation and BIT attempt using both exact unchanged original "
            "XDC files. No resynthesis, constraint edits, additional exceptions, DRC downgrades, "
            "board operations or automatic retry.")
        profile["originalConstraintFiles"] = {
            name: sha(ROOT / name) for name in
            ("wukong_xc7a100t.xdc", "genesis_wukong_v3_sd_candidate.xdc")}
    names = ("implement.tcl", "clock_guard.tcl", "custody.py", "supervise.py",
             "deferred-implementation.xdc", "control_policy.py", "baseline_policy.py", "trial_outcome.py")
    if original_constraints:
        names += ("wukong_xc7a100t.xdc", "genesis_wukong_v3_sd_candidate.xdc")
    profile["payloadSha256"] = {name: sha(ROOT / name) for name in names}
    (ROOT / "profile.json").write_text(json.dumps(profile, indent=2) + "\n")
    # The current request is the authorization. Do not reuse an earlier record.
    (ROOT / "launch-authorization.json").write_text(json.dumps({
        "approved": True, "profileSha256": sha(ROOT / "profile.json"),
        "authorizationSource": ("Owner selected Run with original constraints" if original_constraints
                                else "Current user request to try making a bitstream"),
        "boardOperationsAuthorized": False,
    }, indent=2) + "\n")
    print("PREPARED", ROOT, "profileSha256=" + sha(ROOT / "profile.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-constraints", action="store_true")
    main(parser.parse_args().original_constraints)
