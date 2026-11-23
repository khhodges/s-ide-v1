"""Review consistency only: no RTL generation, vendor tools or board access."""
import ast
import json
from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
REVIEW = json.loads((ROOT / "docs/reviews/artix7-sd-pin-review.json").read_text())
PIN_MAP = {
    "sd_clk": ("L4", 34, 5, "output"),
    "sd_mosi": ("J8", 35, 3, "output"),
    "sd_miso": ("M5", 34, 7, "input"),
    "sd_cs_n": ("J6", 35, 2, "output"),
    "sd_card_detect_n": ("N6", 34, 9, "input"),
}


def tree(relative):
    return ast.parse((ROOT / relative).read_text())


@pytest.mark.parametrize("port,expected", PIN_MAP.items())
def test_schematic_pin_proposal(port, expected):
    row, = [s for s in REVIEW["signals"] if s["port"] == port]
    assert (row["pin"], row["bank"], row["socketPin"], row["direction"]) == expected
    assert row["ioStandard"] == "LVCMOS33"


def test_proposal_covers_exactly_the_existing_exported_sd_signals():
    signals = {s["port"] for s in REVIEW["signals"]}
    assert len(REVIEW["signals"]) == len(signals) == 5
    assert signals == PIN_MAP.keys()
    top = tree("hardware/wukong_top.py")
    declared = {
        target.attr for node in ast.walk(top) if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Attribute) and target.attr.startswith("sd_")
        and isinstance(target.value, ast.Name) and target.value.id == "self"
    }
    assert declared == signals
    exporter = tree("hardware/gen_rtlil.py")
    guarded = [
        node for node in ast.walk(exporter) if isinstance(node, ast.If)
        and isinstance(node.test, ast.Attribute)
        and ast.unparse(node.test) == "top.genesis_runtime"
    ]
    assert len(guarded) == 1
    exported = {
        node.attr for node in ast.walk(guarded[0]) if isinstance(node, ast.Attribute)
        and node.attr.startswith("sd_")
    }
    assert exported == signals


def test_pin_uniqueness_and_preserved_active_assignments():
    occupied = {}
    xdc = (ROOT / "hardware/wukong_xc7a100t.xdc").read_text()
    for properties, port in re.findall(
            r"set_property\s+-dict\s+\{([^}]+)\}\s+"
            r"\[get_ports\s+\{\s*(\w+)\s*\}\]", xdc):
        pin = re.search(r"\bPACKAGE_PIN\s+(\w+)", properties)
        if pin:
            assert port not in occupied
            occupied[port] = pin[1]
    assert occupied == REVIEW["preservedPorts"]
    proposed = [row["pin"] for row in REVIEW["signals"]]
    reserved = [row["pin"] for row in REVIEW["reservedHighImpedance"]]
    assert len(set(proposed + reserved)) == 7
    assert not set(proposed + reserved) & set(occupied.values())
    assert {r["net"]: (r["pin"], r["socketPin"])
            for r in REVIEW["reservedHighImpedance"]} == {
                "DAT1": ("M7", 8), "DAT2": ("H6", 1)}
    assert occupied["uart_tx_pin"] == "E3" and occupied["uart_rx_pin"] == "F3"


def test_review_does_not_claim_polarity_or_physical_qualification():
    assert REVIEW["status"] == "owner-approved-candidate-pin-bindings"
    assert REVIEW["cardDetect"]["insertionPolarity"] == "unverified"
    assert REVIEW["cardDetect"]["rtlAssumption"] == "active-low"
    assert REVIEW["timing"]["status"] == "not-qualified"
    assert REVIEW["authorization"] == {
        "candidatePinBindingsApproved": True,
        "adoptedIntoActiveXDC": False,
        "synthesisAuthorized": False,
        "boardOperationAuthorized": False,
        "savedApplicationChangesAuthorized": False,
    }
    assert REVIEW["schematic"]["sheet"] == 6
    assert re.fullmatch("[0-9a-f]{64}", REVIEW["schematic"]["sha256"])


def test_candidate_overlay_contains_only_the_five_approved_pin_assignments():
    candidate = REVIEW["candidateConstraints"]
    assert candidate["automaticallySelectedByBuild"] is True
    assert candidate["baselinePath"] == "hardware/wukong_xc7a100t.xdc"
    assert candidate["path"] == "hardware/genesis_wukong_v3_sd_candidate.xdc"
    commands = [
        line.strip() for line in (ROOT / candidate["path"]).read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    actual = {}
    for command in commands:
        match = re.fullmatch(
            r"set_property -dict \{ PACKAGE_PIN (\w+) IOSTANDARD (LVCMOS33) \} "
            r"\[get_ports \{ (\w+) \}\];", command)
        assert match, f"Unexpected command outside pin-only approval: {command}"
        pin, standard, port = match.groups()
        assert port not in actual, f"Duplicate candidate assignment: {port}"
        actual[port] = (pin, standard)
    assert actual == {
        row["port"]: (row["pin"], row["ioStandard"]) for row in REVIEW["signals"]
    }
    assert len(commands) == 5
    from hardware.genesis_build_verify import BUILD_FILES
    assert candidate["path"] in BUILD_FILES.values()
    assert candidate["baselinePath"] in BUILD_FILES.values()


def test_documented_rates_match_production_spi_defaults_and_genesis_clock():
    timing = REVIEW["timing"]
    cls, = [n for n in tree("hardware/sd_spi.py").body
            if isinstance(n, ast.ClassDef) and n.name == "SDSPIByte"]
    init, = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__"]
    defaults = {arg.arg: ast.literal_eval(value)
                for arg, value in zip(init.args.kwonlyargs, init.args.kw_defaults)}
    assert defaults["init_divider"] == timing["initializationDivider"] == 128
    assert defaults["transfer_divider"] == timing["transferDivider"] == 4
    from hardware.guarded_build_profile import GENESIS_NAME, build_inputs
    kwargs, record = build_inputs(GENESIS_NAME)
    assert kwargs["clk_freq"] == record["clockHz"] == timing["executionClockHz"]
    assert kwargs["clk_freq"] / 128 == timing["initializationSPIHz"]
    assert kwargs["clk_freq"] / 4 == timing["transferSPIHz"]
