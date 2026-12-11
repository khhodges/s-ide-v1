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

## Recommended exporter experiment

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

## HDMI candidate export experiment — 10 December 2026

The exact HDMI candidate that timed out has source fingerprint
`33a2451381237d53c9409cb68826dce26ccad7abaa9b904b93895c0f911f2de1`,
RTLIL SHA-256
`ef27829985ef19599bc10831334a38668dc2406f3fa960082ddc7ff5dbfb1cae`,
and production Verilog SHA-256
`a899ced2190c19ce254eb8a1630e9760f03ee33cff2b2a84f4d13843e5876777`.
Its two-hour Vivado run ended during Cross Boundary and Area Optimization
without synthesis utilization, routed timing/DRC reports, a bitstream, or
programming.

An isolated local Yosys 0.51 export used the same process and optimization
passes but retained word-level operators instead of running general `techmap`.
The flat result is 8,247,159 bytes, compared with 140,048,169 bytes for the
production export. A hierarchical result is 4,830,331 bytes. Neither size
establishes a resource or runtime result.

Both variants passed Verilog read-back, hierarchy checks and `check -assert`.
The round-trip comparison retained all 51 top-level ports, 27 clock/I/O
primitive contracts, both assertion contracts, and 47,512 initialization
words; no unresolved `$alu` or `$macc` instances were found. These are export
compatibility checks, not whole-design behavioral equivalence. The earlier
state-mapped proof remains partial, so the optimized export is not yet an
approved replacement candidate.

## Bounded optimized HDL synthesis result — 10 December 2026

A user-approved, synthesis-only trial used the exact flat word-level export
above. Vivado 2026.1 completed `synth_design` for `xc7a100tfgg676-2` in 2,268
seconds. The report files matched the supervisor's SHA-256 receipt. The trial
did not run placement, routing, DRC, bitstream generation or board programming;
whole-design behavioral equivalence and release verification remain
unestablished.

Confirmed synthesis results:

- Block RAM usage is 105 of 135 tiles (103 RAMB36E1 plus four RAMB18E1).
- The netlist contains eight OSERDESE2s, four OBUFDSs and one MMCM.
- The timing report recognizes the intended 25 MHz and 125 MHz clocks
  (40 ns and 8 ns periods).
- Setup WNS is +2.125 ns with zero setup-failing endpoints. Hold WHS is
  -0.685 ns, with 28 failing endpoints and -11.364 ns total hold slack; Vivado
  states “Timing constraints are not met.” Within the 25 MHz and 125 MHz
  domains, setup/hold slack is positive (+8.161/+0.068 ns at 25 MHz and
  +2.125/+0.132 ns at 125 MHz). The 28 hold failures are on Ethernet TX
  gray-pointer CDC paths crossing between those clocks, not on HDMI serializer
  paths. This is a synthesis estimate, not routed timing.

The run reports 34 `CRITICAL WARNING`s, all concerning partially unknown (`x`)
initialization attributes that Vivado drops. An offline comparison found 129
partial-`x` `init` attributes in the original production export and seven
remaining in the optimized export, across six values. All six values also
occur in the original export. The seven optimized attributes annotate wires
associated with existing command-frame, fault-entry/stash and SD logic; none
comes from an HDMI module. This ties the warning patterns to pre-existing
source metadata, but does not prove that dropping the attributes is harmless or
that the optimized netlist is behaviorally equivalent.

The timing report also flags 125 registers clocked from `eth_rxclk` and one
path from the external `eth_txclk` without a root clock, plus 259 unconstrained
internal endpoints. The Ethernet overlay currently assigns pins but does not
define external PHY clock timing. These gaps and the Ethernet CDC hold findings
are separate from the HDMI serializer paths, but keep the full candidate timing
report from passing.

The optimization therefore reduced the candidate export by about 17x and made
Vivado synthesis complete, but it is not an approved implementation input.
Establish whole-design equivalence, including complete RAM/collision contracts
and state correspondence, before using this export for placement, routing, or
physical programming. Routed BRAM fit, 25/125 MHz timing closure, zero DRC
errors and monitor output remain unqualified.

## Whole-design equivalence investigation — 10 December 2026

