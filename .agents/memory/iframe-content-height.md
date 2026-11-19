---
name: Auto-height iframe layout
description: Avoid viewport-height feedback loops in stacked embedded planning panels.
---

Stacked panels inside a content-height iframe must size to content, not each
claim the full iframe viewport height.

**Why:** A heading and design panel both using viewport min-height caused the
parent's resize updates to grow the frame repeatedly. The Namespace selectors
were rendered but pushed hundreds of thousands of pixels below the heading.

**How to apply:** Give stacked embedded sections content-based minimum heights.
Verify initial-viewport controls and stable frame height in the real IDE iframe;
DOM presence, type checks, and a standalone screenshot cannot establish this.

Native dialogs in a content-height iframe also need placement within the
parent's visible slice of the frame, rather than the full iframe centre.

**Why:** A default-centred information dialog put its Close button below the
visible IDE viewport despite being considered visible by the browser.

**How to apply:** Bound the dialog's top and maximum height using the same-origin
frame rectangle and parent viewport; check mouse Close as well as Escape.
