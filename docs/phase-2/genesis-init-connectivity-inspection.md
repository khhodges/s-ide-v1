# Retained-checkpoint initialization inspection

## Authorization and actual startup

After approving the bounded inspection and explicitly instructing the main chat
to proceed directly, the owner authorized this work under the existing
final-form bitstream work. Its queued task display is not an indication of
whether the inspection process is running. Do not launch another session based
on that display.

The one remote supervisor started on **24 November 2026 at 15:40:09.802915
UTC / 10:40:09.802915 a.m. Eastern**. Vendor startup was recorded at
**15:40:10.403966 UTC** and confirmed by the observer. The existing checkpoint
was found, copied into a fresh inspection directory and hash-checked before
opening. No new synthesis was launched.

The total remote execution limit is **900 seconds**, including inventory,
checkpoint opening, evidence collection and a termination reserve. The expected
outer deadline is **15:55:09 UTC / 10:55:09 a.m. Eastern**. No automatic retry
or time extension is authorized.

## Frozen inputs and provenance

| Record | SHA-256 |
| --- | --- |
| Corrected Verilog export | `705a042c1562082c4d2de2a6205196091c71a6eb2260364c44a56a164235a6be` |
| Inspection control profile | `64879a4a132f32ed6a1e4f7bfb6cdfbf9ad2a3a2a019ca460a372fade956d600` |
| Existing synthesized checkpoint, first observed hash | `da18134e33de9d053c4f46df82b64a62885074460a87c3ddcf08a4962330f89f` |

The original synthesis receipt, worker log, declared reports and original run
inputs are checked against retained hashes. The checkpoint must exist at the
expected location inside that completed run, with its modification timestamp
inside the original run's start/finish window.

**Provenance limit:** the original synthesis receipt did not record the
checkpoint hash. The hash above was first measured for this inspection.
Verified retained inputs, worker log, run location and timestamp tie it to the
completed run operationally; they do not provide a retrospective checkpoint
hash from the earlier receipt.

A before/after content inventory is used to detect changes to the original run.
All 111 frozen reference files and the previous synthesis inputs were also
verified locally before launch.

## Evidence method

The previous exact-alias collector verified one bit and left 62 unresolved.
This inspection derives each backing-register bit from the exact source
assignment, including the CRC mapping from alias bits 8–15 to backing-register
bits 0–7.

The collector records exact alias/backing nets, their direct output drivers,
cell identities, Q/G pins and explicit INIT values. Distinct drivers, unknown
INIT values, missing nets and unsupported mappings remain unresolved.
Similarly named cells are collected only as diagnostic candidates, never as
passing proof without the required source-net connectivity.

Twenty offline tests passed before launch, including missing/unknown/nonzero
INIT, incorrect pins, near-name rejection, ambiguity, same-driver aliases,
constant ground, recoded/removed state, bit offsets, forbidden commands and
execution of the Tcl collector against a stubbed checkpoint.

## Boundaries

- Open a copied, pre-existing synthesized checkpoint only; never save or
  overwrite the original checkpoint.
- At most two worker threads, shared build lock and a single persistent launch
  intent.
- No synthesis, implementation, physical optimization, placement, routing,
  bitstream/MCS generation, installation, activation or board operation.
- No missing checkpoint regeneration, automatic retry or time extension.
- Whole-design equivalence, timing, physical qualification and the final-form
  bitstream work remain open regardless of initialization coverage.

## Retained records and terminal status

Local evidence directory:
`generated-artifacts/genesis-init-connectivity-inspection-2026-11-24/`

Remote directory:
`/root/church-init-connectivity-20261124T153956Z-64879a4a132f`

Owned session: `church-init-connectivity-20261124T153956Z`.

**The inspection failed before collection.** The supervisor finished at
**15:40:57.628654 UTC / 10:40:57.628654 a.m. Eastern**, after **47.83 seconds**.
It did not time out. The vendor returned exit code `1`; the observer returned
zero only because retrieval and report-hash verification succeeded, not because
the inspection passed.

### Cause and evidence limits

The checkpoint opened successfully in about 37 seconds. Its FPGA part passed
the check, and the vendor log identified the expected
`church_wukong_xc7a100t` netlist. The inspector then rejected the checkpoint
because it assumed `get_property NAME [current_design]` must equal the source
top-module name.

The bare Tcl diagnostic was **`Unexpected checkpoint design`**. The inspector
did not print the actual property value, so that value is unknown. This is a
failure of the inspection's metadata assumption; it does not establish that the
checkpoint contains the wrong design. No connectivity collection was reached.

The supervisor's generic error, `Connectivity output missing`, is a consequence
of that earlier Tcl failure. Its critical/error-prefix lists are empty because
the Tcl exception was not printed with an `ERROR:` prefix. Empty lists must not
be described as clean or passing vendor evidence when the process exited `1`.

### Coverage and preservation

- New direct mappings established: **0**.
- Previous valid result retained: **1 verified bit, 62 unresolved**.
- This failed attempt's own accounting has 63 unresolved records because it
  produced no connectivity TSV; it does not invalidate the previous verified
  bit or imply 63 newly failing bits.
- Original run content inventory: **unchanged**.
- Residual owned vendor workers requiring termination: **0**.
- No retry, synthesis, implementation, bitstream generation or board operation.

All six declared evidence files were retrieved and independently checked against
receipt hashes and byte counts. The control payload and profile hashes were
also rechecked, and empty-evidence accounting was independently recomputed.
The original synthesis receipt and its prior verified-bit accounting remain
intact.

Terminal receipt SHA-256:
`ac130bc3de966e102f2baa940d5e3e66e11b95ff011a9c9592934b11c9c11d57`

