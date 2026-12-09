---
name: Temporary open bridge bring-up (restored)
description: Historical record of temporary open-bridge mode and its restoration to authenticated pairing.
---
On 2026-11-24 the owner approved temporary bridge-only security removal for
multi-board bring-up. On 2026-12-09 authenticated board identity and bridge
pairing were restored (`BRIDGE_SECURITY_DISABLED = False` in
`shared/bridge_connection_policy.py`).

**Why:** Multi-board bring-up trials completed, and retained physical
qualification evidence must bind to a verified board UID rather than temporary
`unidentified-...` routing labels.

**How to apply:** Keep `BRIDGE_SECURITY_DISABLED = False` by default. Physical
hosts that downloaded an earlier open-bridge standalone script must re-download
`/dl/wukong-bridge` after the server is restarted/republished so the embedded
policy matches. Do not re-enable open-bridge mode without explicit owner
approval.
