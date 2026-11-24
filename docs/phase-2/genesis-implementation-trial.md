# Genesis implementation-only trial

## Approved scope

The owner selected **Run implementation trial** after reviewing one isolated
session with a **90-minute total remote budget**, including checks and cleanup,
two threads and no automatic retry. The proposed work was optimization,
placement, routing and bounded reporting from the existing hash-verified
synthesis checkpoint and unchanged constraints.

No resynthesis, source/constraint changes, timing waivers, DRC downgrades,
bitstream/MCS generation or board operations were authorized. Whole-design
equivalence and external SD qualification remain separate.

## First attempt: blocked before vendor startup

The finite remote supervisor started at **16:51:13.924753 UTC** on
24 November 2026 and stopped at **16:51:13.978519 UTC**, after **0.054 seconds**.

- Terminal status: **blocked**.
- `vendorExitCode=null`; no vendor process was launched.
- The checkpoint had not been opened or copied; no optimization, placement or
  routing ran.
- No implementation reports, routed checkpoint or bitstream were produced.
- No process cleanup was needed.
- The original-run preservation field is `null`, not a passing inventory check:
  the supervisor stopped before reaching the original-run inventory stage.

The cause was our preflight checker, not the FPGA design or Vivado. It scanned
the original hash-pinned clock guard for a forbidden `source` command but
matched that word in a standalone comment:

> arm must stay disabled, not become a second clock source.

The original assertion did not provide an error message, so the immutable
receipt's `error` field is empty. Offline reproduction against the exact guard
identified the false match. No vendor failure is inferred from that blank field.

Retained first attempt:
`generated-artifacts/genesis-implementation-trial-2026-11-24/`

Remote directory:
`/root/church-implementation-20261124T165102Z-54fc32fb747c`

| Record | SHA-256 |
| --- | --- |
| First profile | `54fc32fb747ce7eb56bf7c5378382c9afeb9e43037250638a41347e5af105e60` |
| Blocked receipt | `7072e15138ba3732434dee9e3c7dc0822b669ed2d8d536f8db69600ff493dc9f` |
| Required synthesis checkpoint | `da18134e33de9d053c4f46df82b64a62885074460a87c3ddcf08a4962330f89f` |

All controls and evidence from that attempt remain unchanged.

## Corrected preparation: not launched

A fresh local correction was prepared under
`generated-artifacts/genesis-implementation-trial-corrected-2026-11-24/`.

The executable implementation Tcl, original clock guard and custody helper are
byte-identical to the first attempt. The correction:

- Excludes standalone comments from the forbidden-command scan of the
  separately hash-pinned, reviewed clock guard.
- Still rejects actual forbidden command tokens, including `source`.
- Gives preflight assertion failures a nonempty error classification.
- Requires a fresh local owner-approval record bound to the exact new profile
  before its runner can stage any new session.

The existing stage, pin, clock, DRC-severity, log-bound and control-hash tests
were retained. Four regression checks additionally exercise the actual pinned
guard's comment, rejection of executable commands, exact-profile launch
approval and unchanged vendor inputs/limits. **All ten offline tests passed.**
All 111 frozen reference files were verified unchanged during preparation.

Corrected profile SHA-256:
`62333f8a967baa75cdc22197b31a980398c5791859bd202eccdc636a7759ecf7`

**No corrected session has been launched.** There is no operation record or
launch-approval record in that fresh directory. A new launch requires explicit
owner approval because the earlier approval prohibited automatic retries,
even though the blocked attempt never reached Vivado.

## Intended outputs if separately approved

The unchanged implementation script validates retained port pins, I/O
standards, default Error-severity DRC checks and the existing 25 MHz clock
contract. It then runs optimization, placement and routing once, and records
utilization, route status, timing including unconstrained paths, and DRC results.

If successful, a routed checkpoint remains in the isolated remote directory
with its hash and size recorded. It is not downloaded automatically. Only
declared bounded reports, at most 16 MiB total, are transferred; raw logs retain
their full remote identity when a bounded tail is downloaded.

Command completion is not physical qualification or release acceptance.
Negative slack, DRC violations, unconstrained paths and unqualified external
SD timing are not waived. The final-form bitstream task remains open.
