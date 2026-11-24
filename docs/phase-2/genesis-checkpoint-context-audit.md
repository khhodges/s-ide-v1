# Genesis project-to-checkpoint setup audit

## Why implementation remains stopped

The last trial verified all eleven physical I/O bindings, then stopped at a
pre-optimization check of the `NSTD-1` rule's configuration. The original
project-flow script explicitly set required DRC severities to Error.
The checkpoint-only runner assumed that setting was already present.

This follows two earlier setup stops: comment scanning before vendor startup,
and omitted deferred implementation constraints before optimization.
There is no justification for interpreting any of them as hardware failure,
resource exhaustion, placement failure or timing failure.

The last trial's receipt, logs and original-run preservation evidence were
hash-checked. No further vendor session, implementation retry or board operation
is underway.

## Context reconciliation

| Original project behavior | Standalone trial evidence | Required handling |
| --- | --- | --- |
| Source language, compilation order, selected source top | Existing synthesized checkpoint opens with correct hash, part and design TOP | Reuse the exact checkpoint; no resynthesis or source-file reinterpretation |
| Enabled baseline and SD candidate XDCs | Synthesis deferred physical bindings to a separate retained XDC | Load only the exact retained physical XDC; this now passed all eleven pin/standard checks |
| Explicit `NSTD-1` and `UCIO-1` severity set to Error | Trial checked for this setting but did not reapply it; `NSTD-1` condition failed | Read and log actual enabled state/severity, then restore only the original stronger Error policy in a separately approved run; do not waive or downgrade checks |
| Board input clock and generated 25 MHz user-clock checks | Those checks occur after the DRC-policy check and were not reached | Keep the original clock guard and report its actual measurements; no clock changes or guessed exceptions |
| Existing reset/UART false paths | Physical-only XDC intentionally contains none; no exception report was reached | Report checkpoint-retained exceptions against the exact original intent before claiming timing coverage; do not add exceptions to make timing pass |
| Board configuration properties such as voltage/configuration settings | Not established by successful pin checks; no bitstream is authorized | Inventory their actual retained values and separate trial DRC findings from later bitstream prerequisites; do not silently alter settings |
| Optimization, placement, route, post-route validation | Never reached by these trials | No fit, routed timing, DRC or physical-acceptance claim |

The original Error-severity setting is a stronger policy, not a timing or DRC
waiver. Nevertheless, applying it is not permission to launch another vendor
session: all prior single-attempt authorizations ended with their terminal
results.

## Diagnostic completeness before another implementation proposal

A complete setup check should record all actual/expected properties before
optimization, rather than stop with a generic combined-condition message.
At minimum, retain:

- Exact checkpoint and retained-XDC hashes.
- Part/TOP/ports and every physical pin/I/O standard.
- `IS_ENABLED` and `SEVERITY` independently for both required DRC rules.
- Actual clock objects, periods, MMCM/gate settings and connectivity.
- Existing timing exceptions and relevant board-configuration properties.
- A per-check pass/fail record that preserves missing/unknown values.

An offline harness must begin with the incomplete standalone context, not
assume preconfigured pins and Error-severity rules. It should replay only the
approved context-restoration actions and reject changed pins, disabled rules,
weaker severities, altered clocks and extra timing exceptions.

Any future trial should continue to require an exact executed success marker,
zero vendor status and expected output artifacts together. Echoed Tcl source
is not execution evidence, and missing downstream artifacts must not replace
the first actual failure.

## Current boundary

This document is a local audit of retained files and reports. It launches
nothing and grants no additional vendor or board authorization.

The narrow targeted startup accounting remains 54 physical zero-INIT mappings
plus nine proved-irrelevant source bits. Whole-design equivalence and physical
qualification remain open. The final-form bitstream task remains open.
