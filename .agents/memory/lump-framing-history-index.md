---
name: LUMP identity, framing, and history boundaries
description: Freespace validation per typ, T7/V1.3 self-definition, canonical T aliases, history retention, and update leases.
---

- [Freespace validation zone per typ](freespace-validation-zone-per-typ.md) — freespace scans must branch on lump typ: Thread uses the collision zone, Namespace skips; generic cw/cc bounds reject valid Threads
- [T7 freespace self-definition format](t7-freespace-format.md) — embedded API JSON must never carry token/issue (circular hash / identity rule); Mint validates framing only
- [Lump V1.3 self-defining freespace](lump-v13-self-definition.md) — 0xAB frame at word cw+1 (API JSON + optional source); JS/Python emitters must stay in lockstep; compile cache key must include tier
- [Canonical T vs lookup aliases](canonical-t-vs-lookup-aliases.md) — historical LUMP tokens may locate bytes, but only recomputed canonical T may populate W3 or drive promotion
- [Immutable LUMP history transitions](immutable-lump-history-transitions.md) — archive/current/sidecar/manifest commit together under flock; reserve with lexists and revalidate generation
- [History preview archive identity](history-preview-archive-identity.md) — historical previews must resolve the exact immutable archive named by the history record
- [Permanent history retention](history-retention.md) — delete only archives older than 30 days and outside the three newest versions; protect current and referenced artifacts.
- [Canonical LUMP update leases](canonical-lump-update-leases.md) — serialize by canonical dot-name with server-session ownership; keep compilation concurrent and narrow the shared publication lock
- [LUMP revision CAS destination identity](lump-revision-cas-destination.md) — compare the reserved active destination token, not a new content-derived candidate token or archived shared-token history
- [Live LUMP manifest uniqueness](live-lump-manifest-uniqueness.md) — publication retires conflicting live token/destination rows atomically while preserving immutable history
