# Pocket v1 — native execution contract

**Current implementation evidence:** [bounded source handling and isolated saves](pocket-bounded-source-handling-results.md),
with [native arithmetic and Text execution](pocket-native-implementation-results.md).
The design below is unchanged; its original implementation-status wording is
historical. Live publication and FPGA execution remain unqualified.

**Owner-approved design baseline, 2026-12-07, including all six review
clarifications. Calculator implementation and physical execution remain
unproven; limited native component evidence is linked below.**
This specifies how to implement the reviewed [v1 source API](pocket-api-v1-v2.md)
without changing the ISA. It supersedes the keyboard calling conventions,
private stack lifecycle and status table in the historical Pocket documents.
It does not implement a compiler, calculator, saved LUMP or FPGA trial.
Use this version as the basis for the separately scoped implementation tasks.

**Component evidence:** [native R1 validation and canonical encoding](r1-native-validation-evidence.md)
now execute successfully in the isolated simulator harness. This does not
implement the source interface, arithmetic or physical FPGA trial.

## 1. Public interface and compiler routing

Keep **eight source names and nine call forms**:

| Source form | Lowering / result |
|---|---|
| Set(name, value) | Caller evaluates/validates Decimal10, then assigns its named heap field |
| Set({name: value, …}) | Caller stages all validated results, then writes destinations |
| Get(name) | Caller reads/validates its named Decimal10 field |
| Add(a, b) | Pocket.Add, Decimal10 result |
| Subtract(a, b) | Pocket.Subtract, Decimal10 result |
| Multiply(a, b) | Pocket.Multiply, Decimal10 result |
| Divide(a, b) | Pocket.Divide, Decimal10 result or ordinary numeric error |
| Negate(value) | Pocket.Negate, Decimal10 result |
| Display(name) | Caller reads/validates name, then Pocket.Display(value), Text result |

Set/Get remain real supported source forms; they are **not extra remote methods**.
The compiler resolves names in the caller, never passes a PetName string,
heap offset or pointer to Pocket, and never requires keyboard entry or ENTER.
Bare names in Decimal10 operand positions lower through exactly the Get read
rule. Display takes a named field at the source boundary; its native method
receives that field's value, not its identity.

The source's explicit `Pocket E` dependency selects one arithmetic abstraction.
Bare arithmetic/Display forms are compiler syntax routed to that dependency,
not runtime global-name lookup, implicit imports or a second helper service.
Unknown names, missing/ambiguous dependencies, undeclared destinations,
incompatible types and conflicting source declarations are compile diagnostics.
There is no implicit variable creation or name enumeration.

### Native method identity

The new Pocket candidate declares these methods in this exact order, with no
private callable declarations inserted into the table:

| Method | Public API index | Encoded CALL selector |
|---|---|---|
| Add | 0 | 1 |
| Subtract | 1 | 2 |
| Multiply | 2 | 3 |
| Divide | 3 | 4 |
| Negate | 4 | 5 |
| Display | 5 | 6 |

Internal arithmetic helpers are local native branches, not public services or
extra method-table entries. The compiler/LUMP builder emits the canonical
dispatch prefix. Index zero is the first method, **not wire selector zero**.
The CALL encoder (or deferred binding fixup) emits **wire selector = selected
public API index + 1**, exactly once. The LUMP builder places each method-body
offset at that selector's dispatch-table word; the prefix does not add one to
an already encoded CALL. Assert both the selected API index and emitted wire
selector in compiler tests.
At binding, verify names, signatures and indices against the exact selected
candidate API; never guess a selector from a catalog name or substitute a newer
revision. An incompatible selected API must prevent preparation.

`Pocket` is the explicit source dependency spelling, not a new destination
address or independently granted authority. Its exact canonical saved identity,
issue, T and hashes are compiler/publication outputs selected explicitly in the
later library milestone. This document allocates none and does not rename or
replace the old saved design. Portable dependency locks remain unresolved until
normal destination preparation; localized copies alone carry local GTs.

## 2. Word/register convention

Use the agreed [R1 encoding](r1-typed-values.md), logical word 0 before word 1:

| Purpose | Convention |
|---|---|
| Normal-return status | DR1: zero success; nonzero ordinary numeric error |
| First Decimal10 argument | DR2 = word 0; DR3 = word 1 |
| Second Decimal10 argument | DR4 = word 0; DR5 = word 1; binary methods only |
| Decimal10 result | DR2 = word 0; DR3 = word 1; success only |
| Text result | DR2/3, DR4/5, DR6/7: three checked R1 String chunks |
| Text length | DR8: raw unsigned character count |
| Other working DRs | DR9/DR10, plus explicit heap scratch |

