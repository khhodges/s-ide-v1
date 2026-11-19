---
name: IDE interaction rules
description: Pointers for layout, browser events, dialog behavior and visible progress.
---

- [Header grouping](compact-header-grouping.md): approved control grouping.
- [Touch refresh](wide-touch-refresh.md): wide-screen pull-to-refresh boundary.
- [Dialog keyboard ownership](native-dialog-keyboard-ownership.md): nested native modals own Escape and Tab.
- [Visible binding progress](binding-progress-visibility.md): verify real paint frames, not DOM changes alone.
- [Save progress feedback](save-progress-feedback.md): visible working indicator; save success stays distinct from simulation preparation.
- [Resize evidence](resize-error-evidence.md): attribute actual failures before changing layout.
- [Persistent Thread strip](thread-strip-visibility.md): configured Threads stay visible across views and execution states.
- [Built Namespace headings](built-namespace-header-visibility.md): title, Refresh and Thread tabs stay visible while content scrolls.
- [Editor LUMP menu](editor-lump-menu.md): retain the requested LUMP dropdown in the editor toolbar.
- [Native menu focus](native-menu-route-focus.md): fragment navigation can dismiss an open native select during delayed startup.
- [Namespace lightning marker](namespace-lightning-marker.md): one selected-row bolt, not a bolt beside every eligible entry.
