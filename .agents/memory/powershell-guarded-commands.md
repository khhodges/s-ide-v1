---
name: Guarded PowerShell instructions
description: Keep a download/version guard and bridge launch inside one invocation when providing interactive commands.
---

Put verification and its dependent launch in the same invoked script block,
with terminating errors enabled. Do not provide a separate top-level launch
after a guard.

**Why:** When multiple commands were pasted into an interactive PowerShell
prompt, a version guard threw an error but the following separately submitted
launch still ran the old bridge. This did not mean the guard accepted it.

**How to apply:** Use one `& { ... }` invocation containing download,
validation and launch, with `$ErrorActionPreference = 'Stop'` scoped inside.
Test the actual downloaded version and never ask the operator to confirm hashes.
This concerns interactive command boundaries; it is not a claim that a
terminating throw fails to stop an ordinary script file.
