"""Build the host-side stimulus for the gold/gate netlist comparison.

Stimulus file format (one event per line, read by tb_compare.v):
  B <hex>   send one byte through the real uart_rx_pin at 57600 baud
  I <hex>   inject one decoded byte at the UART receiver output (both designs)
  P <n>     wait n 25 MHz cycles
  R         wait for the board's reply: UART TX active, then idle 2 byte times
  M <tag>   print a phase marker
  H <0|1>   drive the HDMI hot-plug-detect input
  E         end of stimulus

The 128 KiB image upload is the only injected traffic: at 57600 baud it would
take 22.8 s of simulated time. Its bytes still pass through the real framing,
installer, RAM, SHA-256 verification and binding logic in both designs. The
STATUS, FINISH and START commands use the real UART bit timing.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from hardware.test_genesis_runtime_image import image
from shared.genesis_framing import Frame, encode
from shared.genesis_image import frame, image_metadata

import hdmi_program

# 640x480 frame = 800 x 525 = 420,000 pixel clocks. Inner loop ~4 cycles per
# iteration, so (outer=55, inner=4000) ~= 880k cycles ~= 2.1 frames.
FRAME_DELAY = (55, 4000)
CLEAR_DELAY = (1, 1000)   # clear sweep needs 2,400 cycles
INJECT_GAP = 12           # cycles between injected bytes


def build(frame_delay=FRAME_DELAY, clear_delay=CLEAR_DELAY):
    words = hdmi_program.install(image(), frame_delay=frame_delay,
                                 clear_delay=clear_delay)
    raw = struct.pack("<32768I", *words)
    metadata = image_metadata(raw, system_slot=6, sr_slot=9)
    digest = hashlib.sha256(raw).digest()
    epoch = 1
    status = encode(Frame.command(1, frame(0, 0)))
    upload = encode(Frame.command(
        2, frame(1, epoch - 1, len(raw)) + metadata["metadata_bytes"] + digest + raw))
    finish = encode(Frame.command(3, frame(2, epoch)))
    start = encode(Frame.command(4, frame(3, epoch)))
    return dict(raw=raw, metadata=metadata, digest=digest, status=status,
                upload=upload, finish=finish, start=start)


def write(path, parts, run_cycles):
    lines = ["M power-on", "P 4000", "M status-command"]
    lines += [f"B {b:02x}" for b in parts["status"]]
    lines += ["R", "M upload-injected"]
    upload = parts["upload"]
    for i, b in enumerate(upload):
        lines.append(f"I {b:02x}")
        # Prefix replay handoff needs 16 clocks after the 23-byte prefix.
        lines.append(f"P {40 if i == 22 else INJECT_GAP}")
    lines += ["P 200", "M finish-command"]
    lines += [f"B {b:02x}" for b in parts["finish"]]
    lines += ["R", "M start-command"]
    lines += [f"B {b:02x}" for b in parts["start"]]
    lines += ["R", "M program-running", "P 1000000", "H 0", "P 2500", "H 1",
              f"P {run_cycles - 1002500}", "M end", "E"]
    Path(path).write_text("\n".join(lines) + "\n")
    return len(upload)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("run_cycles", nargs="?", type=int, default=2_100_000)
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    out = Path(args.out)
    parts = build()
    n = write(out / "stimulus.txt", parts, run_cycles=args.run_cycles)
    (out / "stimulus.json").write_text(json.dumps({
        "imageSha256": hashlib.sha256(parts["raw"]).hexdigest(),
        "uploadFrameBytes": n,
        "frameDelay": FRAME_DELAY, "clearDelay": CLEAR_DELAY,
        "injectGapCycles": INJECT_GAP,
        "program": [hex(w) for w in hdmi_program.body(FRAME_DELAY, CLEAR_DELAY)],
    }, indent=1))
    print("upload frame bytes", n)
