---
name: Namespace public names
description: Use exact dropdown names for Namespace profiles in the IDE and reports.
---
The two-Namespace planning view must expose Namespace A and Namespace B
selection as its normal entry view, rather than showing a fixed target first.

The owner's next-build goal is for this page's memory glass to reflect the
two selected Namespaces A and B. Keep both selectors and the Switch/preview
buttons on one compact desktop row; wrap only when the viewport requires it.

**Why:** The owner asked to focus on this page and reclaim its unused top space
before further memory-layout work. A fixed target illustration is not a
substitute for the selected pair's layout.

**Why:** The owner interpreted hiding those choices behind saved-layout
inspection as removing selection and explicitly requested restoration.

**How to apply:** Keep the fixed target preview available separately. Preserve
the single-image preparation flow and do not treat planning choices as approval
to bind, save, load, or send an image.

The Namespace dropdown names are the public naming authority. Use their exact
wording in profile banners, inspection views, and user-facing reports; do not
substitute internal keys or aliases such as NewLayout or Legacy Namespace.

The user requires Namespace Table and Development Image to always show the
same selected item, including development and testing views.

The Namespace's name is the name defined when the user creates it. The user
confirmed this is existing expected behavior, not a new naming proposal.

**Why:** Conflicting names and independent selections obscure which Namespace
is being developed or tested.

**How to apply:** Treat both pages as views of one selected Namespace, not
independent pickers. Keep design identity distinct from exact built/tested
revision evidence; synchronizing selection must not imply installation,
discard drafts or rewrite immutable images.
Use the creation-defined name throughout; development/testing status, layout,
build labels and revision identifiers must not replace that name.

Selection identity must be independent of content fingerprints.

**Why:** Saving changes the fingerprint, and two independent named copies may
initially contain identical bytes. Neither should rename or merge the user's
selected Namespace.

**How to apply:** Synchronize the persistent design identity across pages;
resolve exact saved/build revisions separately for inspection and execution.
Navigation must not trigger compilation or hardware transfer.

For runtime-image reload verification, the user explicitly selected **New
Layout**, the design that runs in the Simulator, rather than a legacy Wukong
factory projection.

**Why:** The user corrected the candidate selection after the legacy layout
was described. Transport convenience does not authorize substituting layouts.

**How to apply:** Follow New Layout's exact saved selections and report loader
incompatibility explicitly; do not quietly fall back to a legacy image.

For New Layout hardware support, correct the underlying implementation rather
than adding legacy-layout workarounds. The Namespace starts at address zero and
ascends; retain the agreed metadata, self and entry-Thread meanings.

**Why:** The user explicitly confirmed ascending placement and said, “Lets
avoid workarround in favor of doing it right,” after the hardware mismatch
was established.

**How to apply:** Align boot, descriptor interpretation and loader validation
to the agreed contract. Do not substitute legacy artifacts, introduce slot
aliases, or weaken security gates to make an upload appear successful.
Implementation direction is not authorization to flash the physical FPGA.

The user approved preparing a separate guarded hardware candidate for New
Layout, with boot-slot versions and referring capabilities changed only in the
isolated copy. Preserve the saved simulator layout and original LUMPs.

**Why:** The user explicitly approved the guarded-candidate proposal after the
required boot-pair version changes were explained.

**How to apply:** Retain the candidate's guard rather than regenerating it.
This approval does not authorize publishing the copy into the saved design,
synthesis, installation, or flashing.

**Why:** The user rejected an audit whose headings did not match the dropdown,
then explicitly requested standardization on the dropdown names.

**How to apply:** Keep storage keys and saved selections unchanged. Reuse the
shared public labels and test them against the dropdown options.

Namespace labels and version links open the exact assigned LUMP, never a
separately associated source file or a newer library revision. Non-LUMP labels
open their object definitions. Missing assignments and missing embedded source
must be explicit. Standalone .cloomc files remain accessible through File Open.

**Why:** The user rejected competing source-file and saved-LUMP label meanings,
and explicitly approved independent files only through File Open.

**How to apply:** Ignore historical authoring associations for label navigation
without deleting those files or rewriting saved assignments. Preserve drafts
and keep navigation separate from compilation, simulation, and hardware.

Switching between assigned LUMPs is document navigation, not a source
replacement comparison. Preserve the outgoing draft under its owner.
**Why:** Showing SelfTest versus Alice's absent source as a deletion diff
misrepresented a label click. Empty-editor checks do not cover this case.

Every LUMP preview must identify the exact LUMP and show its declared named
C-list; a revision number and raw hex alone are not an adequate LUMP display.
**Why:** The user explicitly reiterated, “A LUMP is a LUMP always show it correctly.”
**How to apply:** Decode names from the selected artifact, distinguish naming
Namespace from runtime placement, and distinguish symbolic rows from localized
tokens. Historical previews must not borrow current-state identities.

Give the C-list highest prominence and the API equal importance to source.
**Why:** The user explicitly stated the API is equally important and the C-list
even more so.
**How to apply:** Show decoded named capabilities first, with an always-visible
saved API before source and raw binary. Do not hide the API behind disclosure.

Duplicating a saved Namespace initializes an independent design, not a new
test certification or activation.

**Why:** The user wants to start new Namespaces from tested copies. Exact
selections should be retained without suggesting subsequent edits are tested.

**How to apply:** Preserve source selection identity and keep the original
unchanged; duplication must not implicitly bind, install or inherit approval.

The owner named the physical Lazy CALL diagnostic's primary and inactive peer
Namespaces **NamespaceOne** and **NamespaceTwo** for IDE selection.
**Why:** Anonymous runtime regions were not discoverable in Namespace viewers.
Naming is not permission to convert their historical layout, change sealed
image bytes, or activate anything on the FPGA.
**How to apply:** Preserve exact diagnostic provenance and distinguish original
image inspection from later Lazy-installed state and live RAM readback.

Named diagnostic Namespace rows must retain normal slot navigation: LUMP labels
open the exact selected code in the Editor; other labels inspect their object
definitions. Read-only Namespace inspection is not permission to omit links.
Use the same column format as other Namespace tables, and visibly identify
Lazy-load LUMPs with their sizes and locations rather than hiding their policy
inside original-image prose.
**Why:** The owner immediately reported the plain-text diagnostic rows as broken
because clicking test.DualBoot did not open its code.
The owner also explicitly requested the standard table format and Lazy LUMPs.
**How to apply:** Use the shared draft-preserving editor navigation and retain
original bytes plus separately verified source. Never substitute a current
same-name library LUMP or mislabel external source as embedded.

Memory Glass **Edit** must also navigate to the selected exact object.
Read-only snapshot provenance must not disable a button that only opens code.
**Why:** Namespace Table links worked, but Memory Glass still gated navigation
on an editable-design identity and left its Edit button disabled.
**How to apply:** Keep navigation identity distinct from write authority and
verify the actual Edit button in each viewer, not just the shared navigation
helper or a different entry point.

Explicit Namespace links must outrank startup defaults even while the catalog
and initial design load are resolving.
**Why:** An initial profile fetch could start after catalog lookup began and
silently discard a requested named selection.
**How to apply:** Keep the explicit selection pending across both asynchronous
startup stages; never replace it with a successful-looking default selection.
