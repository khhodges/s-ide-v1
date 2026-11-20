---
name: SWITCH review boundary
description: Retain existing SWITCH ISA and RTL semantics during SecurityRegulator implementation.
---

Keep the existing SWITCH ISA and RTL implementation unchanged during the
SecurityRegulator method review.

**Why:** After reviewing the ISA, RTL and historical build evidence, the user
withdrew the proposed direct preloaded Namespace operand and instruction-selected
incoming Thread slot. Those statements are not requirements.

**How to apply:** Build the software interface around the existing C-list lookup
and fixed slot-2 entry contract. Do not revive the withdrawn proposals as drift
fixes or infer approval for an ISA, RTL or hardware change.

The user clarified that the outgoing Thread can only be restored after another
SWITCHM. Do not describe resumption as independent of a subsequent SWITCHM or
promise an automatic return to the original Namespace.

SWITCHM always uses the SYSTEM Thread in slot 2, including the outgoing
execution context and the destination Namespace's entry Thread.

**Why:** The user reiterated that this was already agreed; describing an
arbitrary calling Thread incorrectly reopened the execution-context choice.

**How to apply:** Frame continuation questions in terms of the two Namespaces'
SYSTEM Threads. Do not infer a new RTL admission check from this software
execution convention.

After another SWITCHM restores the original SYSTEM Thread's matching saved
context, resume after SWITCH and RETURN from SecurityRegulator to the original
caller.

**Why:** The user approved this continuation because the save and load halves
of CHANGE match. The suspended call belongs to that saved SYSTEM context.

**How to apply:** Verify the matching saved continuation rather than inventing
a fresh call or return path. RETURN completes the call in the restored Namespace;
it does not switch Namespaces or guarantee a later restoration.

Transactional state is saved automatically by the ISA. SWITCHM must rely on
that preservation, not impose a separate caller-save contract for that state.

**Why:** The user corrected the attempted caller-versus-method preservation
choice: “Everything transactional is saved automatically by the ISA.”

**How to apply:** Do not reopen architectural transactional preservation as an
ABI choice. Verify implementation scratch use separately without weakening or
duplicating the ISA's context mechanisms.

The user approved a narrow candidate/compiler SWITCH encoding correction
after exact-byte qualification found a target-field mismatch.

**Why:** Qualification must execute the newly compiled source without rewriting
instruction words or substituting the older fixed-row diagnostic. This approval
does not authorize RTL changes or a JS context-handoff parity project.

**How to apply:** Requalify corrected software bytes in isolated RTL fixtures;
keep JS limitations explicit and physical operations separately authorized.

For prepared-pair qualification, use the compiled instruction bytes as well as
the composed tables; successful execution with supplied decoded operands is
only narrower table-admission evidence.

**Why:** Operand-level success can conceal a compiler encoding mismatch and
incorrectly imply that an exact prepared application can perform a handoff.

**How to apply:** Decode the actual saved instruction in disposable RTL, stop
at its first unsupported contract, and report blocked reciprocal continuation
explicitly rather than rewriting instructions in the replay fixture.

New compilation must not preserve retired isolated-register SWITCH semantics:
CR15 may be a source-level spelling for the implicit Namespace destination,
but CR12–CR14 and the old CR15/CR15 placeholder require source correction.

**Why:** Keeping a legacy emitter for these forms would knowingly produce words
the maintained machine cannot execute. Preserving saved history is different
from promising that recompilation reproduces obsolete instructions.

**How to apply:** Leave historical bytes unchanged, require explicit adoption
of newly compiled output, and keep simulator execution parity outside a
software-encoding-only correction.

Archival/migration tests may use isolated maintained-instruction source instead
of rebuilding the real CapabilityTest example.

**Why:** The user approved this test-only isolation when retired SWITCH source
blocked archival validation. This is not approval to correct the real program's
control flow or replace its saved history.

**How to apply:** Keep the real builder, collision guards, and immutable-history
assertions in these tests; distinguish their results from program execution proof.

Do not bypass reset admission to turn prepared-peer unit success into full-core
acceptance. Namespace allocation size and physical memory aperture need an
explicit compatible contract before exact prepared-pair application replay.

**Why:** A unit fixture can start inside a Namespace that the full core cannot
admit at reset. Changing its header or injecting an already-running context
would test a different candidate, even when the instruction words are unchanged.

**How to apply:** Retain the first reset blocker as evidence; resolve the
allocation/aperture contract separately before claiming fetch/dispatch or
application-level reciprocal continuation.
