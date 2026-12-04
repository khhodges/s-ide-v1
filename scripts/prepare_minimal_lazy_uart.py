#!/usr/bin/env python3
"""Offline replacement UART diagnostic, authorized separately from the lost source.

Generates software only. No server import, network, bridge, serial or board I/O.
The default compact image, target payload and DRX1 packet are unchanged.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import prepare_minimal_lazy_image as original
from shared.minimal_lazy_uart import PAYLOAD_SHA256, STAGES, record


def uart_source(text, stage):
    """Poll existing TX/STATUS using only controller scratch DR13/DR14.

    C-list row 4 already contains the controller's RW MMIO capability. No new
    rights, M-control, descriptor or capability are created for logging.
    """
    code = " LOAD CR10, CR6, #4\n"
    for index, byte in enumerate(text.encode("ascii")):
        label = f"uart_{stage.lower()}_{index}"
        code += (
            f"{label}:\n"
            " DREAD DR13, CR10, #17\n"
            # Immediate MCMP lowering uses DR15 scratch. Compare registers so
            # even the compiler's implicit writes preserve terminal DR15=99.
            " MCMP DR13, DR0\n"
            f" BRANCHNE {label}\n"
            f" IADD DR14, DR0, #{byte}\n"
            " DWRITE DR14, CR10, #16\n"
        )
    return code


def controller_source(source, namespace, run_tag, *, payload_sha256=PAYLOAD_SHA256):
    records = {stage: uart_source(
        record(run_tag, f"{namespace:024x}", stage,
               payload_sha256=payload_sha256), stage) for stage in STAGES}
    source = original.replace_exact(
        source, " LOAD CR2, CR6, #3\nwait_receipt:\n",
        records["ARMED"] + " LOAD CR2, CR6, #3\nwait_receipt:\n")
    source = original.replace_exact(
        source, " BRANCHNE wait_receipt\n LOAD CR11, CR6, #1\n",
        " BRANCHNE wait_receipt\n" + records["RECEIPT"] +
        " LOAD CR11, CR6, #1\n")
    source = original.replace_exact(
        source, " LOAD CR1, CR6, #5\n CALL CR1, #0\n",
        records["RELEASED"] + " LOAD CR1, CR6, #5\n CALL CR1, #0\n")
    source = original.replace_exact(
        source, " IADD DR15, DR0, #99\nminimal_done:\n",
        " IADD DR15, DR0, #99\n" + records["DONE"] + "minimal_done:\n")
    return source


def build(run_tag, *, payload_revision="original"):
    # Validate before compiling any source.
    record(run_tag, "0" * 24, "ARMED")
    selected_source, _ = original.payload_profile(payload_revision)
    expected_words = original.compile_words(selected_source)
    expected_payload = struct.pack(f"<{len(expected_words)}I", *expected_words)
    payload_digest = original.sha(expected_payload)
    raw, payload, report = original.build(
        payload_revision=payload_revision,
        system_transform=lambda source, ns: controller_source(
            source, ns, run_tag, payload_sha256=payload_digest))
    if payload != expected_payload:
        raise ValueError("Selected fixed payload compilation changed")
    if payload_revision == "original" and original.sha(payload) != PAYLOAD_SHA256:
        raise ValueError("The fixed Lazy target changed; re-review required")
    report.update(
        format="church.minimal-lazy-uart-replacement/v2",
        sourceKind="new replacement diagnostic; not the unavailable prepared implementation",
        runTag=run_tag,
        uartRecords=[record(run_tag, report["namespaceIdentity"], stage,
                            payload_sha256=payload_digest)
                     for stage in STAGES],
        evidenceBoundary="offline model only; no physical execution or deployment",
    )
    return raw, payload, report


def write_bundle(output, run_tag, *, payload_revision="original"):
    return original.write_bundle(output, build_candidate=lambda: build(
        run_tag, payload_revision=payload_revision))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--run-tag", required=True,
                        help="Fresh 16-character lowercase hexadecimal run identifier")
    parser.add_argument("--payload-revision", choices=("original", "changed"),
                        default="original")
    args = parser.parse_args()
    print(json.dumps(write_bundle(
        args.output, args.run_tag, payload_revision=args.payload_revision), indent=2))
