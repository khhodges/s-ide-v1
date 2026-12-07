# Pocket — approved library publication

**Later selection:** [PocketLab](pocketlab-ide-qualification.md) now references
these exact revisions. “Unassigned” below describes the publication step, not
their current membership in saved Namespace designs. No FPGA installation is implied.

## Result

The owner-approved revisions are now in this development IDE's live library:

| Abstraction | Saved revision | Exact saved filename |
| --- | ---: | --- |
| calculator.Pocket | 1 | `calculator.Pocket.1.cb5251ef.lump` |
| example.PocketV1 | 1 | `example.PocketV1.1.dca1d286.lump` |

Both are **approved, binary-valid and unassigned**. Neither has a Namespace
slot or a resident installation. The API-only primary allocations are 32 KiB
and 8 KiB respectively; Full and Compact source companions are retained under
each exact revision's content-addressed bundle.

Open **Open saved LUMP**, then select the abstraction. Choosing **Latest
compile date** puts the new revisions near the top. The default A–Z ordering
also includes both names.

This is development-library publication, not promotion to the official
published site or publication of the Replit application.

## Verification

- Used the normal signed compile, save-plan, approval-intent and explicit
  protected-save confirmation routes. No direct writes to LUMP or approval
  metadata were used.
- Verified both source hashes against the reviewed candidate before publishing.
- Reopened each exact saved binary and verified original source through the
  normal latest-primary route, including linked source verification.
- Decoded all three retained profiles from each live revision's bundle.
  Pocket allocations are 32/64/64 KiB for API/Compact/Full; example allocations
  are 8/8/16 KiB. Bundle source hashes matched the published editing source,
  and each Full/Compact executable rebuild hash pair agreed.
- A real Chromium browser found both v1 entries in the ordinary picker, clicked
  each, and compared the editor text's SHA-256 to its approved source hash.
  All mutation requests were blocked during this read-only browser check;
  no write request was attempted.
- Namespace state, all retained design drafts, boot configuration and installed
  boot-image snapshots were identical before and after publication and inspection.
- The manifest gained exactly these two entries. Every previous manifest entry
  remained unchanged.
- Library consistency: **1,558 passed, 11 skipped, seven failed**. Before the
  operation: **1,542 passed, 11 skipped, the same seven failed**. The failure
  identifiers matched exactly; no new consistency failure was introduced.

The existing failures concern orphan/current manifest checks, historical
identity seals and four historical C-list encodings. They were not repaired
or hidden as part of this publication.

## Exact-byte references

Binary SHA-256 reported by the normal save and catalog:

- calculator.Pocket:
  `a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544`
- example.PocketV1:
  `89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36`

Source SHA-256:

- calculator.Pocket:
  `e9493d577c879bb13b145fbd8fa4b5e56433d3c6dce67948adb52f359b9314f8`
- example.PocketV1:
  `a09d986b0dbc2d0627c3097477e3d6aaac89fb8afb2f03dc5d0f00671b3219b8`

The receipt, browser checks and picker screenshot are retained in the ignored
`generated-artifacts/pocket-library-publication` directory. The source hashes
identify the published editing inputs, not an instruction to recompile them
for later image preparation. Use the exact saved filename and binary hash.

## Boundaries

No Namespace assignment, binding, preparation, execution or residency change
was performed. No hardware command, image upload, reset, START or bitstream
operation was performed. A complete FPGA image is not certified.

The next separately reviewable step is qualification of these exact saved
revisions through a disposable Namespace design, retaining the Thread-owned
CR5 allocations and an explicitly selected existing output interface.
