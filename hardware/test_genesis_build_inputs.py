"""Offline candidate preflight: real elaboration, no vendor or board operations."""
import copy
import gc
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

from hardware import gen_rtlil
from hardware.genesis_build_inputs import capture_inputs, stage_inputs
from hardware.genesis_build_verify import BUILD_FILES, PROFILE, verify
from hardware.guarded_build_profile import GENESIS_NAME
from hardware.readiness import GENESIS_SOURCES, ROOT, WUKONG_SOURCES, source_fingerprint


def fake_export(monkeypatch, path, profile=None):
    def board(**kwargs):
        return SimpleNamespace(genesis_runtime=kwargs.get("genesis_runtime", False),
                               led=[None, None], **{name: None for name in (
                                   "clk", "rst_n", "uart_tx_pin", "uart_rx_pin",
                                   "sd_cs_n", "sd_clk", "sd_mosi", "sd_miso",
                                   "sd_card_detect_n")})

    def lower(_, destination, **kwargs):
        Path(destination).write_text("module church_wukong_xc7a100t(); endmodule\n")

    import hardware.wukong_top
    monkeypatch.setattr(hardware.wukong_top, "ChurchWukongXC7A100T", board)
    monkeypatch.setattr(gen_rtlil, "convert", lambda *a, **k: "module \\top\nend\n")
    monkeypatch.setattr(gen_rtlil, "_rtlil_to_verilog", lower)
    monkeypatch.setattr(gen_rtlil, "install_elaboration_caches", lambda: None)
    was_enabled = gc.isenabled()
    try:
        gen_rtlil.generate_rtlil_wukong(str(path), profile=profile)
    finally:
        if was_enabled:
            gc.enable()


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    path = tmp_path / "candidate"
    fake_export(monkeypatch, path)
    return path


@pytest.mark.parametrize("profile", [None, GENESIS_NAME])
def test_default_and_explicit_genesis_exports_stage_verified_inputs(tmp_path, monkeypatch, profile):
    path = tmp_path / "candidate"
    fake_export(monkeypatch, path, profile)
    record = verify(path)
    assert record["sourceFingerprint"] == source_fingerprint(GENESIS_SOURCES)
    assert set(record["sourceFilesSha256"]) == set(GENESIS_SOURCES)
    assert not record["releaseVerified"] and not record["synthesized"]
    assert not {"imageSha256", "expectedBootGuard", "runtime_image_words"} & record.keys()
    assert all(p.endswith(".py") and "/test_" not in p for p in GENESIS_SOURCES)
    assert "hardware/sd_spi.py" not in WUKONG_SOURCES
    assert "docs/phase-2/reload-evidence/candidate.bin" not in GENESIS_SOURCES
    assert not any(p.endswith((".bin", ".lump", ".json")) for p in GENESIS_SOURCES)
    portable = subprocess.run([sys.executable, str(path / "verify.py")],
                              capture_output=True, text=True)
    assert portable.returncode == 0, portable.stderr


def test_legacy_export_remains_separate(tmp_path, monkeypatch):
    import hardware.guarded_build_profile as profiles
    monkeypatch.setattr(profiles, "build_inputs", lambda profile: (
        dict(genesis_runtime=False), {"profile": "legacy-fixture"}))
    path = tmp_path / "legacy"
    fake_export(monkeypatch, path, "legacy-fixture")
    record = json.loads((path / "guarded-profile.json").read_text())
    assert record["profile"] == "legacy-fixture"
    assert "sourceFilesSha256" not in record
    assert not (path / "build.tcl").exists() and not (path / "source-snapshot").exists()
    text = (path / "church_wukong_xc7a100t.v").read_text()
    assert source_fingerprint(WUKONG_SOURCES) in text


@pytest.mark.parametrize("name", [
    "source-snapshot/hardware/sd_spi.py",
    "source-snapshot/hardware/direct_receive_window.py",
    "source-snapshot/docs/phase-2/cooperative-retry/candidate_memory.py",
    "source-snapshot/shared/namespace_header.py",
    *BUILD_FILES,
    "church_wukong_xc7a100t.v",
    "church_wukong_xc7a100t.il",
])
def test_mutated_or_missing_inputs_are_rejected(bundle, name):
    path = bundle / name
    original = path.read_bytes()
    path.write_bytes(original + b"\n# changed\n")
    with pytest.raises(ValueError):
        verify(bundle)
    path.unlink()
    with pytest.raises((OSError, ValueError)):
        verify(bundle)


