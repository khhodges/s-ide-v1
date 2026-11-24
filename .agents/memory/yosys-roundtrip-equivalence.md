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

For large initialized memories, a verifier-only `write_verilog -extmem` export
can avoid expensive conversion of thousands of individual initializer writes.

**Why:** Embedded initialization made local process conversion exceed its
budget, while compact initialization converted quickly. The backend may use
`$readmemb`, not `$readmemh`, and may reorder attribute lines on RTLIL reload.

**How to apply:** Compare every initialization word, including unknown bits,
and verify that remaining logic and attributes are unchanged before using the
compact representation. Keep its extra files isolated from production bundles.
