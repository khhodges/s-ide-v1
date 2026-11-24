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

## Corrected preparation and separately approved launch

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

The owner subsequently selected **Launch corrected trial**. That separate
approval was recorded against the exact corrected profile before running its
single-launch runner. The first failed attempt remains untouched.

Owned remote directory:
`/root/church-implementation-20261124T170018Z-62333f8a967b`

Owned session: `church-implementation-20261124T170018Z`.

The supervisor started at **17:00:31.982634 UTC / 12:00:31.982634 p.m.
Eastern** on 24 November 2026. The observer confirmed actual vendor startup
at **17:00:32.938231 UTC** with the expected checkpoint and corrected profile
hashes.

**The corrected trial ended with a constraint-validation error**, as recorded
below. It did not reach optimization or placement. No automatic retry or
budget extension is authorized.

## Corrected attempt: retained implementation constraints were not loaded

The trial ended at **17:01:42.909663 UTC / 12:01:42.909663 p.m. Eastern**,
after **70.927 seconds**, with vendor exit code `1`; it did not time out.

The checkpoint hash, part, actual design TOP and all physical port names and
directions passed their identity checks. The first actual Tcl error was:

> ERROR: IMPLEMENTATION_TCL: Incorrect retained pin or I/O standard for clk

The last executed phase was `checking_constraints`. There was **no optimization,
placement or routing**, and no physical fit, timing or DRC report was produced.
The error did not print actual pin/standard values, so those values are unknown;
the log does not distinguish an absent binding from an incorrect one.

