#!/usr/bin/env python3
"""Build an inert, extended-observation Genesis HDMI diagnostic image bundle."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct

from hardware.export_compare import hdmi_program
from hardware.test_genesis_runtime_image import image
from shared.genesis_image import image_metadata


FRAME_DELAY = (12_000, 4_000)
DISPLAY_REPEATS = 4
CLEAR_DELAY = (1, 1_000)


def build_bundle():
    """Create a board-neutral image with long patterns and UART status reporting."""
    words = hdmi_program.install(
        image(),
        frame_delay=FRAME_DELAY,
        clear_delay=CLEAR_DELAY,
        pattern_repeats=DISPLAY_REPEATS,
        report_status=True,
    )
    raw = struct.pack("<32768I", *words)
    metadata = image_metadata(raw, system_slot=6, sr_slot=9)
    digest = hashlib.sha256(raw).hexdigest()
    return {
        "format": "church-genesis-image-bundle/v1",
        "name": (
            "HDMI monitor diagnostic (extended bars and text, "
            "UART status before deliberate BOUNDS fault)"
        ),
        "source_image_base64": base64.b64encode(raw).decode("ascii"),
        "artifact_sha256": digest,
        "namespace_base": metadata["namespace_base"],
        "system_slot": 6,
        "sr_slot": 9,
        "diagnostic": {
            "frame_delay": list(FRAME_DELAY),
            "display_repeats": DISPLAY_REPEATS,
            "clear_delay": list(CLEAR_DELAY),
            "status_output": (
                "HDMI STATUS[15:0] as 16 binary digits; bits 0=enable, "
                "1=HPD, 2=vblank, 15:8=frame count"
            ),
            "final_fault": "intentional BOUNDS after the text observation window",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=(
            "generated-artifacts/genesis-hdmi-diagnostic-v2/"
            "hdmi-monitor-diagnostic.genesis-bundle.json"
        ),
    )
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    bundle = build_bundle()
    output.write_text(json.dumps(bundle, indent=2) + "\n")
    print(json.dumps({
        "output": str(output),
        "artifact_sha256": bundle["artifact_sha256"],
        "image_bytes": 131_072,
        "pattern_seconds_each_approx": 32,
        "status_report": bundle["diagnostic"]["status_output"],
        "final_fault": bundle["diagnostic"]["final_fault"],
    }, indent=2))


if __name__ == "__main__":
    main()