@pytest.mark.parametrize("mutation", [
    "omit-source", "omit-sd-constraints", "wrong-profile", "image-pinned",
    "numeric-true", "release-claim", "stale-stamp", "wrong-rtl-header",
])
def test_self_consistent_metadata_hashes_do_not_bypass_profile_checks(bundle, mutation):
    path = bundle / "guarded-profile.json"
    record = json.loads(path.read_text())
    if mutation == "omit-source":
        record["sourceFilesSha256"].pop("hardware/sd_spi.py")
    elif mutation == "omit-sd-constraints":
        record["buildFilesSha256"].pop("genesis_wukong_v3_sd_candidate.xdc")
    elif mutation == "wrong-profile":
        record["profile"] = "new-layout-guarded-relative-nia-v1"
    elif mutation == "image-pinned":
        record["imageSha256"] = "0" * 64
    elif mutation == "numeric-true":
        record["startsEmpty"] = 1
    elif mutation == "release-claim":
        record["releaseVerified"] = True
    else:
        rtl = bundle / "church_wukong_xc7a100t.v"
        lines = rtl.read_text().splitlines()
        if mutation == "stale-stamp":
            lines[1] = "// CM-HARDWARE-SOURCES-SHA256: " + source_fingerprint(WUKONG_SOURCES)
        else:
            lines[0] = '// church-guarded-profile: {"profile": "legacy"}'
        raw = ("\n".join(lines) + "\n").encode()
        rtl.write_bytes(raw)
        record["generatedFilesSha256"][rtl.name] = hashlib.sha256(raw).hexdigest()
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        verify(bundle)


def test_input_change_during_export_cannot_be_frozen(tmp_path, monkeypatch):
    from hardware import genesis_build_inputs
    captured = capture_inputs()
    changed = copy.deepcopy(captured)
    changed["sourceFingerprint"] = "0" * 64
    monkeypatch.setattr(genesis_build_inputs, "capture_inputs", lambda: changed)
    with pytest.raises(ValueError, match="changed during export"):
        stage_inputs(tmp_path / "not-created", captured)
    assert not (tmp_path / "not-created").exists()


def test_real_production_elaboration_closure_is_fully_declared():
    program = r"""
import gc,json,sys
from pathlib import Path
from amaranth.back import rtlil
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_build_inputs import capture_inputs
from hardware.guarded_build_profile import GENESIS_NAME,build_inputs
from hardware.wukong_top import ChurchWukongXC7A100T
install_elaboration_caches();gc.disable();capture_inputs()
kwargs,_=build_inputs(GENESIS_NAME);top=ChurchWukongXC7A100T(**kwargs)
rtlil.convert(top,ports=[top.clk,top.rst_n,*top.led,top.uart_tx_pin,top.uart_rx_pin,
 top.sd_cs_n,top.sd_clk,top.sd_mosi,top.sd_miso,top.sd_card_detect_n],emit_src=False)
root=Path.cwd();files=set()
for module in sys.modules.values():
 filename=getattr(module,"__file__",None)
 if filename:
  path=Path(filename).resolve()
  if path.is_relative_to(root):
   relative=path.relative_to(root).as_posix()
   if relative.startswith(("hardware/","docs/","shared/","server/")):
    files.add(relative)
print(json.dumps(sorted(files)))
"""
    result = subprocess.run([sys.executable, "-c", program], cwd=ROOT,
                            capture_output=True, text=True, timeout=180, check=True)
    observed = set(json.loads(result.stdout))
    assert not observed - set(GENESIS_SOURCES), sorted(observed - set(GENESIS_SOURCES))
    assert {"hardware/genesis_sd.py", "hardware/sd_spi.py",
            "docs/phase-2/cooperative-retry/candidate_direct_memory.py"} <= observed
    assert "server/app.py" not in observed
    assert len(set(GENESIS_SOURCES)) == len(GENESIS_SOURCES)


