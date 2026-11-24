---
name: Compiler language provenance
description: Distinguish a wrong-parser diagnostic from a genuinely missing source identity.
---
Inspect the exact verified source before correcting a reported missing
abstraction declaration. A saved LUMP can contain explicit CLOOMC identity
while its optional manifest language field is absent.

**Why:** Forcing such source through assembly produced a false missing-identity
diagnostic. Adding or guessing an abstraction name would have changed valid
authored source instead of fixing the language handoff.

**How to apply:** Preserve explicit language metadata. When it is absent, use
the trusted compile API's supported full-detection mode. The worker accepts
`auto`, but the trusted API exposes that dispatch through `english`, not
`auto`; do not bypass the API or rewrite source to compensate.