**Historical blocker, since corrected:** before the bounded correction, the simulator restored
DR4–DR15 when its diagnostic caller snapshot is present. The
[bounded comparison](pocket-return-comparison-results.md) observed RTL retaining
callee DR1–DR10 with the same target instruction words; the
[qualification checks](pocket-return-qualification-results.md) reproduced
snapshot-dependent simulator results and legacy caller-preservation assumptions.
The Text rows above remain the reviewed design, not qualified end-to-end
transport by themselves. The subsequent authorized implementation now passes
native service and caller Text returns; see the
[latest implementation and packaging results](pocket-native-implementation-results.md).
No replacement transport was introduced. See also the historical
[compiler checkpoint](pocket-compiler-review-checkpoint.md).

DR0 remains architectural zero. DR1–DR10 and NZCV are caller-clobbered.
Before each call, save any live values needed afterward in compiler-owned
caller CR5 temporaries. Check DR1 immediately after normal return, before
consuming results or evaluating the next operand. On success, validate returned
typed values and framing before use or assignment.

The [explicit caller-preservation specification](pocket-caller-preservation-spec.md)
defines the proposed workspace, liveness, error and Text-staging implementation
rules. It clarifies this obligation without claiming a working engine correction
or changing the public API.

Display is unary only on input, not in its clobber set. Its Text result
overwrites DR2–DR7 and its length overwrites DR8, including DR4/DR5 where a
binary call would receive its second operand. Save every live caller value
from these registers before Display, just as for any DR1–DR10-clobbering call.
Consume or stage the complete validated Text result before reusing overlapping
registers; restoring a saved operand must not overwrite a still-live Text chunk.
Do not infer preserved registers from a method's input arity.

Pocket-generated instructions must not use DR11–DR15 as general scratch.
DR11–DR13 have architectural M-window roles; no application value may rely on
those registers surviving CALL/RETURN machinery. This is a software liveness
rule, not a claim of automatic register preservation.

No auxiliary capability is needed for numeric work: use the active CR5 heap
and normal CALL/RETURN context. Do not overwrite CR5, caller capability values
or capability homes to manufacture scratch authority. Derive and verify RETURN
keep bits from actual capability use, preserving untouched caller capabilities
as required by the existing CALL-frame contract. Do not confuse those bits
with DR preservation, capability restoration or LAMBDA-return behavior.
Full CALL/result/continuation tests must verify the emitted convention.

## 3. Evaluation and assignment

1. Evaluate call arguments left-to-right, recursively, using Decimal10 values.
2. Evaluate collective Set entries in written order. Reject duplicate resolved
   destinations at compilation, including aliases to the same declared field.
3. Every right-hand side reads the pre-assignment state of that collective Set.
   Stage each result in caller-owned temporary storage.
4. On any ordinary numeric error, stop evaluation, discard staged results and
   return the same status from the enclosing method, without assigning any
   destination from that Set. Do not evaluate later entries.
5. Once all results validate, write destinations in written order, word 0 then
   word 1 for each Decimal10. Individual Set uses the same evaluate/validate/
   assign rule for one destination.

These rules require serialized access within the Thread trust domain.
They do not create a concurrent snapshot. Named expressions in this bounded v1
contain literals, reads and the listed value operations; arbitrary effectful
functions or nested assignments are outside this syntax.

A native Hard Fault stops normal evaluation/return. A fault during later stores
can leave a torn two-word value or partially assigned collective Set. There is
**no atomic commit, rollback, retry or recovery guarantee**. An interrupted Set
must never be reported as completed successfully.

Literal conversion uses exact decimal digits and the same ten-significant-digit,
ties-to-even rule as arithmetic, not binary host floating point. Invalid or
out-of-range literals are compile diagnostics; this does not defer a known
literal failure to runtime. Each arithmetic call rounds its own result once;
the compiler must not fuse/reassociate nested operations or promise one final
rounding for an entire expression.

## 4. Results, normal errors and native faults

| DR1 | Meaning in this Pocket contract |
|---|---|
| 0 | Success; declared result is usable after validation |
| 3 | Division by zero, including 0 / 0 |
| 4 | Numeric overflow after rounding |
| 5 | Numeric underflow after rounding |

