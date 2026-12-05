---
name: GT permission enforcement boundary
description: IDE-instance leaf ownership controls authored definitions; runtime M-bit operations are separate.
---

The IDE node identifies owned branches, not an allowlist of objects that a
program may reference. Foreign dot-name objects must remain usable.

**Why:** The owner explicitly corrected the interpretation: “that ide is only
used for some branches it is not a constraint otherwise foreign object can
never be used.” Requiring a trusted foreign permission entry for every
C-list reference incorrectly conflates use with definition ownership.

**How to apply:** Separate authoring/changing an owned definition from
referencing or importing an object. Do not demand local ownership, an alias,
or a manually provisioned foreign definition merely to compile a valid
foreign reference. Declaring requested permissions does not grant them:
actual capability authority remains subject to the specified binding and ISA
runtime checks. Do not solve this by renaming foreign objects, changing the
IDE node, adding blanket trust, or whitelisting each historical test name.
This correction supersedes older blanket foreign-reference admission
requirements below; definition ownership itself remains distinct and valid.

Each IDE instance owns its leaves in the global dot.name hierarchy and may establish or change their permissions. Human users need not be identified. This supersedes the earlier human-ownership and universally frozen-owner-permissions assumptions.

The project's chosen IDE node is `ide`; `ide1` was used while investigating save persistence.
The owner also explicitly approved local `ide` ownership for the Amoeba/Flag
candidate's Thread A/B, state/entries A/B, and application-entry A/B bindings,
replacing the assistant's undefined foreign `app` declarations.

**Why:** The generated candidates failed IDE compilation because raw offline
compilation had skipped trusted ownership checks.

**How to apply:** Use local declarations for these candidate bindings, not
new foreign definitions or inferred aliases. This approval does not establish
ownership of arbitrary `app` imports or authorize runtime binding.

**Why:** The user explicitly chose to restore `ide` to match the existing `ide.*` source.
**How to apply:** Do not leave temporary test node names saved. The approved local
Thread aliases include `ide.Thread.2` and `ide.Thread.3`, mapped to `ide.Thread2`
and `ide.Thread3`; do not extend this to arbitrary dotted names.

The programmer configures the IDE node on Namespace Design, not by editing a
server file or changing the browser Pet name preference. Save it explicitly with
confirmation; do not rename saved artifacts or alter the installed Namespace.

All declaration diagnostics must retain original editor locations through server
validation and response normalization, not only the browser compiler.
**Why:** A browser-only fix left ownership failures showing “Line 0” on real
compilation requests; the user repeatedly reported missing highlights.
**How to apply:** Cover the actual server ownership-error response with a
multi-capability source fixture and assert every returned line and name span.

**Why:** The user requested the ownership node as a programmer-facing Namespace
Design setting after compilation was blocked by a server-only node mismatch.

**How to apply:** Treat node changes as ordinary validated project configuration,
retain exact foreign definitions, and disclose any retargeted local aliases.

Namespace Design's main Save action must include a pending IDE node edit.
**Why:** A separately saved node field caused the page Save action to leave it
unsaved, so reload appeared to revert a successful save. An unchanged readback
is a persistence/interaction issue to investigate, not proof the user did not edit it.
**How to apply:** Verify the main page Save path, not only a dedicated field button;
stop on node-save rejection and disclose partial completion if the later table save fails.

An unchanged-looking node field must still be checked against the live server on Save.
**Why:** Another session can change the saved node while this tab retains the original
value; cached equality previously skipped saving the user's intended value.
**How to apply:** Keep Save available, compare against fresh state, preserve explicit
confirmation and CAS, and verify readback before reporting success in either design view.

The user explicitly confirmed that `Thread.2`, `Thread.3`, and `Boot.Thread` belong to this IDE through the Thread design page.

**Why:** These are locally authored Thread definitions, not foreign imports; their dotted display names alone had incorrectly triggered foreign/malformed hierarchy checks.

**How to apply:** Preserve their pet names and use trusted exact aliases under the assigned IDE node. This confirmation does not establish ownership of arbitrary imported Thread names.

**Why:** The user explicitly confirmed IDE-instance ownership, including allowing the owning IDE's UART_TX RW declaration despite the historical W default. SELF remains compiler-owned E.

**How to apply:** Resolve ownership from the canonical global dot.name and trusted IDE hierarchy configuration, never short names, broad textual prefixes, human accounts, device defaults, mutable live grants, or client ownership claims. Foreign references preserve their definitions. Missing hierarchy configuration requires an actionable configuration error, not inferred ownership. Changes create ordinary new saved revisions; never rewrite history or implicitly install or change Namespace state.

Keep provisioning simple: a server-managed IDE node assignment, not human sign-in or a new global registration service. An independent IDE needs a new assignment; tabs and restarts remain the same IDE.

Formatter setup validation is independent of individual leaf decisions: even a SELF-only candidate must report an unavailable or malformed hierarchy lookup before opening review. Preserve the compiler-owned SELF exemption in the leaf policy itself.

