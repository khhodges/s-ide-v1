"""Capture and stage Genesis build inputs; no vendor tool or hardware access."""
import hashlib
from importlib.metadata import version
import platform
from pathlib import Path

from .readiness import GENESIS_SOURCES, ROOT, source_fingerprint
from .genesis_build_verify import BUILD_FILES, QUALIFICATION, verify


def capture_inputs():
    return dict(
        buildInputSchema="church.genesis-build-inputs/v1",
        sourceFingerprint=source_fingerprint(GENESIS_SOURCES),
        sourceFilesSha256={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                           for p in GENESIS_SOURCES},
        buildFilesSha256={name: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                          for name, p in BUILD_FILES.items()},
        elaborationTools={"python": platform.python_version(), "amaranth": version("amaranth")},
        releaseVerified=False, pendingQualification=list(QUALIFICATION),
    )


def stage_inputs(output, captured):
    """Freeze exact pre-export bytes; fail if any input changed during export."""
    output = Path(output)
    if capture_inputs() != captured:
        raise ValueError("Genesis inputs changed during export; use a fresh directory")
    copies = {**{f"source-snapshot/{p}": p for p in GENESIS_SOURCES}, **BUILD_FILES}
    for destination, source in copies.items():
        raw = (ROOT / source).read_bytes()
        expected = (captured["sourceFilesSha256"][source]
                    if destination.startswith("source-snapshot/")
                    else captured["buildFilesSha256"][destination])
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"Genesis input changed while staging: {source}")
        path = output / destination
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    verify(output)