The local `review.json` records the distinction between the failed attempt and
the retained earlier result. Any corrected metadata inspection requires a new
explicitly approved attempt; this run's controls and evidence remain frozen.

## Separately authorized corrected attempt

The owner subsequently selected **“Run one corrected inspection”**, authorizing
one new bounded attempt. It uses a fresh local evidence directory,
`generated-artifacts/genesis-init-metadata-corrected-inspection-2026-11-24/`.
The failed attempt's controls and evidence were not changed.

The corrected supervisor started at **15:55:57.283579 UTC / 10:55:57.283579
a.m. Eastern** on 24 November 2026. Vendor startup was confirmed at
**15:55:57.963978 UTC**. The independent 900-second outer deadline is
**16:10:57 UTC / 11:10:57 a.m. Eastern**, including a termination reserve.

| Corrected attempt record | SHA-256 |
| --- | --- |
| New control profile | `8c4c8dffaeecf186b8aba178ab2666e8eb4e49bf4e9b78dc5d3149fac7d0f7d8` |
| Required existing checkpoint | `da18134e33de9d053c4f46df82b64a62885074460a87c3ddcf08a4962330f89f` |

The metadata correction distinguishes an object's design label from its netlist
top. AMD's [UG835 link_design reference](https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/link_design?contentId=dmS0xeyvng_3ubseqw49wA)
documents design `-name` and module `-top` as separate concepts; the
[open_checkpoint reference](https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/open_checkpoint?contentId=Obd_rzB2J7s_qC1~sDBuXw)
documents creation of a new in-memory project from a checkpoint.

Rather than trusting a design label, this attempt requires the **exact
previously measured checkpoint hash before Vivado starts**, in addition to the
retained synthesis provenance checks. It records actual design/fileset property
inventories and names, checks the part and complete physical-port names and
directions, and cross-checks TOP metadata when exposed. Rejections include the
actual values. Tcl failures are explicitly printed with `ERROR:` and exit
nonzero.

Twenty-five offline tests passed, including differing object labels, absent
optional TOP metadata, wrong TOP, wrong part, wrong ports/directions, explicit
Tcl error reporting, the prelaunch checkpoint pin, and the original conservative
bit-accounting acceptance/denial cases. All 111 frozen references were verified
again before staging.

The remote directory is
`/root/church-init-connectivity-20261124T155544Z-8c4c8dffaeec`;
the owned session is `church-init-connectivity-20261124T155544Z`.
The corrected attempt completed at **16:01:45.405125 UTC / 11:01:45.405125
a.m. Eastern**, after **5 minutes 48.12 seconds**. It stayed within its
independent 15-minute limit.

### Corrected attempt result

**The inspection completed successfully, but full initialization acceptance is
still incomplete: 26 verified zero bits, 37 unresolved, zero observed nonzero
mismatches.** This advances verified coverage by 25 bits from the prior result.

The vendor exited `0`, the completion marker was present, and there were no
critical warnings, errors or process-abort signatures. The ordinary flat-netlist
floorplanning warning remained. The original run's content inventory was
unchanged, and no residual owned workers required termination.

Actual identity values explain the earlier guard failure:

- Design-object `NAME`: `checkpoint_retained-synthesis`.
- Design-object `TOP`: `church_wukong_xc7a100t`.
- Source fileset `TOP`: empty.
- Part: `xc7a100tfgg676-2`.
- All 11 physical-port names and directions matched.

The exact checkpoint hash matched the required prelaunch pin. The design label
was not the top-module name; the exposed design `TOP` metadata was correct.

| Source alias | Verified zero | Unresolved |
| --- | ---: | ---: |
| `route.result` | 1 | 0 |
| `route.state` | 2 | 1 |
| `runtime.bridge.core.fault_entry.$signal$8` | 22 | 0 |
| `runtime.bridge.core.fault_entry.stash.words` | 0 | 22 |
| `runtime.bridge.peripherals.sd.protocol.$signal$42` | 1 | 6 |
| `runtime.bridge.peripherals.sd.protocol.received_crc` | 0 | 8 |
| **Total** | **26** | **37** |

The passing bits are `route.result[0]`, `route.state[1:2]`, all 22 live bits
of the fault-entry signal, and SD protocol signal bit 3. Each has an exact
alias/backing-net mapping, unique direct Q driver and explicit scalar
`INIT=1'b0`. Original constant alias positions remain separately accounted.

All 37 unresolved records report `missing_net` for both the exact alias and
backing-net names. That does not establish a hardware initialization fault or
prove any particular optimization.

The supplemental cell inventory contains 634 diagnostic candidates. Of the 37
unresolved source bits, 28 have an exact expected backing-register cell-name
candidate with `FDRE` and `INIT=1'b0`; those are **not** counted as passing,
because the required source-net connectivity was not collected. The nine
remaining stash bits (13–21) lack an exact expected cell-name candidate too.
No merging, renaming or removal explanation is accepted without evidence.

### Independent local verification

After retrieval, all eight declared evidence files were independently checked
against receipt hashes and byte counts. Control payload/profile hashes and the
checkpoint pin were checked again; all 63 accounting records were recomputed
from the raw connectivity TSV and matched the retained report. All 111 frozen
reference files were verified unchanged locally.

Terminal receipt SHA-256:
`ebafe552d402add6a243933bfa45e64ba83490f05eb3d4206ba9abb0d1769101`

`initializationAuditPassed=false` and `inspectionAccepted=false` remain correct
despite successful process completion. Whole-design equivalence, timing,
physical qualification and the final-form bitstream work remain open.

The authorized corrected attempt has ended. No synthesis, implementation,
bitstream generation, board operation or further inspection was launched.
Any additional targeted Q-pin/source-correspondence inspection requires
separate approval.