The optimized export is still not approved for implementation. A read-only
preflight compared the exact frozen reference RTLIL with the optimized flat
RTLIL. After flattening and collecting the RAMs, both designs contain the same
18 memory instances with matching dimensions, port parameters (including clock
and collision masks), initialized data, and port widths. This comparison did
not prove that the connected address, data, enable, and clock logic is
equivalent; those signals and all other state still require a sequential proof.

The built-in Yosys 0.51 proof attempts stopped before checking behavior:

- Direct `equiv_make` rejected the gold design while it still contained
  memories.
- `memory -nomap` kept the RAMs as `$mem_v2` cells without expanding them to
  flops, but `equiv_make` then stopped on the known `packed_memids` assertion.
- A separate memory-array SMT miter passed structural checking after loading
  the Xilinx primitive definitions, but `clk2fflogic` rejected clocked RAM read
  ports. Bypassing that step reached the SMT backend, which independently
  rejected those clocked read ports.

The direct tool failures above did not establish a design mismatch. A proof-only
compositional harness was then built for the exact frozen/optimized pair. It
aligns the three-read RAM banks by preserved read-enable identities, compares
all 18 memories' full parameters and initialization, and abstracts the clock,
serializer, output-buffer and bidirectional-I/O primitives as shared boundaries.
Both resulting models passed Yosys `check -assert`; negative controls confirmed
that changing a RAM initialization bit or OSERDESE2 width invalidates the
boundary contract.

The sequential proof remains incomplete:

- A 300-second name-matched run timed out while processing internal state and
  diagnostic aliases.
- A 600-second run without internal-name matching also timed out before a final
  equivalence status. It proved some pointwise obligations, but many internal
  cutpoints failed under the unconstrained current-state model; those failures
  are not, by themselves, counterexamples to observable behavior.
- An explicit alias-based state audit found 36,571 reference register bits and
  34,942 optimized bits. Exact Q-net aliases relate all optimized bits and
  35,008 reference bits, leaving 1,563 reference-only bits. Their initial
  values match for the paired relation, but the remaining state is not mapped.
- A source-line/width heuristic was rejected: repeated generated one-bit
  registers at a single source location caused multiple reference bits to map
  to one candidate bit with conflicting initial values. One unmatched register
  also fails a constant-state hypothesis under arbitrary paired state. Of 278
  output cones, 35 still depend on unmapped state; cone extraction alone is not
  a proof.

Therefore whole-design equivalence is not established. No placement, routing,
DRC, bitstream generation, or board programming followed. The candidate remains
unqualified; the proof scripts, models and logs are retained in the ignored
`generated-artifacts/task-4193-genesis-hdmi/equivalence/` directory.

## Lock-step simulation comparison — 10 December 2026

The owner chose a simulation comparison, rather than more formal proof work,
to gate implementation. A re-review first classified the 1,563 unmapped
reference bits. None are HDMI state:

| Area | Unmapped bits |
|---|---:|
| Processor core (fused unit, outform, load, change, return, call and related logic) | 1,508 |
| Fault entry and fault stash | 20 |
| Serial routing | 26 |
| SD | 9 |

The harness in `hardware/export_compare/` runs two exports side by side in
Icarus Verilog. The gold export is the frozen reference RTLIL after `proc`
only. The gate export is the exact optimized Verilog that Vivado synthesized;
only its provenance comments and module name were changed. Both designs used
the same behavioral Xilinx primitive models, and both received identical
stimulus. The testbench compared every output and bidirectional pin every
2 ns, and compared the HDMI TMDS words on every pixel clock.

The 187 ms scenario took 88 minutes of wall-clock time:

1. A STATUS command and reply over the real UART at 57600 baud.
2. The full 128 KiB image upload, injected at the UART receiver output in both
   designs. The bytes still passed through the real framing, installer, RAM,
   SHA-256 verification and binding logic.
3. FINISH and START commands and their replies, over the real UART.
4. A native program that reached HDMI MMIO only through an Inform GT. The
   program showed color bars, cleared the screen, switched to the text console
   and wrote `HDMI OK` plus a green-on-blue accent character. It then read
   STATUS and CAPABILITIES and made a deliberate out-of-bounds write.
5. A hot-plug-detect pulse during the run.

Result: **`RESULT PASS`**:

