---
name: Amoeba threads abstraction
description: Owner's review direction for hiding worker configuration behind threads.runNext.
---

During the 2026-11-26 interface review, the owner specified that Amoeba only needs to connect to one abstraction called `threads`, abstracting workers of any number, through a method such as `runNext`. The owner also clarified that Amoeba can loop over other things, including another Namespace.

**Why:** The saved fixed ThreadA/B/C dependencies expose worker implementation details and constrain Amoeba to a particular application configuration.

The owner subsequently specified that giving another Namespace its turn is a programming task using existing `SWITCH`, and requested a recast of Amoeba around this design.

The owner requires the recast to remain the existing `ide.Amoeba` abstraction as a later saved version, replacing its current version rather than introducing a differently named abstraction.

**Why:** The owner explicitly corrected the separate-candidate framing: “not create a new name, just a later version.”

**How to apply:** Preserve `ide.Amoeba` as the canonical name and preserve older immutable history through the normal revision-save path. Do not invent a parallel dispatcher abstraction. Distinguish advancing the saved abstraction from adopting that revision into an already prepared image or activating hardware.

**How to apply:** Use a composable Amoeba loop rather than making Amoeba the worker registry or binding it to three specific workers. Keep worker configuration behind `threads`, and use existing `SWITCH` for Namespace handoff rather than proposing new machine mechanisms. Exact Thread-manager ABI and instance-store binding still need implementation decisions. The later-version instruction supersedes the earlier candidate-only framing for the saved abstraction; it does not authorize image activation, ISA changes, installation, or hardware operations.