Codes 1, 2 and 6 are unassigned here, not hidden keyboard or Counter statuses.
These are service-local statuses, not machine fault codes or a new R1 type.
Conforming Pocket methods must not originate unassigned status codes. If a
caller nevertheless receives any unassigned nonzero DR1, it treats that return
as an error: consume no result, stop the enclosing expression, discard pending
Set staging and propagate the exact nonzero status unchanged. Record an
unexpected-status contract violation in test evidence, not an automatic runtime
output effect. Do not turn it into success, map it to a guessed known code or
invent a Hard Fault solely because the status is unknown.
On nonzero status no result register is usable. Inputs and caller named fields
remain unchanged, except earlier successful, separate Set statements.
Scratch and NZCV may change. The enclosing method propagates the status and
must not synthesize a Decimal10 zero, stale result or Text success response.

Arithmetic uses canonical positive zero, normalization and ties-to-even.
No NaN, infinity, subnormal, saturation or silent flush to zero. Check final
exponent after rounding: E above +99 overflows, E below -99 underflows, while
exact cancellation to zero succeeds. Negate(zero) returns canonical zero.
No ordinary numeric error is converted to Hard Fault.

**Negate is total over valid canonical Decimal10 inputs:** it returns status 0
and the sign-reversed value (canonical zero for zero). It cannot originate
division-by-zero, overflow, underflow or any other ordinary nonzero status.
Invalid typed input still takes the integrity Hard Fault path. Keep the uniform
post-call DR1 check in caller lowering; mathematical totality is not permission
to skip ABI validation or ignore an unexpected nonzero return.

At every typed consumption boundary: verify CRC first, then supported tag,
expected type and canonical payload. Detected check/type/encoding failures
enter native Hard Fault, with no status fallback, correction or retry.
Never repair a failed check by regenerating its CRC.

The existing HARDFAULT pseudo-instruction / non-executable word is the candidate
unchanged-ISA lowering path, not yet physical qualification. A host exception
or direct simulator fault callback cannot stand in for executed validation.
Five check bits detect all single-bit errors but miss 35 of 2,016 double-bit
patterns; a passing CRC is neither authentication nor proof of untorn storage.

## 5. Display and bounded Text

Source Display(name) reads the value at that point in execution. Native
Display(Decimal10) formats only that supplied value. It changes no named data
or persistent calculator state and has no device/output authority.
Formatting is pure; reading a mutable name is not a timeless pure name-to-Text
mapping. Rendering/sending Text requires a separately reviewed bound effect.

Deterministic formatting:

- Zero is `0`; positive values have no leading plus.
- For normalized exponent -4 through +9 inclusive, use fixed notation.
- Otherwise use one leading digit, optional decimal fraction and `E`, followed
  by an explicit exponent sign and two exponent digits.
- Omit trailing fractional zeros and a now-empty decimal point; retain integer
  zeros needed to express the value. Negative nonzero values have one minus.
- No grouping, locale separators, display rounding, monetary padding or newline.

Formatted Decimal10 is 1–16 printable ASCII characters. The longest example
`-9.999999999E+99` is 16. Text transport is three checked R1 String pairs plus
raw DR8 length, not a pointer or new R1 tag. Its generic ceiling is 21 characters;
this method must return at most 16. Used chunks occupy consecutive slots from
the first. **Every used chunk before the last-used chunk contains exactly seven
characters; the last-used chunk contains the remaining one to seven.** All
later, unused slots are canonical checked empty Strings. Thus `386.5` has one
last-used chunk of five characters, not a short chunk preceding another used
chunk. A seven-character multiple ends with a full last-used chunk; no extra
used empty chunk is needed. For length L > 0, used count is ceil(L/7) and
last-used length is L - 7 × (used count - 1). Generic zero-length Text has three
empty chunks, but Display never returns zero-length Text.

Validate each
chunk's CRC/type/canonical padding, then total lengths, packing and method bound.
Detected malformed Text framing Hard Faults; do not truncate or return a numeric
status for malformed returned encoding.

For `386.5`: DR8 = 5, chunks are `386.5`, empty, empty.
For `-9.999999999E+99`: DR8 = 16, chunks are `-9.9999`, `99999E+`, `99`.
Display never returns the historical editable digit buffer.

## 6. Ownership, lifetime and resource budgets

All named application values belong to the **caller Thread CR5 Heap**, under
explicit named-instance reservations. There is no resident application DATA
object or per-value RW GT. Cooperating code in one Thread shares its trust
domain; different reservations are placement, not machine-enforced isolation.
Mutually distrusting callers require separately qualified Thread contexts.

