---
name: Runtime M metadata contract
description: Approved CSI4 runtime recipient records and lifecycle for Genesis-directed image replacement.
---

## Approved contract

The owner approved this contract on 2026-11-22. Contract approval is not
permission to implement, run tests, activate images, or operate hardware.

**Why:** M authority must remain Genesis-configured, with runtime image
replacement rather than application-specific executable identities compiled
into the bitstream. Metadata belongs to the same approved image command,
not a separate authorization process.

**How to apply:** Obtain the next bounded implementation approval separately.
Keep existing CSI3 and legacy Wukong framing unchanged; use CSI4 for this
runtime-metadata profile.

### Framing and records

The IDE automatically derives the selected SecurityRegulator recipient records
from the exact selected image, under Genesis direction. BEGIN carries:

existing Boot metadata → recipient count → recipient records → existing image
digest → image bytes.

Capacity is two runtime recipient records for the current two-Namespace
candidate. Count zero grants no M authority. Each record has six
little-endian 32-bit words, in order:

1. Namespace base: absolute byte address.
2. Namespace limit: cached word bound.
3. Namespace sequence: 9-bit version.
4. Execution GT: exact executable identity.
5. Execution base: absolute byte address of its code view.
6. Execution limit: cached code-view word bound.

Addresses are word-aligned; limits use 21 bits. Count and field ranges are
explicit format checks. Do not add a second image digest, key, signature,
name-based hardware grant, separate metadata approval, or cross-reset
freshness check.

### Lifecycle and access

- BEGIN holds execution, invalidates prior runtime grants and stages records.
- FINISH retains existing received-RAM digest and Boot validation.
- Authorized START captures records with the existing Boot binding and image
  epoch; no separate grant acknowledgement.
- ABORT, reset, a new BEGIN, or loss of the existing live binding invalidates
  grants.
- The existing Namespace/executable matcher controls M-object access. Empty or
  invalidated records deny access, never fall back to the historical
  Namespace-execution gate.
- The existing M-control capability remains necessary. Metadata does not set
  M bits; SecurityRegulator uses DWRITE.
- CALL/RETURN clearing and SWITCH consumption remain unchanged.

The contract does not enable fault recovery or establish full native
cross-Namespace handoff qualification.
