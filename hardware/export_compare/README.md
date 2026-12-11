# Genesis export comparison harness

Lock-step Icarus Verilog simulation of two exports of the same frozen Genesis
design:

- **gold**: the frozen reference RTLIL after Yosys `proc` only (hierarchy kept).
- **gate**: the optimized flat Verilog export that Vivado synthesized, used
  byte-for-byte apart from provenance comments and the module name.

Both designs get identical stimulus. The testbench compares every output and
bidirectional pin every 2 ns, offset from all clock edges. It also compares the
10-bit TMDS words that feed the HDMI serializers on every pixel clock.

This is simulation evidence, not a formal equivalence proof. It covers only
the behavior the scenario exercises.

## Scenario

1. Power-on with HDMI hot-plug asserted.
2. STATUS command and reply over the real `uart_rx_pin` at 57600 baud.
3. A 128 KiB Genesis image upload. These bytes are injected at the UART
   receiver output in both designs. At 57600 baud the upload would take 22.8 s
   of simulated time. The bytes still pass through the real framing,
   installer, RAM, SHA-256 verification and binding logic.
4. FINISH and START commands with replies, over the real UART bit timing.
5. A native program, `hdmi_program.py`, reaches HDMI MMIO only through an
   Inform GT. The program:
   - shows color bars for about two frames
   - clears the screen and enters the 80x30 text console
   - writes `HDMI OK` and an accent character
   - shows the text for about two frames
   - reads STATUS and CAPABILITIES
   - performs a deliberate out-of-bounds DWRITE that must fault with BOUNDS
6. An HDMI hot-plug-detect pulse during the run.

The testbench decodes gold's TMDS stream and writes completed frames as PPM
files. Its in-testbench `checksum` field is a weak rotate-XOR. Identify frames
by hashing the PPM files instead.

`prims.v` contains shared behavioral models of the Xilinx primitives (MMCM,
BUFGCE, BUFGMUX, BUFGMUX_CTRL, ODDR, OSERDESE2, OBUFDS, IOBUF). Both designs use the same
models. The MMCM's 125 MHz output is offset by 1 ns so that cross-domain
sampling cannot depend on simulator event order.

## Running

```
# Short pre-checks of the program and protocol (Amaranth, about 20 s and 2 min)
PYTHONPATH=. .pythonlibs/bin/python3 hardware/export_compare/check_program_bridge.py
PYTHONPATH=. .pythonlibs/bin/python3 hardware/export_compare/check_protocol_amaranth.py

# Full comparison (about 90 minutes on 1 core)
hardware/export_compare/run_compare.sh <reference.il> <optimized.v> <work-dir>
```

The script prints `RESULT PASS` and exits 0 only when there are zero pin
mismatches and zero TMDS word mismatches.
