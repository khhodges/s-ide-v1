"""Portable, read-only Genesis input verifier. Never executes snapshot code."""
import ast
import hashlib
import json
from pathlib import Path


PROFILE = dict(
    profile="genesis-runtime-image-25mhz-v1", part="xc7a100tfgg676-2",
    top="church_wukong_xc7a100t", clockHz=25000000, inputClockHz=50000000,
    clockMode="mmcm-25mhz", uartBaud=57600, allocationBytes=131072,
    stagingBytes=16384, imageProtocol="CSI3-namespace-v2",
    wireProtocol="genesis-framed-v1", startsEmpty=True)
BUILD_FILES = {
    "build.tcl": "hardware/genesis_candidate_build.tcl",
    "guarded_25mhz_clock_checks.tcl": "hardware/guarded_25mhz_clock_checks.tcl",
    "wukong_xc7a100t.xdc": "hardware/wukong_xc7a100t.xdc",
    "genesis_wukong_v3_sd_candidate.xdc": "hardware/genesis_wukong_v3_sd_candidate.xdc",
    "genesis_wukong_v3_eth_candidate.xdc": "hardware/genesis_wukong_v3_eth_candidate.xdc",
    "genesis_wukong_v3_hdmi_proposal.xdc": "hardware/genesis_wukong_v3_hdmi_proposal.xdc",
    "verify.py": "hardware/genesis_build_verify.py",
}
RTL_FILES = {"church_wukong_xc7a100t.il", "church_wukong_xc7a100t.v"}
QUALIFICATION = [
    "Vendor resource fit, timing and DRC not established",
    "SD I/O timing and fitted-socket insertion polarity not qualified",
    "Wukong V3 GMII/MII Ethernet I/O timing and physical PHY link not qualified",
    "HDMI synthesis, routed BRAM36 fit, OSERDESE2 timing and DRC not established",
    "Physical HDMI monitor lock, text output and HPD acceptance remain separate",
    "Physical board acceptance and final release approval remain separate",
]
METADATA_KEYS = {
    "schema", "synthesized", "generatedFilesSha256", "buildInputSchema",
    "sourceFingerprint", "sourceFilesSha256", "buildFilesSha256",
    "elaborationTools", "releaseVerified", "pendingQualification",
}


def read_inside(root, relative):
    path = root / relative
    if Path(relative).is_absolute() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Input escapes the bundle: {relative}")
    return path.read_bytes()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def declared_sources(raw):
    """Read the literal manifest, not arbitrary Python from a candidate."""
    values = {}
    for node in ast.parse(raw).body:
        if not isinstance(node, ast.AnnAssign) or not isinstance(node.target, ast.Name):
            continue
        name = node.target.id
        if name == "CORE_SOURCES":
            values[name] = ast.literal_eval(node.value)
        elif name == "GENESIS_SOURCES":
            expression = node.value
            if not (isinstance(expression, ast.BinOp) and
                    isinstance(expression.op, ast.Add) and
                    isinstance(expression.left, ast.Name) and
                    expression.left.id == "CORE_SOURCES"):
                raise ValueError("Unexpected Genesis source declaration")
            values[name] = values["CORE_SOURCES"] + ast.literal_eval(expression.right)
    sources = values.get("GENESIS_SOURCES", ())
    if not sources or len(set(sources)) != len(sources):
        raise ValueError("Missing or duplicate Genesis sources")
    return sources


def verify(root):
    root = Path(root).resolve()
    record = json.loads(read_inside(root, "guarded-profile.json"))
    if set(record) != set(PROFILE) | METADATA_KEYS:
        raise ValueError("Unexpected Genesis profile fields")
    if any(type(record[k]) is not type(v) or record[k] != v for k, v in PROFILE.items()):
        raise ValueError("Incorrect Genesis hardware profile")
    if (record["schema"] != "church.guarded-generated-rtl/v1" or
            record["buildInputSchema"] != "church.genesis-build-inputs/v1" or
            record["synthesized"] is not False or record["releaseVerified"] is not False or
            record["pendingQualification"] != QUALIFICATION):
        raise ValueError("Incorrect candidate qualification boundary")
    tools = record["elaborationTools"]
    if set(tools) != {"python", "amaranth"} or not all(
            isinstance(v, str) and v for v in tools.values()):
        raise ValueError("Missing elaboration tool versions")
    sources = declared_sources(read_inside(root, "source-snapshot/hardware/readiness.py"))
    if set(record["sourceFilesSha256"]) != set(sources):
        raise ValueError("Incomplete Genesis source manifest")
    digest = hashlib.sha256()
    for relative in sources:
        if not relative.endswith(".py") or "/test_" in relative:
            raise ValueError(f"Non-production source: {relative}")
        raw = read_inside(root, "source-snapshot/" + relative)
        if sha(raw) != record["sourceFilesSha256"][relative]:
            raise ValueError(f"Changed source snapshot: {relative}")
        digest.update(relative.encode() + b"\0" + raw + b"\0")
    if digest.hexdigest() != record["sourceFingerprint"]:
        raise ValueError("Incorrect Genesis source fingerprint")
    if set(record["buildFilesSha256"]) != set(BUILD_FILES):
        raise ValueError("Incomplete Genesis build/constraint selection")
    for name in BUILD_FILES:
        if sha(read_inside(root, name)) != record["buildFilesSha256"][name]:
            raise ValueError(f"Changed build input: {name}")
    if set(record["generatedFilesSha256"]) != RTL_FILES:
        raise ValueError("Incomplete generated RTL")
    for name in RTL_FILES:
        raw = read_inside(root, name)
        if sha(raw) != record["generatedFilesSha256"][name]:
            raise ValueError(f"Changed generated RTL: {name}")
        lines = raw.decode().splitlines()
        prefix = "# " if name.endswith(".il") else "// "
        expected = prefix + "CM-HARDWARE-SOURCES-SHA256: " + record["sourceFingerprint"]
        if len(lines) < 2 or lines[1] != expected:
            raise ValueError(f"Stale Genesis source stamp: {name}")
        header = prefix + "church-guarded-profile: "
        if not lines[0].startswith(header) or json.loads(lines[0][len(header):]) != PROFILE:
            raise ValueError(f"Incorrect RTL profile header: {name}")
    return record


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    try:
        verify(args.directory)
    except (OSError, ValueError, KeyError, TypeError, SyntaxError) as error:
        parser.exit(1, f"Genesis input verification failed: {error}\n")
    print("Genesis build inputs verified; no synthesis or physical qualification claimed.")