The supervisor's terminal `error` says `AssertionError: Routed checkpoint
missing`. That is a **secondary artifact error**, not the first failure. The
vendor echoes the whole Tcl script into its log, including the unexecuted
completion-marker statement. The supervisor's substring check matched this
echo rather than an executed marker. The nonzero vendor status still correctly
prevented a success result, but the artifact assertion obscured the real error.

All six declared reports and their byte counts were independently checked
against the fetched receipt. The original run's complete before/after content
inventory matched; no residual owned workers required termination.

Corrected-attempt receipt SHA-256:
`8aaaf80324ff4348ef035e9342d8eb867b9aa28daf324e4f18bfe492e18f7c2c`

### Deferred constraint evidence

The original synthesis log explicitly reports that implementation-specific
constraints were deferred into:

`work/genesis_flat_trial.runs/synth_1/.Xil/church_wukong_xc7a100t_propImpl.xdc`

The copied checkpoint was opened without its original project context.
Our implementation-only runner did **not** load that deferred constraint file.
This is an omitted setup step, not a demonstrated FPGA resource or timing
failure.

The file's identity was already recorded in the original-run inventory.
A subsequent **file-only** retrieval verified its exact **2,408 bytes** and
SHA-256:

`2264c530f0e877c352488dd7893f23568f71784513fba16f0701a4191da6763e`

It contains source-provenance properties and all eleven originally approved
package-pin/LVCMOS33 bindings, including `clk=M21`. It contains no clock
creation or timing-exception commands. No vendor process was started to
retrieve or inspect it.

The local copy and separate diagnosis are retained under the corrected
attempt's `constraint-review/` directory. The original inputs, failed controls
and immutable receipt were not modified.

### Required setup correction before another trial

Any separately approved fresh trial must:

1. Load the exact hash-identified deferred implementation XDC into the new
   checkpoint copy before validation, not edit pin assignments or reload the
   full original timing XDC unnecessarily.
2. Preserve every existing pin, I/O-standard, clock and DRC-severity check;
   print actual and expected values before rejecting a mismatch.
3. Preserve the first vendor/Tcl error as the primary diagnosis. Accept a
   completion marker only as an exact executed output line, never a substring
   found in echoed source.
4. Test the actual retained XDC in the offline setup harness, including the
   missing-constraint case, rather than only fixtures that start preconstrained.

The former 90-minute authorization ended with this failed attempt.
The owner subsequently approved the specific retained-constraint correction,
as recorded below. Implementation, bitstream and board qualification remain open.

## Separately approved retained-constraint trial

The owner selected **Approve corrected constraint setup** after reviewing the
omitted XDC and the proposed fresh-run limits. A fresh local directory preserves
both earlier attempts:

`generated-artifacts/genesis-implementation-trial-constrained-2026-11-24/`

The new setup loads **only** the exact retained
`deferred-implementation.xdc` into its checkpoint copy before pin validation.
The XDC is unchanged and hash-pinned both as a staged payload and as an
original-run input. It does not recreate clocks or add exceptions.

The existing pin, standard, clock, DRC-severity and thread-limit checks remain.
Every pin/standard check now prints actual and expected values. Terminal
classification preserves the first actual vendor error and requires a separate
executed completion-marker line, zero exit status and routed-checkpoint output
before reporting completion.

### Local validation

Ten focused tests passed using the **actual retained XDC and original clock
guard**, with vendor commands stubbed only for offline execution:

- Successful constraint loading before optimization and all later stage calls.
- Missing implementation constraints still rejected before optimization.
- Wrong pin, wrong user-clock period and downgraded DRC severity still rejected.
- Optimization/placement/routing failures retained as the primary vendor error.
- The actual earlier failure log correctly classified without replacing its
  first pin error with a missing-checkpoint assertion.
- Echoed Tcl completion statements rejected; nonzero exit or missing artifacts
  cannot qualify as completion.
- Exact eleven-pin binding set, immutable XDC hash, restricted single XDC load,
  comment handling, payload hashes, provenance and unchanged limits.

All 111 frozen reference files were verified unchanged during preparation.
The new source and controls passed Python compilation and whitespace checks.
An initial local test-fixture variable-name collision was corrected before
these checks passed; it did not launch or alter any vendor attempt.

### Confirmed startup

| Record | Value |
| --- | --- |
| Profile SHA-256 | `bdb13907465ee22f44446c075e7403c9bd24814a88d5a3219f40519112956f8f` |
| Remote directory | `/root/church-implementation-20261124T171021Z-bdb13907465e` |
| Owned session | `church-implementation-20261124T171021Z` |
| Supervisor started | `2026-11-24T17:10:37.122342+00:00` |
| Vendor started | `2026-11-24T17:10:37.842811+00:00` |
| Total remote budget | 5,400 seconds including checks and cleanup |
| Thread limit | 2 |

The observer confirmed actual vendor startup against the exact expected
checkpoint and new profile. The deadline is approximately **18:40:37 UTC /
1:40:37 p.m. Eastern**.

**The retained-constraint trial stopped at the DRC-policy precheck** before
optimization. Its terminal evidence and context audit are recorded below.
No automatic retry or budget extension is authorized.

### Terminal result: physical bindings passed, DRC policy did not

The run ended at **17:11:44.424040 UTC / 12:11:44.424040 p.m. Eastern** after
**67.302 seconds**, with vendor exit code `1` and no timeout.

Loading the exact retained XDC resolved the previous pin-context problem:
**all eleven package-pin and LVCMOS33 checks passed**, with actual and expected
values printed for every port.

The first actual error, now correctly preserved in the terminal receipt, was:

> ERROR: IMPLEMENTATION_TCL: Required default Error-severity rule is missing or downgraded: NSTD-1

This is a **rule-configuration precheck**, not an observed `NSTD-1` design-rule
violation. The check combined enabled-state and severity conditions without
printing their actual values. It therefore does not establish whether the
rule was disabled, had a different severity, or both.

The original project-flow synthesis script explicitly performed:

```tcl
set_property SEVERITY Error [get_drc_checks $rule]
```

for `NSTD-1` and `UCIO-1` before checking them. The checkpoint-only runner
checked for that policy but did not restore the explicit setting. Thus more
original project context was omitted; it was incorrect to call the required
Error severity a verified tool default.

No optimization, placement, routing, clock-guard execution, DRC analysis,
timing report or routed checkpoint was reached. There is no resource-fit or
physical-qualification verdict. No resynthesis, bitstream or board operation
was performed.

All six declared report hashes and byte counts were independently checked.
The original-run before/after inventory matched, and no residual owned workers
needed termination.

Terminal receipt SHA-256:
`f23ae9525b75ff0062e8ee8164d57f55adf5ecb32276f0f3396c61d08efc458a`

**No further attempt has been launched.** After these setup failures, the next
step is a complete [project-to-checkpoint context audit](genesis-checkpoint-context-audit.md),
not another piecemeal vendor retry.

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