@pytest.mark.parametrize("failure", [
    "", "extra-port", "wrong-pin", "wrong-direction", "disabled-drc",
    "warning-drc", "verification", "incomplete-run", "routed-drc",
    "negative-timing", "missing-timing",
])
def test_candidate_tcl_selects_constraints_and_fails_closed_without_vendor_tools(bundle, failure):
    tcl = shutil.which("tclsh")
    assert tcl, "Tcl interpreter is required for offline candidate script tests"
    pins = dict(clk="M21", rst_n="M6", led0="G21", led1="G20",
                uart_tx_pin="E3", uart_rx_pin="F3", sd_clk="L4", sd_mosi="J8",
                sd_miso="M5", sd_cs_n="J6", sd_card_detect_n="N6")
    harness = r"""
set failure {%s}
set pins [dict create %s]
set trace {}
set clock_checks 0
set argv {}
rename source real_source
proc source {path} {
 if {[file tail $path] eq "guarded_25mhz_clock_checks.tcl"} {
  proc assert_25mhz_clocks {} {incr ::clock_checks}
 } else {uplevel 1 [list real_source $path]}
}
proc exec {args} {
 if {$::failure eq "verification"} {error "REJECT: verifier"}
 return "offline verifier stub"
}
proc create_project {args} {lappend ::trace project}
proc set_param {args} {}
proc add_files {args} {lappend ::trace [lindex $args end]}
proc set_property {args} {
 if {[lindex $args 0] eq "file_type"} {
  if {[lrange $args 1 end] ne {SystemVerilog church_wukong_xc7a100t.v}} {
   error "Incorrect generated-RTL language selection"
  }
  lappend ::trace SYSTEMVERILOG
 }
}
proc get_files {args} {return [lindex $args end]}
proc current_fileset {} {return sources}
proc update_compile_order {args} {}
proc get_ports {args} {
 if {[lindex $args end] eq "*"} {
  set names [dict keys $::pins]
  if {$::failure eq "extra-port"} {lappend names unknown}
  return $names
 }
 return [lindex $args end]
}
proc get_drc_checks {name} {return $name}
proc get_runs {name} {return $name}
proc get_property {key object} {
 switch $key {
  NAME {return $object}
  PACKAGE_PIN {
   if {$::failure eq "wrong-pin" && $object eq "sd_miso"} {return Z99}
   return [dict get $::pins $object]
  }
  IOSTANDARD {return LVCMOS33}
  DIRECTION {
   if {$::failure eq "wrong-direction" && $object eq "sd_miso"} {return OUT}
   if {$object in {clk rst_n uart_rx_pin sd_miso sd_card_detect_n}} {return IN}
   return OUT
  }
  IS_ENABLED {return [expr {$::failure ne "disabled-drc"}]}
  SEVERITY {
   if {$::failure eq "warning-drc"} {return Warning}
   return Error
  }
  PROGRESS {
   if {$::failure eq "incomplete-run"} {return "90%%"}
   return "100%%"
  }
  default {
   if {$::failure eq "negative-timing"} {return -0.1}
   if {$::failure eq "missing-timing"} {return ""}
   return 0.0
  }
 }
}
foreach command {wait_on_run open_run close_design report_utilization
                 report_timing_summary report_drc write_checkpoint} {
 proc $command {args} {}
}
proc launch_runs {args} {
 if {[lsearch -exact $::trace SYSTEMVERILOG] < 0} {
  error "RTL language must be selected before synthesis"
 }
}
proc get_drc_violations {args} {
 if {$::failure eq "routed-drc"} {return violation}
 return {}
}
proc write_bitstream {args} {lappend ::trace BITSTREAM}
set failed [catch {source {%s}} message]
puts "RESULT=$failed"
puts "TRACE=$trace"
puts "CLOCK_CHECKS=$clock_checks"
puts "MESSAGE=$message"
""" % (failure, " ".join(f"{k} {v}" for k, v in pins.items()), bundle / "build.tcl")
    result = subprocess.run([tcl], input=harness, text=True, capture_output=True, check=True)
    assert f"RESULT={int(bool(failure))}" in result.stdout, result.stdout + result.stderr
    if failure:
        assert "BITSTREAM" not in result.stdout
    else:
        assert "BITSTREAM" in result.stdout and "CLOCK_CHECKS=2" in result.stdout
        assert "SYSTEMVERILOG" in result.stdout
        for filename in ("church_wukong_xc7a100t.v", "wukong_xc7a100t.xdc",
                         "genesis_wukong_v3_sd_candidate.xdc"):
            assert filename in result.stdout
    text = (bundle / "build.tcl").read_text()
    assert not any(command in text for command in (
        "connect_hw_server", "open_hw_manager", "program_hw_devices", "write_cfgmem"))
