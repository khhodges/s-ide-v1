---
name: Genesis IDE restart boundary
description: Restart means exact retained-image reload followed by matching READY and separate START, never legacy debugger fallback or catalog substitution.
---

Genesis IDE restart must use the exact previously installed source image,
bound to its board and bridge session. Do not choose a current catalog or
filesystem image when that source is unavailable.

**Why:** The legacy Reboot button queued a command the Genesis bridge refused,
then blamed an old bridge. Fixing that mismatch must not turn a restart into
unapproved adoption of different software, or mistake queued commands for
physical execution.

**How to apply:** Reload the retained source, correlate READY, require a fresh
live target, then separately issue and correlate START. In-memory source loss
after server restart or session replacement requires explicit image installation
again, not a silent fallback. Do not automatically deliver a Lazy payload.
Disable unsupported debugger controls and preserve lifecycle admission when
rejecting a command before serial transmission.

An unavailable restart must not leave the operator unable to explicitly install
reviewed software. Preserve a usable Genesis RAM-install path even when prior
execution and retained-source evidence are absent.

**Why:** After publication, protocol reporting was restored but both Restart
and Install remained disabled. Requiring reinstallation without an available
installation control left the operator blocked.

**How to apply:** Keep unsupported debugger actions separate from image
installation. An explicitly selected portable image contains bytes and roles,
not prior board/session consent. Bind it to the current verified target, confirm
RAM replacement, wait for READY, and leave START separate. Never infer that
missing server evidence means the physical board stopped.

Genesis confirmations must work inside restricted browser frames. Do not rely
on native JavaScript popups or form submission for destructive consent.

**Why:** A restricted-frame reproduction silently suppressed the native
confirmation and returned cancellation while the standalone test passed.
Even an HTML dialog's form-based close can be blocked without frame permission
to submit forms.

**How to apply:** Use an awaited in-page dialog with explicit button-driven
close, default Cancel/Escape behavior, visible pending/cancelled messages and
no command before consent. Exercise the actual flow in a frame lacking both
modal and form permissions, not only on a standalone page.

Clearing an abandoned upload is server bookkeeping, not physical recovery.
Never release a live session's operation merely because a timeout elapsed.

**Why:** Restarting the bridge during installation left an old-session operation
reserved indefinitely, while missing acknowledgement could not establish the
physical board outcome. Repeated server restarts did not address that boundary.

**How to apply:** Require operator confirmation that the previous bridge stopped,
an exact old command/session and a freshly verified current target. Reject
same-session, queued, changed and completed operations. Preserve the unknown
physical outcome, invalidate pending authority and require a fresh explicit
install and READY before START. Never retry UART work as part of clearing.
