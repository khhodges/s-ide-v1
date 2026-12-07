# Pocket named-value compiler — review checkpoint

2026-12-07. **Started, not complete. No working calculator or saved candidate
is claimed. Implementation is paused at the approved resource-review boundary.**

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
