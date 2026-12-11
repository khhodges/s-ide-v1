---
name: Yosys round-trip proof boundaries
description: Memory initialization and collision semantics can block generated-Verilog equivalence checks independently of syntax.
---

Do not infer generated-Verilog equivalence from syntax checks, smaller output,
or preserved memory initialization alone.

**Why:** With Yosys 0.51, combining same-name collected memories in `equiv_make`
can fail with a `packed_memids` assertion. Verilog read-back can also move
read registers outside memories and split write ports. Even after memory
normalization, collision don't-care masks may differ. A tool failure or unlike
boundary contracts is neither a counterexample nor a proof.

**How to apply:** Preserve failed evidence. Compare complete RAM contracts and
analyze collision reachability before abstracting memories as common proof
boundaries. Never ignore collision-mask differences to obtain a passing result.
External clock primitives and assertion predicates need explicit proof scope.

Clocked RAM ports can also block Yosys's built-in multi-clock SMT route.

**Why:** Yosys 0.51's `clk2fflogic` and SMT2 backend reject clocked memory read
ports. Expanding a large RAM to individual flops is not a safe default
workaround, and omitting clock conversion would weaken the multi-clock model.

**How to apply:** Preserve clocked RAM behavior and all FPGA primitive
boundaries. Use a proof engine or harness that models both memory ports and
clock domains explicitly; do not claim equivalence from a partially lowered
miter or from matching memory metadata.

RAM read-port indices are not stable through Verilog round-trip and memory
normalization.

**Why:** Collection/read-back reordered access and inspection ports. An
index-only collision query therefore tested a legitimately reachable
inspection collision as if it belonged to the mutually exclusive CPU channel.

**How to apply:** Align ports by preserved signal identity and correlate them
with the source interface before comparing addresses, data and per-port masks.
Permit differing collision-X bits only after proving the corresponding
simultaneous read/write impossible for each exact netlist; retain reachable
collision behavior and positive/negative controls. Treat unknown literals as
arbitrary values when extracting combinational SAT cones.

Clean proof-only dead logic and distinguish internal-name obligations from
observable behavior before interpreting a whole-design equivalence failure.

**Why:** Memory read-back/normalization retained dead read-register state and
generated aliases. A cleanup-only probe removed that dead state without changing
the declared observable port contracts. An intermediate `$equiv` failure was
not a reachable hardware counterexample.

**How to apply:** Preserve the uncleaned evidence, audit the proof's observable
interfaces, and use explicit state mapping or justified dead-logic cleanup.
Do not ignore unproved internal obligations when downstream output proofs may
depend on them, and do not treat matching initialization subsets as a complete
initial-state correspondence proof.

Yosys JSON bit numbers are local to one dump, not durable identities.

**Why:** Even dead-logic cleanup followed by JSON serialization renumbered
surviving signals. Comparing numeric port-bit vectors across dumps incorrectly
looked like an interface change.

**How to apply:** Check named port directions/widths and reconstruct surviving
bit correspondence from unchanged cell/port connections. Do not reuse numeric
IDs across independently serialized models.

Flattened and hierarchical optimization can retain different initialized
registers without demonstrating a behavioral difference.

**Why:** Hierarchical state may correspond to a constant or duplicated state
after flattening. Names and matching initial values propose a relation; they
do not prove its preservation.

**How to apply:** Normalize enables/synchronous resets with `dffunmap`, compare
next-state data and clocks, and check clock polarity. Constant-state candidates
need explicit inductive preservation proofs. Claim equivalence only after every
state constraint and observable output is covered; isolated passing output
functions do not establish equal executions while the state relation is open.

Source-line and width matching for anonymous registers must be globally
one-to-one, not merely unique on the candidate side.

**Why:** Generated one-bit registers can all share a source location. Reusing a
single candidate register for several reference bits creates incompatible state
classes even when the rest of the proof model is valid.

**How to apply:** Prefer exact Q-net aliases. Use source/width candidates only
when the source group is unique on both sides and the candidate register is not
already paired. Leave ambiguous state unresolved until a separate transition or
observable-cone proof establishes its relation.

For large initialized memories, a verifier-only `write_verilog -extmem` export
can avoid expensive conversion of thousands of individual initializer writes.

**Why:** Embedded initialization made local process conversion exceed its
budget, while compact initialization converted quickly. The backend may use
`$readmemb`, not `$readmemh`, and may reorder attribute lines on RTLIL reload.

**How to apply:** Compare every initialization word, including unknown bits,
and verify that remaining logic and attributes are unchanged before using the
compact representation. Keep its extra files isolated from production bundles.

The owner accepted a lock-step simulation comparison as the export-behavior
gate before Vivado implementation (2026-12-10). Formal equivalence was not
required for that gate.

**Why:** Whole-design formal proof stalled on unmapped core state. That state
is not HDMI state. The current production flow already trusts Yosys
optimization without an independent proof.

**How to apply:** Run both exports byte-exact with shared primitive models and
identical stimulus. Compare all pins every few ns, offset from clock edges.
Injecting bulk upload bytes at the UART receiver output is acceptable when
the command path still uses real UART bit timing. Report the result as
scenario evidence, never as formal equivalence.
