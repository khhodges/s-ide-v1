# Pocket caller preservation — proposed implementation rule

## Status and purpose

**Caller-preservation implementation built for review.** The owner authorized
the bounded compiler work after reviewing this specification. See the
[implementation results](pocket-caller-preservation-results.md) for passing
checks and remaining blockers. No engine, saved artifact, binding or hardware
change was made.

This makes explicit the preservation already required by the
[Pocket v1 execution contract](pocket-v1-execution-contract.md). It does not
change `Set(name, value)`, collective Set, named reads, the six Pocket functions,
R1 representation or `Display(name) → Text`.

The [qualification results](pocket-return-qualification-results.md) showed
diagnostic-shadow-dependent RETURN results and legacy PetName callers losing
live values with a deliberately clobbering native callee. They did not test the
saved Abacus service or establish that Pocket's newer frontend has those same
liveness defects.

**Chosen rule:** the caller owns preservation of its live values. Preserve them
explicitly in its reviewed Thread CR5 workspace; treat call argument/result
registers as disposable copies. Do not rely on a JavaScript snapshot or choose
different instruction meanings for different abstraction names.

## 1. Machine behavior versus software obligations

- Pocket's declared software clobber set remains **DR1–DR10 and NZCV**, including
  unary Display. A smaller input arity does not imply a smaller clobber set.
- DR0 remains architectural zero. DR11–DR15 are not extra application scratch;
  their architectural roles and behavior require separate qualification.
- CR5 remains the active Thread heap. CALL/RETURN does not select an instance
  heap or switch CR5. A callee's local data accesses must already have the correct
  destination-local placement.
- The RETURN keep mask governs capabilities, not data-register preservation.
  This document changes neither that mask's meaning nor protected control,
  caller identity, flags restoration, interrupts, LAMBDA or Thread switching.
- The ordinary machine RETURN rule still requires separate review/correction.
  Explicit caller preservation alone cannot recover Text words that the current
  simulator has already overwritten **before the caller resumes**.

Therefore this specification is not evidence that Text transport now works.
Keep the register-based Text interface; do not silently introduce an output
buffer argument to work around the engine mismatch.

## 2. Ownership, placement and lifetime

| Item | Owner and home | Lifetime |
|---|---|---|
| Named Decimal10 field | Authored instance's reviewed CR5 reservation | Explicit instance/Thread lifetime |
| Live expression value | Caller's compiler-owned CR5 temporary pair | Until its last use or enclosing failure |
| Collective Set result | Caller's staged CR5 pair, distinct from destinations | Until the Set commits or is abandoned |
| Text under validation | Caller's seven-word CR5 staging area | Until consumed or placed in final return registers |
| Argument/result register copy | Current evaluation step | Never assumed live across a clobbering call |

Portable output names these reservations symbolically. Destination preparation
assigns and checks actual offsets against the exact selected schema and Thread
heap bounds. Do not embed destination addresses or GTs in the portable artifact.

Caller workspace must not overlap named fields, pending Set destinations/staging,
another active caller's workspace or any reachable callee's live reservation.
Reuse temporary slots only after the prior value is dead.

The bounded v1 arrangement is serialized and **non-reentrant for each workspace**.
Do not reuse a method/instance workspace while an earlier invocation is active.
An unresolved callback, recursion, re-entry or overlapping-placement requirement
needs a clear diagnostic and review, not an implicit allocator, host lock or
unreviewed per-call stack. This restriction does not prohibit finite nested
expression evaluation with correctly reserved live temporaries.

Named state initializes only under the reviewed fresh-context initialization
plan, not on every invocation or resume. Every temporary must be written before
it is read in that invocation. No runtime name registry, new RW GT or separately
resident DATA object is introduced.

**Trust boundary:** cooperating code shares the Thread's authority. Disjoint
reservations prevent accidental overlap only when the binding and code respect
them; they are not protection against hostile code holding the same CR5.

## 3. Preservation rule at every clobbering operation

1. Determine which values are needed after the operation: named values,
   intermediate operands, pending assignments and any live Text chunks/length.
2. Ensure each has a valid, non-overlapping CR5 home. A named field already in
   its canonical home need not be duplicated unless a distinct snapshot is
   required. A register-only live intermediate must be spilled before the call.
3. Evaluate arguments left-to-right. Before evaluating a later argument that can
   call another method, stage every earlier argument still needed by this call.
4. Load final argument copies only after those evaluations finish. Invoke the
   exact bound method normally.
5. Immediately test DR1 against zero. Do not make another call, run a validator,
   reload an old status or consume a result before choosing success/error.
6. On success, stage overlapping result words before any validation or later
   operation that can clobber them. Validate the staged value before use,
   assignment or return. Reload other live values from their homes when needed.
   Overlap means the result register belongs to that exact validator/helper's
   clobber set. The current Decimal10 validator preserves DR2/DR3; lowering
   rejects a replacement validator that no longer does. Text staging is
   conservative: keep all seven raw words before any validation.
7. On nonzero status, consume no result, stop the enclosing expression, abandon
   the pending Set staging and propagate that exact status. Do not reload an old
   DR1 over the error. Do not evaluate later arguments or Set entries.

This is logical-value preservation, **not** a blanket register save/restore.
For example, restoring an old DR4–DR8 register image over Display's live output
would destroy the result the caller is trying to preserve.

