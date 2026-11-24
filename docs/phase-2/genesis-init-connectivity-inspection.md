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
