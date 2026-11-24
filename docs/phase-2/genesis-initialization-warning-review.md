# Flat-export initialization warning review

## Scope and finding

This is the owner's authorized **read-only investigation** of the completed
24 November 2026 synthesis trial. No frozen input, design source or constraints
were changed. No new vendor run, implementation or hardware operation occurred.

The 28 critical `Netlist 29-72` warnings originate from **partially unknown
`init` attributes on vector aliases**, not from unknown initializers on the
backing registers in the submitted Verilog.

All unknown attribute bits on the six affected exported aliases correspond to
bits wired to constant zero. All 63 live register bits behind these aliases
have explicit zero initializers. The corresponding original frozen RTLIL
declarations specify zero across the entire original vectors.

This identifies an export/metadata interoperability problem. It does **not**
establish that Vivado retained the intended initial value on every synthesized
flip-flop. The warnings explicitly allow properties to be dropped or defaulted.

## Traced signals

| Exported alias | Original width | Live state bits, explicitly initialized to zero | Constant-zero bits carrying unknown metadata |
| --- | ---: | ---: | --- |
| `route.result` | 8 | 1 | 7:1 |
| `route.state` | 8 | 3 | 7:3 |
| `runtime.bridge.core.fault_entry.$signal$8` | 32 | 22 | 31:22 |
| `runtime.bridge.core.fault_entry.stash.words` | 32 | 22 | 31:22 |
| `runtime.bridge.peripherals.sd.protocol.$signal$42` | 8 | 7 | 7 |
| `runtime.bridge.peripherals.sd.protocol.received_crc` | 16 | 8 | 7:0 |

The fault-entry and stash vectors originate from the runtime Thread geometry
signals in `hardware/fault_entry.py` and `hardware/fault_stash.py`. The SD
vectors originate from the response-byte and received-CRC signals in
`hardware/sd_protocol.py`. The routing vectors originate from
`hardware/genesis_frame_tx.py`. Source provenance here was checked against the
frozen RTLIL, not assumed from the current Python checkout.

The export declares, for example, a 22-bit register initialized to zero for
`stash.words[21:0]`, and separately assigns `stash.words[31:22]` to zero. Its
32-bit alias nevertheless carries `init=xxxxxxxxxx0000000000000000000000`.
The `x` positions describe bits without remaining register state, not
unspecified live state.

## What the vendor warnings actually establish

The synthesis log groups the 28 critical messages at these emitted assignments:

| Backing register assignment | Messages | Rejected property |
| --- | ---: | --- |
| Stash geometry, Verilog line 84759 | 13 | `32'bxxxxxxxxxx0000000000000000000000` |
| Received CRC, Verilog line 84669 | 8 | `16'b00000000xxxxxxxx` |
| Response byte, Verilog line 84664 | 7 | `8'bx0000000` |

These occur during **“Translating synthesized netlist”**, after synthesis
optimization. Vivado expects a scalar binary initialization property at the
reported point but receives a vector-valued property containing unknown bits.
The other mixed aliases did not produce these critical messages; absence of
a message is not a separate vendor-state verification.

The number of messages is not a count of unknown source-state bits, nor proof
of which initialization values the final cells retained. The retrieved
evidence contains no per-flip-flop `INIT` property audit.

## Additional log anomaly

Immediately after a synthesis-stage summary, the log reports a
`boost::interprocess::interprocess_exception`, `Bad file descriptor`, and an
`rdiArgs.sh` subprocess abort/core-dump message. The parent flow continued,
reported `synth_design completed successfully`, and produced the completed
utilization report with top-level exit code zero.

Both facts must be retained: the trial has successful terminal synthesis
evidence, **and** an internal vendor-process abort message. Its cause and
effect have not been established. It must not be described as an entirely
clean vendor run or silently omitted because the supervisor returned zero.

## Offline checks performed

The retained read-only helper `audit_initialization.py`:

1. Verifies the exact submitted Verilog against the recorded export digest.
2. Checks that the export JSON has exactly the six mixed-initialization aliases.
3. Confirms each unknown attribute bit is a constant-zero connection, never a
   live state bit; confirms every live alias bit has zero initialization.
4. Checks explicit backing-register declarations and their emitted alias
   assignments, including width and bit position.
5. Matches the aliases to the reference boundary model and their original
   all-zero initialization declarations in the frozen RTLIL.
6. Exercises three negative controls rejecting unknown live state, unknown
   constant connections and nonzero live initialization.
7. Checks the 28 critical-message classification and records the abort anomaly.
8. Revalidates all 111 frozen reference files and all checksum-listed trial
   inputs before and after the audit.

The helper passed. Its evidence is retained as
`generated-artifacts/genesis-flat-synthesis-trial-2026-11-24/initialization-audit.json`.
It does not invoke Yosys or Vivado, regenerate RTL, or inspect a synthesized
checkpoint.

## Recommended correction and remaining boundary

A future, separately reviewed export correction should avoid carrying mixed
vector `init` metadata onto constant-containing aliases, while preserving every
explicit backing-register initializer and constant connection. Do not globally
strip initialization attributes or indiscriminately replace unknown values:
those approaches could hide genuine unknown live state or remove intended
initialization elsewhere.

Before accepting such a correction, compare complete initial-state and
transition behavior, including nonzero and genuinely unknown-state controls.
A later authorized vendor check should examine the synthesized flip-flop
`INIT` values for these signals, account for optimized-away bits, and verify
that the critical warnings are absent. The internal subprocess abort and
separate clock/reset warnings also remain unresolved.

The owner subsequently authorized an isolated export-only correction for
review. Its [preparation and offline comparison](genesis-initialization-export-correction.md)
are recorded separately; the frozen candidate remains unchanged. No further
vendor check was authorized.
Whole-design equivalence, physical fit, timing closure, release approval and
physical acceptance remain open.
