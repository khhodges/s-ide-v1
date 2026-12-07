---
name: Native register-budget evidence
description: Validate register clobbers at rejection boundaries as well as successful return.
---

Test declared register budgets at the native rejection boundary, not only after
a successful RETURN. Inspect pseudo-instruction expansions against the allowed
register set; a convenient comparison spelling need not be flags-only.

**Why:** Native R1 rejection testing exposed a scratch-register write that a
successful boundary return could conceal. Successful arithmetic or preservation
observed only after return is not proof that forbidden registers were untouched
during validation.

**How to apply:** Seed out-of-budget registers with nonzero sentinels, execute
actual fetch/CALL/fault paths, and inspect the rejected-state snapshot before
any return or host restoration. Keep the normal-return convention test too;
the two observations establish different properties. Do not modify ISA behavior
to make a convenience pseudo-instruction satisfy a software register budget.

Keep lower-level frontend execution evidence separate from public compiler
acceptance. A disposable fixture may deliberately resolve symbolic references
to test emitted instructions without satisfying production identity/admission.

**Why:** A named-value frontend could emit and execute instructions while the
public compiler correctly rejected the dependency identity and review budget.
Calling that a successful IDE compile would conceal the actual blockers.

**How to apply:** Test the public compiler independently, retain its diagnostics,
and label any lower-level fixture entry and localization explicitly. Never
remove public checks merely to make a frontend execution demonstration pass.

A software result ABI must be checked across the actual return boundary, not
only at the callee's last instruction. A declared clobber set is not a result
transport guarantee.

**Why:** Pocket's reviewed multi-register Text convention assumed that all its
output words survived RETURN. Isolated framing checks worked, but a real CALL
showed that protected caller restoration discarded part of the result.

**How to apply:** Observe both pre-RETURN outputs and post-RETURN caller values.
Keep inline unit fixtures explicitly separate from service transport evidence.
Resolve an ABI conflict by architectural review, never a hidden simulator bypass
or an unapproved change to machine return semantics.

A simulator-only return failure does not establish a hardware result-width
limit. Compare the intended contract and applicable RTL before redesigning a
public or private software ABI around that observation.

**Why:** Reviewing Pocket's Text failure exposed an explicit simulator register
restore without a corresponding restore path identified in the inspected RTL.
The initial failure report risked treating that simulator behavior as a machine
constraint.

**How to apply:** Label evidence by execution engine. First resolve intended
return semantics with a bounded comparison; do not silently select an authority,
alter the ISA, or replace a reviewed value API merely to accommodate one engine.

Qualify preservation changes with both live named values and intermediate
expression results, and vary diagnostic-shadow presence without changing the
protected machine state or executed instruction words.

**Why:** A return qualification reproduced different results from identical
architectural state, while diagnostic restoration concealed a nested-expression
liveness problem. Simple arithmetic-result checks alone missed the dependency.

**How to apply:** Match full pre-return RAM/register/control snapshots, isolate
the diagnostic-only intervention, and assert post-return live values as well as
the final answer. A deliberately clobbering stand-in establishes a caller
assumption, not a defect in an untested saved service or its software ABI.
Keep passing characterization tests explicitly distinct from qualification.

Consume condition flags before any intervening arithmetic, including a
conditional instruction that itself updates NZCV. Prefer an explicit branch
when several writes must share one comparison.

**Why:** Native decimal code generation initially reused a condition after
assigning a Boolean or carry register; that assignment had already changed the
flags, selecting the wrong operation despite an otherwise correct algorithm.

**How to apply:** Audit generated sequences, not only source-level conditions.
Exercise mixed signs, carries, borrows and signed exponents with independent
exact-reference vectors. This does not authorize changing machine flag rules.

Qualify tuple localization through the normal destination-image workflow, not
only native fixtures or successful C-list/method binding.

**Why:** Native calculator fixtures explicitly localized CR5 fields, while the
first normally prepared saved Namespace image still trapped on its entry tuple
access. Correct services and resolved calls did not prove usable Thread storage.

**How to apply:** Inspect the exact destination's reservations, initialization and
emitted tuple accesses, then execute that unchanged image. Keep immutable inputs,
local derivatives and actual execution evidence distinct. Never patch relocation
traps inside the qualifier or describe a failing image as FPGA-ready.