Fresh-context preparation initializes declared Decimal10 fields once to checked
zero (0x32000000, 0), never two zero words. Repeated method entry, viewing,
compilation and binding inspection do not reset values. The current example
explicitly reassigns its inputs each invocation. Fields and reserved workspace
live with the prepared caller context; teardown/repreparation, not a calculator
key method, defines their lifetime.

Pocket has no required persistent X/Y/Z/T, keyboard flags, Entry or Count.
Its implementation may use private temporary values, not a hidden second owner
of user names. One explicitly reserved native workspace is reused by serialized
Pocket calls in that Thread. Recursive/re-entrant or overlapping calls into the
same workspace are outside this v1 contract. CALL/RETURN never switches CR5.

Portable source/artifacts carry symbolic field/workspace requirements, not
destination heap addresses. Preparation resolves these to CR5-relative offsets
in a destination-local derivative. A single localized body may be reused across
Thread contexts only when its required relative layout is valid in each;
otherwise prepare distinct localized copies. This is explicit placement, not
automatic per-instance heap selection or a hidden runtime offset registry.

**Planning ceilings for this exact example**, not claims of measured output:

| Heap component | Ceiling in 32-bit words |
|---|---|
| Seven named Decimal10 fields | 14 |
| Largest collective Set staging: three Decimal10 results | 6 |
| Caller liveness, Text and expression temporaries | 32 |
| Native digit arrays, controls, validation and formatting scratch | 691 |
| Total, before allocator alignment and Thread frames | 743 (2,972 bytes) |

### Why 209 digits, and what is not yet proven

The selected exact-alignment algorithm represents a nonzero value as a
ten-digit integer M times 10^q, where q = E - 9. With E in [-99, +99],
q lies in [-108, +90], a maximum difference of 198. Aligning two coefficients
to the smaller q therefore needs at most 10 + 198 = 208 digit positions.
Allowing one extra carry position gives a conservative **209-digit capacity**.
The two operand arrays and result array each reserve that capacity, one digit
per U32: 3 × 209 = 627 words. This avoids early digit loss during cancellation;
209 is an algorithmic upper bound, not a claim that all results need 209 digits.

This capacity is driven by exact Add/Subtract alignment, not Display or an
attempt to retain 209 quotient digits. Multiply needs at most 20 exact product
digits; Divide retains ten digits plus a guard digit and an exact remainder
for sticky rounding. Their implementation must separately demonstrate that
their chosen intermediate representations fit the reserved arrays.

The additional **64 words are an unproven planning allowance**, not a derived
or measured bound for controls, CRC, packing and formatting. Thus
627 + 64 = 691 native words and the 743-word combined budget remain proposed
resource ceilings, **not proof that the complete implementation fits**.
The 32 caller-temporary words likewise require emitted liveness evidence.
An implementation needing a 210th digit must identify the intermediate and
justify or correct its algorithm; it must not silently exceed a reservation.
Any necessary increase to these review ceilings stops for owner review.
This reuses arithmetic analysis, not the old stack lifecycle.

The compiler must emit a reservation map and maximum-live-temporary report,
prove no overlap with unrelated Thread state, and fail preparation if it cannot
provide the declared capacity. No runtime allocation or borrowed GT is assumed.
Larger programs need independently computed staging/liveness budgets; 743 words
is not a universal calculator requirement or physical RAM capacity.

Use an initial review ceiling of 4,096 executable words for Pocket and 512 for
the example driver, including their dispatch words but excluding LUMP metadata.
These are software planning limits, not achieved sizes or board guarantees.
Report instructions, headers, C-lists, API/source frames, padding, heap,
alignment and Thread frames separately in final saved/installed footprints.
Stop for review if these ceilings or destination capacity are exceeded; do not
silently omit embedded material, increase residency or change the FPGA.
Native loops must have documented finite bounds; no timing/throughput claim is
made until measured. Immutable constants stay in portable artifact material.

## 7. Acceptance vectors and visible review evidence

The [source example](../../simulator/cloomc/pocket_v1_named_values.cloomc) must
compile without rewriting its named-value expressions or using host arithmetic.
These are **expected results**, not newly executed native evidence:

