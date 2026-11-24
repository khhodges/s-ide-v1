# Isolated Genesis exporter experiment

## Outcome

The owner authorized isolated local export and equivalence/compatibility testing,
not a new vendor build or a production exporter change.

**Result: substantially smaller exports, with local compatibility checks passed,
but behavioral equivalence not established. Do not adopt or build these outputs
as approved candidates yet.**

The experiment used the frozen RTLIL from the SystemVerilog-corrected candidate,
not a fresh elaboration of current project sources. All 111 files in that frozen
bundle retained their recorded SHA-256 hashes. No saved application, hardware
source, production exporter, constraint, build script or served artifact changed.

## Measured exports

| Export | Bytes | Modules | Continuous assignments |
| --- | ---: | ---: | ---: |
| Frozen, flattened and generally techmapped | 133,366,516 | 1 | 404,899 |
| Isolated word-level, flattened | 7,290,206 | 1 | 19,758 |
| Isolated word-level, hierarchical | 4,313,882 | 86 | 18,614 |

The two isolated variants use the frozen exporter's process/optimization
sequence without general `techmap`. The hierarchical variant also omits
`flatten`. For this exact frozen design, the Verilog backend emitted no
unresolved `$alu`, `$macc` or other internal-cell instances. That observation
does not establish that removing `techmap` is safe for every exporter caller.

The hierarchical output is about 31 times smaller by file size. Neither size
nor assignment count is FPGA LUT utilization, a timing result, or proof of
improved Vivado runtime.

## Checks that passed

- Both variants were generated successfully using local Yosys 0.51.
- Local SystemVerilog read-back, hierarchy checking and `check -assert`
  driver/netlist checks passed, using the installed Yosys Xilinx primitive
  library declarations. These are not Vivado elaboration results.
- All eleven top-level port names, directions and widths were retained,
  including reset and SD interfaces.
- All four external clock/buffer primitive contracts retained their explicit
  parameters and named connections. Decimal formatting differences in real
  parameters were normalized numerically, not treated as changed clock values.
- Both assertions retained their clock/enable contracts and statement count.
  Equivalence of the dynamic assertion predicate remains part of the open
  formal proof; retaining an assertion does not prove it holds or is synthesized.
- Each variant's seven initialization arrays, totaling **39,168 words**,
  matched the verification-only compact initialization files word-for-word.
- The initialization verifier rejected changed RAM data, a changed top-module
  name and a removed assertion. Structural checks rejected changed reset-port
  direction, changed MMCM divide and changed assertion controls.

The initial read-back attempt with embedded per-word initialization reached its
180-second local timeout in process conversion. For verification only,
`write_verilog -extmem` produced compact initialization files. All logic and
attribute text was compared after replacing the initialization blocks and
normalizing consecutive attribute ordering. The compact files use `$readmemb`;
they introduce verifier-only file dependencies and are not deployment bundles.
The compact-initialization read-back/netlist checks finished in approximately
13 seconds for the flat export and 19 seconds for the hierarchical export.

## Equivalence checks that did not complete

The direct formal setup stopped inside Yosys with
`!packed_memids.count(memid)` when combining the two copies of the memories.
This was a proof-tool failure, not a counterexample or a successful proof.

A bounded compositional setup then tried to check RAM and external primitive
contracts before exposing their interfaces as common proof boundaries. This
setup was deliberately fail-closed: it did not assume that unlike RAM
representations were interchangeable.

Read-back initially represented synchronous RAM outputs as external registers
and split sector-RAM writes into four ports. Applying the same
`memory_unpack; memory_dff; memory_share; memory_collect` normalization to the
reference and read-back representations resolved those differences, but left
different `RD_COLLISION_X_MASK` values:

| RAM | Frozen reference | Flat read-back | Hierarchical read-back |
| --- | --- | --- | --- |
| bank0 | `000` | `001` | `001` |
| bank1 | `000` | `001` | `001` |
| bank2 | `000` | `011` | `011` |

The masks describe read/write-collision don't-care behavior. Their difference
must not be silently normalized away. It may reflect unreachable collisions
or optimization assumptions; this experiment did not establish which.
Some asynchronous-ROM clock-polarity metadata and generated ROM identifiers
also differed. The boundary guard stopped before a SAT equivalence result.
No successful formal-equivalence claim is made for either variant.

## Next step and retained evidence

The subsequently authorized
[RAM collision investigation](genesis-ram-collision-investigation.md) aligned
the reordered read ports and proved the changed-mask collisions unreachable in
the reference and both export read-backs. Reachable collision controls remained
defined. This resolves the mask-specific concern, not whole-design equivalence.
The next proof harness must align all port-indexed contracts and use only
netlist-specific proven noncollision conditions. Do not widen don't-cares,
change RAM behavior, or relaunch a long build merely because the export is smaller.

The subsequently resumed
[aligned whole-design comparison](genesis-aligned-equivalence.md) matched the
component contracts but remained inconclusive after bounded broad and short-cone
checks. It did not establish equivalence or authorize a replacement vendor build.

After reviewing the partial state-mapped proof results, the owner separately
authorized a [60-minute, synthesis-only feasibility trial](genesis-flat-synthesis-trial.md)
of the exact flat export. That experiment does not adopt either export as an
approved candidate or authorize implementation or hardware operations.

Scripts, generated outputs, per-stage hashes, successful checks and failed
attempt logs are retained separately under:

`generated-artifacts/genesis-export-experiment-2026-11-24/`

These files remain excluded from Git/deployment. No Vivado run, network transfer,
bitstream generation, installation, activation or hardware programming occurred.
The original candidate and its failed-run evidence remain untouched. The
final-form bitstream task remains open.
