---
name: Resident installation execution isolation
description: Background installation must not splice capability and code contexts.
---
Treat executable code and its c-list as one live execution context. Installing an unrelated resident is not permission to activate it; explicit direct-run activation is separate from the prepared boot selection.

**Why:** A background resident installation reproduced a WukongCallHome DWRITE permission fault by replacing CR6 while retaining Wukong CR14. It reproduced the fault class, not the exact BTN capability shown in the original screenshot.

**How to apply:** For loading, lazy deployment, and direct-run changes, verify both live views stay paired, unrelated installations leave them untouched, and explicit activation does not change the prepared boot selection.

Freezing an approved running configuration does not freeze the separate editable Namespace design.

**Why:** The Clear workflow must permit preparing the next image without altering the current machine; conflating these authorities blocks legitimate design changes.

**How to apply:** Restrict live-memory writes while allowing staged design edits. Display those edits immediately, but keep their effects separate from saved state and active execution until their respective explicit actions.

An idle instruction engine does not prove that IDE execution is stopped.

**Why:** The Run controller remains active between asynchronous batches while
the engine flag is false. Pending loading, boot and preparation work can also
resume or replace execution after an ordinary browser event.

**How to apply:** Gate simulator-memory publication on the complete control-plane
idle predicate, both before review and immediately before writing. Recheck after
asynchronous lookups; an earlier idle observation is not a publication lease.