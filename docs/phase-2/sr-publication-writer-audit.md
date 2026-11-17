# SR publication writer audit

This is an audit of the tracked candidate, not authorization to install it.

## Qualified reader

The target-only SR reader uses ascending entries and the Namespace self-entry
bound. Six full-core tests execute actual SR instructions through CALL/RETURN
and retain the descriptor unchanged. These establish reader behavior under an
admitted binding; they do not establish every producer's admission policy.

## Unclosed producer obligations

| Producer | Evidence | Remaining obligation |
|---|---|---|
| Native SR publisher | Private `_PublishBinding` implements the ordered invalidation/field/seal sequence | No public installation path invokes it in the tracked source; protected receiver and pending-operation validation are not connected |
| Consolidated Mint creation | `create_data_slot_write` stores location, authority, seal, then cache | This is not the approved seal-last protocol. It lacks an explicit seal invalid for all intermediate pairs; cache is written after the seal |
| Consolidated Mint destruction | `Destroy` advances generation, clears descriptor fields and releases storage | Must prove each intermediate state invalid under the approved protocol, and separately prove cached-reference safety before reuse |
| Candidate bootstrap | Not established by the SR compilation report | Identify the exact generator/image, validate initial completed bindings and ensure absent entries cannot have valid seals |

The native publisher is private, so Mint cannot call it as a method. The
existing `docs/phase-1/sr-install-lump-api.md` already assigns executable
installation to InstallLumpM and reserves ordinal 16. Its register interface
is explicitly provisional following the direct-reception decision. Reconcile
that contract rather than inventing a raw public publisher that omits receiver
and pending-operation admission. Data creation/destruction must independently
meet the same publication invariant. Bootstrap needs its own evidence too.

The build remains `qualifiedForInstallation: false`; `--require-qualified`
rejects. No runtime flag, checksum by itself, host identity map, or matching
slot number substitutes for the missing producer guarantees.
