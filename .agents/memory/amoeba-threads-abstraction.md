---
name: Amoeba threads abstraction
description: Owner's review direction for hiding worker configuration behind threads.runNext.
---

During the 2026-11-26 interface review, the owner specified that Amoeba only needs to connect to one abstraction called `threads`, abstracting workers of any number, through a method such as `runNext`. The owner also clarified that Amoeba can loop over other things, including another Namespace.

**Why:** The saved fixed ThreadA/B/C dependencies expose worker implementation details and constrain Amoeba to a particular application configuration.

**How to apply:** Review a composable Amoeba loop rather than making Amoeba the worker registry or binding it to three specific workers. Keep worker configuration behind `threads`. The precise return/yield contract, instance-store binding, and cross-Namespace invocation remain to be reviewed. These statements authorize a design direction, not saved-artifact replacement, ISA changes, installation, or hardware operations.
