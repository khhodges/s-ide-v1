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

For large initialized memories, a verifier-only `write_verilog -extmem` export
can avoid expensive conversion of thousands of individual initializer writes.

**Why:** Embedded initialization made local process conversion exceed its
budget, while compact initialization converted quickly. The backend may use
`$readmemb`, not `$readmemh`, and may reorder attribute lines on RTLIL reload.

**How to apply:** Compare every initialization word, including unknown bits,
and verify that remaining logic and attributes are unchanged before using the
compact representation. Keep its extra files isolated from production bundles.
