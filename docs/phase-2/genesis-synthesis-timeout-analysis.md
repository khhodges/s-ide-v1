# Genesis synthesis timeout: read-only design investigation

## Scope and conclusion

This investigation inspected the frozen SystemVerilog-corrected candidate and
retained vendor logs. It did not alter design sources, frozen inputs, constraints
or tool settings, and did not run a new export, synthesis or implementation.
The standalone frozen-input verifier passed.

**Leading hypothesis:** the exporter gives Vivado a large, flattened,
bit-level arithmetic network, increasing the work required during global area
optimization. This is a supported hypothesis, not a proven root cause or a
resource-fit determination. The retained logs contain no per-operation profiler
or completed utilization report identifying the exact slow operation.

## Confirmed evidence

The inspected bundle is
`generated-artifacts/genesis-candidate-preflight-2026-11-23-sv/`, with profile
SHA-256
`c5d3aca3af6fa256f15a9cb96888917c871f8263cf0e1663b52c69f66f980d5e`.
Its retained run is
`generated-artifacts/genesis-vendor-build-2026-11-23-systemverilog/results/`.

- Frozen RTLIL: 86 modules, approximately 7.9 MiB.
- Exported Verilog: one module, approximately 128 MiB, 801,766 lines and
  404,899 continuous assignments. These are text/netlist counts, not FPGA LUT
  utilization. About 28.2 million bytes are attribute lines; file size alone
  therefore overstates logic complexity.
- The frozen exporter runs `flatten` and general `techmap` before writing
  Verilog. General mapping expands arithmetic into lower-level networks.
  Only `clean`, not another optimization pass, follows `techmap`.
- Vivado completed elaboration and RTL Optimization Phase 2. It reported
  35,599 two-input one-bit XORs, 29,532 one-bit registers and 12,196 two-input
  one-bit multiplexers at that intermediate stage. These are not final mapped
  resource counts.
- The last recorded stage was **Cross Boundary and Area Optimization**.
  The six-hour supervisor timeout ended the run with exit code 124.
- Observed CPU time continued increasing. Memory pressure was significant:
  approximately 0.5 GiB available and 1.8 GiB swap occupied during samples.
  Sampled intervals showed no swap traffic, so sustained swap thrashing or
  an out-of-memory termination is not established.

## Secondary findings and limits

The memory fabric declares three synchronous read ports and one write port
per bank, for two 64 KiB banks and one 16 KiB bank. Physical BRAMs cannot
provide four independent ports directly; implementation must resolve those
logical ports through replication, sharing or another mapping. Vivado
recognized dual-port RAM templates, but stopped before reporting the final
mapping. This is a fit/mapping question to measure, not evidence that RAM
inference failed or the device is too small.

The SD sector RAM has an asynchronous read port. Vivado's final informational
message recommends a supported byte-write-enable template because it found
no output register. That deserves inspection, but being the last printed
message does not establish that this small RAM consumed the remaining hours.

Both SHA engines are iterative in the frozen source; this inspection did not
find a fully unrolled 64-round SHA implementation. The reset, assertion and
BUFGCE warnings recorded in the preflight document remain separate review
items, not demonstrated explanations of the timeout.

## Recommended next experiment — not executed or authorized here

Use an isolated exporter experiment on the same frozen RTLIL to preserve
word-level arithmetic and useful hierarchy where possible, lowering only
internal cells that the Verilog backend cannot express. Do not simply remove
`techmap`: the existing exporter documents unsupported internal `$alu`/`$macc`
cells as a compatibility problem.

Before any new vendor run, check generated syntax, unresolved internal cells,
port/clock/reset/assertion preservation and behavioral equivalence, and record
new hashes separately. Smaller output alone is not evidence of equivalence
or synthesis improvement. A later, separately approved vendor comparison
would measure stage durations and memory and obtain actual utilization.

Do not first change the ISA, RAM capacity, admission checks, SHA behavior,
application contents or timing/DRC policy. Extending the timeout or increasing
host RAM alone is not yet a demonstrated remedy.