Validators, pseudo-instruction expansions and helper calls must be included in
the clobber/liveness analysis. Do not preserve a condition by assuming NZCV
survives arbitrary evaluation; compare the required value at its point of use.
No preservation operation may manufacture authority through CR5/CR6 or alter
capability homes.

## 4. Example: nested expression

For `(2 + 3) + (7 + 11)`, the conceptual schedule is:

1. Evaluate the first Add and check its status. Stage the valid two-word value
   **5** in a caller temporary.
2. Evaluate the second Add. The first temporary remains reserved and untouched.
   Check status and stage the valid two-word value **18** separately.
3. Reload both pairs into the declared argument registers. Call the final Add,
   check status and validate its result **23**.
4. Assign or return 23 only after validation. Release the intermediate temporary
   lifetimes; do not reinitialize unrelated named fields.

This is an explanatory schedule, not new source syntax or host arithmetic.
Evaluation remains left-to-right with one agreed rounding step per actual
arithmetic call; the compiler must not reassociate the expression.

An unrelated `keep = 37` stays in its canonical CR5 home throughout. If a prior
method result is needed later, its home must likewise survive the later call.
Moving either value to a supposedly “safe” higher DR is not sufficient.

## 5. Text results and outward returns

**Ordering:** caller-liveness work can be tested now. Text staging and the
epilogue can be built and checked before RETURN, but outward Text acceptance is
blocked on the separately reviewed engine correction. Do not mark transport
complete from these checks.

After successful `Pocket.Display`:

- stage **all seven raw output words**—DR2 through DR8—before the first
  clobbering validation step;
- check the three R1 String pairs, the length and the complete padding/framing
  rules from the existing contract;
- keep the staged Text live until it is consumed or returned;
- for an outward Text return, reload the validated chunks to DR2–DR7 and length
  to DR8 at the final return boundary, with DR1 = 0;
- do not subsequently restore operands or run a helper that overwrites output.

That final epilogue must itself be audited for implicit scratch writes and tested
across the real RETURN. Neither successful pre-RETURN staging nor a preserved
caller variable proves that the engine transported the outward Text correctly.

## 6. Set, errors and faults

Individual and collective Set retain their existing contract. All right-hand
sides of a collective Set read the pre-assignment named state; evaluate in
written order and stage all validated results before writing any destination.
Reject duplicate resolved destinations, including aliases.

An ordinary numeric error abandons that Set without changing its destinations.
Earlier completed, separate Sets remain completed. Scratch may contain dead
values; no automatic wiping, rollback or recovery is promised.

Invalid R1 values/framing follow the existing native Hard Fault contract.
A Hard Fault or interruption during stores can leave a torn pair or partial
collective commit. Do not claim atomicity or successful completion in that case.

## 7. Compiler obligations and rejection boundaries

- Compute and disclose workspace size from simultaneously live values, staging,
  Text and any explicit validator/continuation storage. Do not count only
  visible named fields.
- Start with conservative preservation if necessary. Optimize only when exact
  liveness, validation and error-path evidence proves that reuse is safe.
  Successful call outputs are live results, not slots available for restoring
  old register images; retain this hazard in any future reuse optimization.
- Use the exact selected service's reviewed calling convention. Do not infer a
  preserved register range from legacy names, a diagnostic snapshot or input
  arity. Missing required ABI information is a diagnostic, not a guessed grant
  or silent safe-register assumption. Existing policy may still permit a
  clearly diagnosed, unresolved symbolic draft; do not call it a qualified
  executable or require a binding merely to author that draft.
- A separately documented callee-saved software ABI is acceptable only where
  its actual implementation preserves the promised values. It is not a
  machine-wide automatic-restoration guarantee.
- Reject insufficient/overlapping workspace or unsupported active reuse.
  Report what failed and how the programmer can correct it.
- Retain the approved **512 executable-word driver ceiling**. Remeasure after
  any later lowering change; an over-budget result stops for review rather than
  expanding the allocation, dropping validation or changing the API.

No existing frontend is silently migrated by this specification. Any correction
to the legacy PetName preservation strategy requires separately scoped work.

## 8. Acceptance requirements

| Case | Required observation |
|---|---|
| Named value across a clobbering call | Retained 37, not a callee scratch value |
| Earlier call result across a later call | Retained 5, independent of diagnostic shadow |
| Nested expression | Result 23, not 722; both intermediate lifetimes accounted for |
| Display during other live evaluation | Complete valid Text plus intact unrelated values |
| Ordinary error in a later operand/Set entry | Exact status; no later evaluation or destination commit |
| Text outward return | All chunks and length survive the actual caller continuation |
| Workspace overflow or active reuse | Clear diagnostic; no unsafe candidate |
| Instruction/register budget | No DR11–DR15 scratch, hidden capability writes or budget expansion |

Use real emitted instructions and explicit destination binding. Record compiler
admission separately from a lower-level fixture; use stand-ins only when clearly
labelled and do not call them saved-service qualification. Demonstrate result
transport without host restoration and without relying on diagnostic shadows.

This table defines requirements, **not blanket passing claims**. The linked
implementation results distinguish measured passes from blocked work. Simulator
correction, native arithmetic, canonical dependency admission, saved IDE flow
and physical portability remain separate uncompleted work.
