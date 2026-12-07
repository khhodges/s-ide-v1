# Pocket named-value compiler — review checkpoint

**Current result:** [bounded source handling and isolated saves](pocket-bounded-source-handling-results.md).
Native execution returns the expected Text. Both artifacts now retain source
and pass signed compile/save/reopen routes in private storage. Live publication
and interactive saved-design qualification remain separate.

**Later bounded implementation:** [caller-preservation results](pocket-caller-preservation-results.md)
now measure 433 executable/dispatch words after adding the active-workspace
check and release. The 426-word measurement below records the earlier
compaction pass. Canonical dependency admission and Text RETURN remain blocked.

2026-12-07. **Compaction completed within the unchanged 512-word ceiling.
The compiler milestone remains incomplete: canonical dependency identity and
a simulator Text RETURN mismatch still block a working candidate.**

The subsequent [bounded CALL/RETURN comparison](pocket-return-comparison-results.md)
reproduced the difference with the same target instruction words: RTL retains
callee DR1–DR10; the simulator restores caller DR4–DR10. This is not physical
FPGA evidence, engine parity or an approved engine correction.

## Latest result: approved compaction pass

The owner chose optimization within 512 words, not a larger planning limit.
The unchanged source example now measures:

| Driver measure | Words |
|---|---:|
| Executable body | 425 |
| Method dispatch | 1 |
| **Executable/dispatch total** | **426** |
| Unused part of approved 512-word ceiling | **86** |
| Header, excluded from this ceiling | 1 |

This is 409 fewer executable/dispatch words than the first pass, about 49%.
Named storage remains fourteen words and caller workspace remains nine words.
This is **not** the total saved/installed footprint: C-list, API/source frames,
alignment, Thread frames and arithmetic implementation remain separate.

The changes use existing instructions only:

- One bounded CRC loop over the same protected type/payload bits and appended zeros.
- One seven-byte String loop, retaining printable-ASCII and canonical-padding
  checks and reporting the checked non-padding length in scratch DR6.
- Text framing compares each checked chunk length against its expected share
  of the total length, instead of emitting another 21 byte checks.
- Exact literal construction uses positive, in-range immediate chunks.

No required check was removed. No helper LUMP, resident DATA object, new grant,
DR11–DR15 scratch use, ISA change or hardware change was introduced.
The ceiling guard still rejects an intentionally oversized driver.

### Verification

- `node simulator/test_r1_native.js`: **650 native trials passed**:
  109 normal returns and 541 native Hard Faults. The five check bits still miss
  the previously disclosed 35 double-bit patterns; no stronger coverage is claimed.
- `node simulator/test_pocket_values_compiler.js`: **13 groups passed**, with
  40 native fixture runs, including exact literals, collective assignment,
  error propagation, corruption rejection and register/CR5 checks.
- Within those runs, **28 inline native Text-framing unit fixtures** cover
  all lengths 1–16 and twelve malformed outputs. They explicitly bypass the
  Display service CALL to isolate framing, and capture output before RETURN.
  They are **not** evidence of working Text transport.
- One separate **real Display CALL** reproduces the incompatible return ABI
  and asserts that the driver faults rather than reporting a successful result.
- Named-tuple compiler, Pocket source-contract, historical outline and offline
  R1 codec regressions pass. No broad-suite success is claimed.
- The restarted IDE loaded in Chromium without script exceptions. Invoking its
  public compiler measured the same 426 words, no size error, and the unchanged
  canonical-dependency error. This is not a Compile/Save/Prepare button workflow.

### Newly exposed blocker: Text cannot cross the current RETURN boundary

The reviewed contract places three checked String pairs in DR2–DR7 and the
length in DR8. Actual simulator CALL/RETURN preserves callee results in DR1–DR3,
but restores DR4–DR15 from the caller's protected frame. Therefore Display's
DR4–DR8 outputs disappear on RETURN. The same conflict affects an outward
Text return from the caller abstraction.

A concrete real-CALL fixture generates a valid checked Text result. After
RETURN, the caller sees its old DR4–DR8, including an old zero length; framing
then Hard Faults. A method writing a scratch register before RETURN does not
prove that the caller observes that write.

**This contradicts the earlier software ABI assumption. Compaction does not
resolve it.** Do not change RETURN, add hidden simulator transport, substitute
a pointer/mailbox interface, or claim a working Display without reviewing an
existing-ISA-compatible return convention. This finding concerns the current
simulator; it does not independently qualify physical FPGA return behavior.

**Subsequent review:** no corresponding DR4–DR15 restore path was identified in
the inspected RTL RETURN wiring. Do not infer a hardware restriction or adopt
a replacement transport from the simulator result alone. The
[Text-return review](pocket-text-return-review.md) recommends establishing the
intended return contract before changing the ABI.

The other blocker is unchanged: bare `Pocket E` lacks an explicit canonical
dot-name dependency identity. Public compilation still fails; the compiler's
lower-level method output is not an admitted or saved executable candidate.

The next controlled step is to review the Text transport mismatch and canonical
dependency mapping before resuming full compiler integration. No saved LUMP,
Namespace binding, live image or hardware state was changed.