| Named value | Decimal value | R1 word 0 | R1 word 1 |
|---|---|---|---|
| price | 125.5 | 0x34000212 | 0x55000000 |
| quantity | 3 | 0x24000030 | 0x00000000 |
| delivery | 10 | 0x3E000110 | 0x00000000 |
| total | 386.5 | 0x31000238 | 0x65000000 |
| goodsOnly | 376.5 | 0x38000237 | 0x65000000 |
| halfTotal | 193.25 | 0x20000219 | 0x32500000 |
| deliveryCredit | -10 | 0x29100110 | 0x00000000 |

Returned `386.5` Text pairs must be (0x9D333836, 0x2E350000),
(0x82000000, 0), (0x82000000, 0), length 5, status 0.
Words above are generated/checkable with the offline R1 reference; that alone
does not prove native arithmetic, compiler support or execution.

| Test | Required observation |
|---|---|
| Named reads | Bare value and Get produce identical validated words |
| Pre-state assignment | Starting a=1, b=2, Set({a: b, b: a}) yields a=2, b=1 |
| Duplicate destination | Two entries resolving to one field fail compilation |
| Individual failure | Divide by zero in Set returns 3 and preserves destination |
| Collective failure | Set({goodsOnly: 7, halfTotal: Divide(total, 0)}) returns 3; neither field changes |
| Unknown status | An isolated callee fixture returns 1, 2, 6 or another unassigned nonzero code: caller consumes no result, preserves pending Set destinations and propagates that exact status; fixture is not a conforming Pocket method |
| Short-circuit | A later expression is not executed after an earlier numeric error |
| Nested liveness | Multiply result survives evaluation/call of enclosing Add |
| Display clobbers | Live operands initially in DR4/DR5 survive through compiler-generated saves while all three returned Text chunks remain intact |
| Cancellation | Subtract(a, a) and Negate(0) produce checked canonical zero |
| Negate totality | Valid zero, both signs and exponent/mantissa boundaries return status 0; malformed inputs still execute native integrity faults |
| Division rounding | Divide(1, 3) gives 0.3333333333 |
| Even tie | Add(1, 0.0000000005) gives 1 |
| Odd tie | Add(1.000000001, 0.0000000005) gives 1.000000002 |
| Overflow | Multiply(9.999999999E+99, 10) returns 4, no usable result |
| Underflow | Divide(1E-99, 10) returns 5, no usable result |
| Formatting | Zero; fixed/scientific boundary exponents -5/-4 and 9/10; signs; 7/8/14/15/16 character results |
| Text validation | Wrong tag/CRC, noncanonical padding, nonfull early chunk or inconsistent length Hard Faults |
| Text packing | Lengths 1, 5, 7, 8, 14, 15 and 16 obey the last-used-chunk rule; reject gaps and extra nonempty chunks |
| Integrity | All single-bit flips and canonical/type rejection execute actual native fault branches; disclose CRC misses |
| CALL/RETURN | Real frame/continuation, software-preserved live values and derived capability keep bits |
| Dispatch encoding | Public indices 0–5 become wire selectors 1–6 exactly once and enter the intended bodies through the canonical table |
| Interrupted writes | Fault injection during a destination write reports no successful completion; do not require clean state or add rollback |
| Workspace bounds | Instrument exact-alignment extremes and other native paths; verify array indices and emitted non-array/caller liveness use against the proposed ceilings |
| Lifetime | Second invocation does not reset unrelated heap fields or reuse another Thread's workspace |

The IDE must distinguish source, compiler diagnostics, exact saved words,
localized bindings and observed named results. A test report must state which
layer ran: offline oracle, native simulator, exact-image replay or physical FPGA.
Do not replace physical observation with a transport acknowledgment.

## 8. Approval and evidence boundary

The owner approved this contract, including its ABI, six-method mapping,
evaluation, Text spelling/framing and planning resource ceilings, with all six
clarifications incorporated. Approval of a planning ceiling does not prove
the emitted implementation fits it: working-storage allowances still require
the specified liveness and bounds evidence.
Design approval is not a claim that implementation is complete and does not
authorize saved-artifact replacement, live rebinding or physical board commands.
The values of destination slot, base address, concrete saved identity, output
transport and measured code size remain **deployment selections/evidence**,
not unspecified arithmetic semantics or permission to guess bindings.

If implementing the contract reveals an ISA incompatibility, resource overrun or
missing native fault behavior, report the exact first blocker and stop for review.
Do not silently alter the ISA, precision, source API, confinement or evidence
standard. Scientific/v2 work, new helpers, saved-artifact replacement, live
Namespace changes, physical LOAD/START and second-FPGA portability qualification
are outside this design task.
