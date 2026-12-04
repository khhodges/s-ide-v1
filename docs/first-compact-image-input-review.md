# First compact image: saved-input review

## Status

**Original saved application pair blocked before image generation.**
This inspection bundle is not a reloadable image. The owner subsequently
selected a separate [minimal Lazy diagnostic](minimal-lazy-image.md), leaving
this saved pair unchanged.

The existing FPGA remains the target. No RTL, bitstream, board state, saved
Namespace design or saved LUMP was changed. This review used GET requests only
against the official working IDE at https://lab.cloomc.org.

The selected full-application startup software and exact saved binding must be
resolved before producing that application's candidate. Do not
rename this inspection bundle to an image or use its captured LUMPs as if they
were destination-bound runtime payloads.

## Frozen inputs

Read on 2026-12-04. Both designs were checked again after capturing all fourteen
exact selected binaries. Each binary was reconstructed from its exact-filename
word response and independently SHA-256 checked against its saved selection.
Server-reported trust is inspection evidence only; the capture tool does not
verify compiler approval signatures.

Snapshot identity:
`328d640640284b53f8103fda092c2b5579fc9aa61d16d1239318486f265f644b`

| Namespace | Saved design | Saved fingerprint |
| --- | --- | --- |
| Boot.Services | `37c6f22c3540415885135de72f3a9ba1` | `6109cbda9b407207ef034c31e94d75f04a35c8d2d79b1a6309dc0e1475d93691` |
| AliceMallory.Application | `4f5a2e9f240c40908c902ca3ab79fbb7` | `4d00209bf3652fedc1066baa88b4ca3f85ca59c6467bbf6c83d779201c23e7b3` |

Both declare 16,384 words, 64 slots and API output. These saved allocation
values were not silently shrunk or replaced by planning estimates.

The local development application copy differs from the official saved copy:
it still selects an `ide.Amoeba2` row against an `ide.Amoeba` artifact and lacks
the reciprocal Boot.Services row. The official pair above, not that stale local
copy, was frozen for this review. Neither environment was overwritten.

## Startup findings

### Application entry: exact first-method blocker

Selected `ide.Amoeba3` revision 6:
`ide.Amoeba3.1.ed1fe100.lump`

Binary SHA-256:
`cb6fa44eaadaabcd85c042f0008ec64cfe62e4cfad19e72bdbdbbfb0175b4bca`

Its integrity-covered API places `Start` at code word 2. Its symbolic CALL
record places `ide.threads.runNext` at that same word. The saved Namespace has
no `ide.threads` selection. Thus the first method-body operation cannot be
bound to a selected service; this is not merely an unused declaration elsewhere
in the artifact. The exact portable instruction at that site remains the
compiler's unresolved fault word.

The same artifact declares `ide.Namespaces`; the saved peer is named
Boot.Services. Do not invent an alias or authority to conceal that discrepancy.
This is static evidence from exact bytes, not a native execution pass.

### Boot/service entry: a different software profile

Selected `ide.Amoeba` revision 3:
`ide.Amoeba.1.a96ff89a.lump`

Binary SHA-256:
`84e82cd564162398c50bd4baf253881e02ffd3ffa9451664dd04d2d1111041da`

Its declared dependencies include `ide.ThreadA`, `ide.ThreadB`,
`ide.FlagStateA/B`, `ide.FlagEntriesA/B`, `ide.EntryA/B` and `ide.BootThread`,
none assigned under those names in the frozen service Namespace. This is the
older Flag-store profile, not evidence of the intended new Lazy test startup.
Not every unassigned declaration necessarily executes; do not claim a native
first-fault location from this inventory.

### Threads

- SYSTEM.Thread has no prepared continuation and remains intentionally dormant.
  This is legal, not a preparation defect.
- The **server-saved** Thread.2 and Thread.3 likewise have no prepared driver/
  actor bindings. A failed Bind may have left newer choices in the user's
  browser draft; this review makes no claim that those choices were never made.
- Both exact-pair binding preview requests return:
  “No binding for this exact Namespace pair. Either design or its artifacts
  changed; Bind again.”

## Reload handoff

The existing full-image path is the Genesis framed operation, not the older
single-Namespace upload. Its pure metadata codec requires exactly 131,072
bytes, Namespace Header V2, tail-anchored descriptors, a selected root and
explicit SYSTEM/SR role slots. Install and START are separate operations.

The saved pair's current composition path instead serializes ascending
metadata/tables. Passing those bytes through the Genesis route unchanged or
merely changing the format label is incorrect.

This identifies a **software packaging/handoff requirement**, not a reason
to change the FPGA. No claim is made about which bitstream is physically
installed; no board query or command was issued.

## Bounded verification

`tests/server/test_freeze_compact_image_inputs.py` exercises exact fingerprint,
filename/hash/header checks, mid-capture change rejection, safe new output
directories, explicit dormant Threads, first-entry missing CALL reporting and
GET-only capture. It does not import the live server.

The capture script exits with status 2 because it deliberately emits no
executable image. That is a reported preparation block, not a test failure.

Reproduce into a new output directory:

```sh
python3 scripts/freeze_compact_image_inputs.py \
  --origin https://lab.cloomc.org \
  --output generated-artifacts/compact-image-input-review-new
```

Generated inspection bundles are excluded from Git and deployment. They contain
the exact captured selected LUMPs, saved documents, machine-readable inspection
and a self-contained HTML review; they contain no ready-to-install image.

## Decision after this review

The owner chose the minimal Lazy Load test instead of the complete Alice/Mallory
worker startup. Its separate diagnostic avoids making the missing worker
initializer a prerequisite to this first test. The full saved application still
needs the missing native service and matching startup configuration; its saved
designs remain unchanged.

## Physical checklist after candidate preparation succeeds

1. Review exact image/payload hashes, placement, root, roles and startup binding.
2. With separate authorization, install while execution is held and require
   correlated READY evidence.
3. Separately authorize START of that exact installed image.
4. Observe the intended initially absent LUMP requested, received and installed.
5. Verify original native execution resumes correctly. A transfer ACK alone
   does not establish Lazy Load success.
