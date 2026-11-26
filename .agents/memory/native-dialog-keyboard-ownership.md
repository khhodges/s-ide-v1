---
name: Native dialog keyboard ownership
description: Keyboard ownership when native modal dialogs are stacked above IDE overlays.
---

Native modal dialogs must own Escape and Tab while open, ahead of the IDE's
custom overlay keyboard handler.

**Why:** The shared capture-phase overlay handler can consume the event before
the native dialog receives it, closing the underlying preview instead. A dialog
keydown handler alone does not prevent that conflict.

**How to apply:** Test nested dismissal with the underlying preview still open;
the shared overlay handler must defer to native modal keyboard handling.

Protected-change review must also be an explicit temporary input owner under
the Save activity lock. Keep the rest of the IDE locked; restore the save's
lock when the review closes rather than unlocking the whole operation.

**Why:** The commit-stage lock intercepted even programmatic clicks at window
capture before document listeners could observe them. This was mistaken for
browser automation input failure until the user reproduced it.

**How to apply:** Test the review renderer and activity lock together, including
Confirm, Reject, Tab, Enter and Escape. When document event logs are empty,
inspect window capture guards before attributing the failure to the browser.

Use browser-enforced modal focus ownership when a blocking dialog must resist
background editor focus requests; `aria-modal` on an overlay alone does not
make the rest of the document inert.

**Why:** Catalog entries could remain clickable while the user reported its
search field unselectable. Fresh-session typing worked, so it did not establish
the cause in the affected session. Native modal containment can be verified
independently by attempting to focus a background editor.

**How to apply:** Verify typing, outside focus requests, Escape, explicit Close,
reopening and focus restoration. Describe containment improvements separately
from a confirmed diagnosis when the original session cannot be reproduced.

Native modal focus containment alone does not isolate keyboard events from
background document handlers: they can still cancel the browser's text-entry
default action.

**Why:** A real-browser catalog test with a competing document capture handler
reproduces blocked typing even though the search field retains focus.

**How to apply:** Give the active catalog temporary keyboard ownership without
preventing native editing; release it on close. Test real typing and rendered
filter results with a competing handler. Preserve existing save locks and nested
dialog ownership, and do not claim this proves the original session's cause.