**Why:** A transport/setup failure must not disappear simply because no candidate row happens to need a local or foreign ownership decision. This does not authorize inventing a node or changing SELF ownership.

**Why:** The user approved explicit IDE-node setup and asked to keep it simple. A locally chosen string is not proof of global hierarchy ownership; assignment remains the operator's responsibility.

Hierarchy setup validation must not make empty, SELF-only, or NULL-only programs depend on an IDE node assignment.

**Why:** These declarations make no IDE-owned leaf claim. Requiring configuration before checking for ordinary leaves breaks standalone compiler attestation and bootstrap artifact publication.

**How to apply:** Validate configuration when authoring a definition or saving
settings, not as a prerequisite for every foreign reference. Keep
compiler-owned SELF and NULL exceptions configuration-independent; Settings
still reports the configuration's actual status.

Permission changes to a register-held Golden Token are a runtime M-bit concern, distinct from changing a leaf definition on its owning IDE. Permissionless Thread GTs remain valid for SWITCH/CHANGE. In `SWITCH CR12, Thread.1 ; CR6, #0`, the semicolon makes the remainder a comment: `Thread.1` is a pet name and must resolve through the active C-list to its current CR6 row.

Alias-key syntax and canonical hierarchy syntax are different contracts. Legacy Thread PetNames, including numeric and hash-separated instances, need exact configured aliases rather than fabricated canonical identities.

Offline candidate acceptance must exercise the same relevant checks as normal
IDE compilation. A syntax-only worker test does not prove the complete
compile/save path succeeds.

**Why:** The raw compiler and the IDE's additional validation can differ.
An existing rejection does not make that rejection architecturally correct.

**How to apply:** Retain exact source and diagnostics and distinguish syntax,
definition authoring, imported references and runtime authority. Do not
invent aliases, confer ownership or patch old executable bytes to obtain a
passing build.

The owner approved a narrowly scoped trusted, permissionless `Boot.Services`
Namespace reference, not ownership of arbitrary names under `Boot`.

**Why:** On 2026-12-03 the owner chose “Fix and test the configuration” after
the exact named peer reference existed but compiler permission admission failed.

**How to apply:** Keep this exact reference foreign and permissionless. Do not
infer local ownership from a Namespace's display name or order, broaden the
approval to neighboring names, or treat a peer-design reference as a runtime
grant. Applying a tested development configuration to the official IDE remains
a separate operation from local correction.

Keep approved release imports separate from instance-local IDE ownership.
Missing instance provisioning must remain an explicit failure, and a release
must not silently overwrite conflicting aliases or permission definitions.

**Why:** The ignored local configuration alone was not a verifiable delivery
mechanism for the approved `Boot.Services` correction. The owner authorized
preparing and testing a publishable update while preserving all other settings,
saved designs and LUMPs, without authorizing publication.

**How to apply:** Carry the exact reviewed import as a release input, preserve
unrelated settings and explicit node-save consent, and test the server's
effective configuration rather than relying on a successful local-file edit.

The user confirmed local IDE ownership of the generated Boot Namespace's
`Thread.2`, `Thread.3`, and `Boot.Thread` identities and authorized explicit
canonical aliases for these references.

**Why:** Their legacy display names alone did not establish authoring ownership.

**How to apply:** Preserve the explicit identity mappings rather than inferring
ownership from a slot, Thread type, or absence of permissions. This confirmation
does not extend to arbitrary imported Thread identities.

**Why:** Applying canonical-path grammar to alias keys blocked legitimate permissionless Thread declarations and made their intended configuration workaround invalidate unrelated authoring.

**How to apply:** Accept supported PetNames as alias keys while retaining strict canonical targets and exact-parent ownership. Test permissionless Thread references through actual compilation and saved-artifact publication, not just the policy helper.

**Why:** Definition ownership and runtime authority are different boundaries. A register operation cannot authorize rewriting a foreign IDE's definition, and a definition check must not ban legitimate runtime M-bit operations.

Pet-name resolution tests must establish the target's actual C-list binding from the saved artifact, not inject an assumed row. A configured Thread display name alone does not establish a C-list row. Do not infer that `Thread.1` universally means row 45.

**Why:** A synthetic row-45 fixture passed while the real saved CapabilityTest contained only eight entries and no Thread target; cache and compiler-path fixes alone could not resolve that missing binding.

**How to apply:** Keep syntax, permission-domain, target, and token-shape validation at compile/save time. Defer authority enforcement to the runtime M-bit mechanism. Pickers may show sensible existing defaults without making them a compiler prohibition. Feed names from live Inform GT rows, including Thread instance names, into the assembler's C-list pet-name map before compiling bare named `SWITCH` operands. Compilation can happen before Run or from a restored browser draft; in those states, recover the owning saved LUMP and resolve against its immutable C-list rather than requiring live CR6. Because assembly is synchronous, cache the exact immutable words while the saved LUMP is opened asynchronously; normalize the server's wrapped `{words: [...]}` response instead of assuming a bare array or waiting for a post-boot preload.