## Historical checkpoint before compaction

The sections below record the earlier 835-word first pass and its tests. Their
size failure and pending size decision are superseded by the result above.

## What the first pass established

The new source-lowering component recognizes the reviewed Decimal10 declarations,
individual and collective Set, Get/bare-name reads, nested value calls and
Decimal10/Text return notation. Decimal literal conversion uses exact decimal
digits and ten-significant-digit ties-to-even rounding, not binary host
floating-point arithmetic.

Caller data and temporary accesses remain symbolic named-tuple references in
portable output. Unresolved accesses are native fault words, not inferred
CR5 offsets. Typed-zero initialization is recorded as a fresh-context
requirement; compilation and method entry do not initialize the live heap.
The lowering shares each type's native validation routine within a method.
It does not introduce another helper LUMP.

Collective results are staged before destination writes. Nested left operands
are saved before evaluating a right operand that can clobber registers. Every
normal service return is checked before its result is consumed; any nonzero
status propagates unchanged. No rollback after a native fault is promised.

## Why the reviewed example stops

| Measurement / condition | First-pass result |
|---|---|
| Driver body | 834 words |
| Driver dispatch table | 1 word |
| Counted against the approved driver ceiling | **835 words** |
| Approved driver ceiling | **512 words** |
| Separate LUMP header, excluded from that ceiling | 1 word |
| Symbolic named Decimal10 storage | 14 words |
| Provisional compiler workspace, including staging and continuation slot | 9 words |
| Largest collective staging within that workspace | 6 words |
| Native arithmetic workspace and service code | Not implemented or measured here |

The initial progress message's 836-word figure included the header. The
contract counts executable/dispatch words separately: **835 + 1 header**.
Neither number includes C-lists, API/source frames, padding, alignment or
protected Thread frames. This is not a saved or installed footprint.

The compiler reports `POCKET_REVIEW_CEILING` and removes the oversized method
output. There is no option silently raising the ceiling. The approved execution
contract explicitly requires an owner review at this point.

There is a second, independent blocker: `Pocket E` is a source dependency
spelling, but the normal compiler requires an explicit canonical dot-name for
an ordinary foreign capability. This pass preserves that diagnostic; it does
not invent an identity, relax the rule, select an old Pocket implementation or
grant runtime authority. The intended caller alias must be reconciled with an
explicitly selected canonical dependency before the public IDE compile can
be described as successful.

## Verified bounded evidence

Run:

```sh
node simulator/test_pocket_values_compiler.js
```

Nine check groups pass:

1. Literal conversion, ties-to-even boundaries and independent codec validation.
2. Parsing both Set forms, reads and nested expressions; symbolic portable accesses.
3. Malformed-source, duplicate-destination and type diagnostics.
4. Exact example size rejection and canonical-dependency rejection.
5. Native literal writes, collective swap and read return.
6. Native nested-call liveness with deliberately clobbering test services.
7. Statuses 3, 4, 5 and unexpected status 29 abort pending collective assignment.
8. Detected corruption executes the native invalid-instruction fault.
9. Browser module availability and declared script order.

The native checks use disposable simulator memory, actual instruction fetch,
CALL/RETURN, explicit isolated heap localization and native fault execution.
There are seven such executions within these groups. Test service bodies are
**liveness/status fixtures**, not Add or Negate implementations. Their selectors
are explicitly resolved only in the fixture and checked for exactly one
public-index-to-wire-selector increment.

These native tests deliberately exercise the lower-level frontend output.
They do **not** establish public IDE compilation, production preparation,
exact selected-API compatibility, complete Text framing execution, saved API
round-tripping, architectural-register sentinel coverage, whole-example
execution, native arithmetic, physical FPGA operation or cross-FPGA portability.
Those claims remain unavailable.

A separate real Chromium check loaded the served IDE scripts and invoked the
public browser compiler on the unchanged example. It reported the same
835-word ceiling failure and canonical-name diagnostic, returned no methods,
and produced no browser script exceptions. This checks the browser compiler
entry point, not an end-to-end Compile-button/Save/Prepare workflow.

The existing named-tuple compiler checks, Pocket source-contract checks,
historical outline checks and offline R1 codec tests also pass. No broad-suite
success is claimed.

## Recommended next decision

**Retain the 512-word ceiling and authorize a focused compaction pass first.**
Candidates include bounded Text-framing loops, sharing CRC code between native
type checks and more compact immutable literal material. None may remove a
required check, use DR11–DR15 as scratch, add a helper service, alter the ISA,
or weaken error/assignment semantics. Fitting 512 words is not yet proven.

Alternatively, explicitly revise the planning ceiling to 1,024 executable
driver words before continuing. That would accommodate the current first-pass
size, but would not certify the implementation, installed footprint, destination
capacity, saved dependency identity or hardware behavior.

After that decision, resolve the explicit canonical Pocket identity/alias,
finish source/API and preparation integration, verify Text results and the
remaining register/continuation invariants, then rerun acceptance checks.

No saved library revision, Namespace table, live binding, boot image, residency
policy, FPGA bitstream or physical board was changed by this work.