- zero pin mismatches across 93,433,380 samples, with 32,943,933 output
  changes
- zero TMDS word mismatches
- all 60 UART reply bytes identical across 4 replies
- identical LED transitions in both designs at START and at the deliberate
  fault (about 170.5 ms)

The decoded gold frames are as follows:

| Frames | Content | SHA-256 of the 640x480 PPM |
|---|---|---|
| 2, 3 | Eight-bar color pattern | `ff3137f07d73d1ab7cfeb42a770897b638f9b24dc50f109a518900c978e7182d` |
| 4 | Transition frame: bars, then the switch to text mode | `215a95e24251eb20f074530ff14f5fee19bd5fdc957fefb54d696a9510c3653f` |
| 5, 6 | Text console showing `HDMI OK*` at row 1, column 2 | `0843444691f72d0906dec65f65aeef8b93b7ac6edf22d6a99ad22fa9d745c344` |

Before the netlist run, two Amaranth pre-checks confirmed the expected native
results. Both pre-checks used short delay loops:

- The bridge-level run recorded the exact MMIO write sequence, STATUS =
  `0x1`, CAPABILITIES = `0x00010280` and a BOUNDS fault.
- The production-top run reached READY and RUNNING and ended in the same
  BOUNDS fault.

The first attempt showed that HDMI correctly rejects HDMI_CHAR writes during
the 2,400-cycle clear sweep. The program therefore waits for the sweep to
finish.

**Limits**

- This is scenario evidence, not formal equivalence. Untested behavior is
  not covered, including SD card traffic, Ethernet frames, lazy loading, SWITCH
  and fault recovery beyond the first Hard Fault.
- Primitive models are behavioral and shared by both designs. They do not
  validate Vivado's own primitive or timing behavior.
- The upload bypassed UART bit timing. The STATUS, FINISH and START commands
  exercised the real receiver.

Pinned inputs (SHA-256):

- Gold Verilog: `6e8582fed2ba6b0ace0609926913c17f126840f8f5e9918b107a8bb214c6f19e`, generated from reference RTLIL
  `ef27829985ef19599bc10831334a38668dc2406f3fa960082ddc7ff5dbfb1cae`.
- Gate Verilog: `84ba45e038ad978d2cf6d8eb1026d5c0307c80f2ad89f7285c392368ea6585df`. This is the Vivado input `7bf71841f50a200621780a2e739a70493cbdda761ce7293ccef2134458843011`
  without its two header comments.
- Stimulus: `10c1091eb774653260865cb6d0acc95807c6ab8b29b7d94b22a5463f4c8158a7`.

Logs and frames are retained in the ignored
`generated-artifacts/task-4193-genesis-hdmi/simcompare/full/` directory.

## Implementation input after the Ethernet clock fix

The Ethernet clock constraints exposed a glitch hazard in the TX clock
selector (see `docs/phase-2/wukong-v3-hdmi-review.md`, gate 2). The selector
primitive was changed from `BUFGMUX` to `BUFGMUX_CTRL` in
`hardware/genesis_runtime.py`, and the design was re-exported with the same
Yosys script. Compared with the simulated optimized export
(`90acaafb…`), the new one (`word-flat.v`) differs in exactly one cell type
(`eth_txclk_mux`) once `src` attributes are normalized. Source-line attributes
shifted because `genesis_runtime.py` gained comment lines. The behavioral
primitive model is identical for both types, so the lock-step result carries
over to the logic of the new export. It says nothing about the vendor
primitive itself.

The implementation bundle (`generated-artifacts/task-4193-genesis-hdmi/impl/`)
uses the production `hardware/genesis_candidate_build.tcl` unchanged with the
new optimized export (stamped SHA-256
`66911f1063059087e63e0e80c24ade5326dff6deaed75f2238b6ab4a4dda578e`).

The run completed in 54 minutes. Routing met every timing constraint
(worst setup +1.220 ns, worst hold +0.057 ns), with zero DRC errors and
104.5 of 135 Block RAM tiles. The experimental bitstream SHA-256 is
`f8173fa7f55c234a4f5b3c127eb10f1b7c62105a15feec4ff1ff927347c940b0`.
Gate 3 of `docs/phase-2/wukong-v3-hdmi-review.md` lists the full results.
