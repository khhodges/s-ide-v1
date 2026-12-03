---
name: Visible binding progress
description: Bind must visibly present each C-list during processing, not only at completion.
---

The user requires C-list windows to appear progressively while Bind works.
DOM changes alone are not evidence that progress appeared on screen.

**Why:** The initial implementation passed DOM tests but the user saw no
intermediate steps. Network chunks can coalesce multiple progress events and
the browser can complete all their updates before painting.

**How to apply:** Verify intermediate windows across browser paint frames,
including a response containing all events in one chunk. Distinguish per-entry
binding evidence from final confirmation that the Namespace save completed.

Official durable binding must run on the thread that owns the request's
Namespace/history locks. Do not wait for a background binding worker while
holding those locks and buffering its response.

**Why:** The official durability boundary must finish and verify persistence
before sending success bytes. Waiting there for a worker that needs the
request's reentrant locks creates a deadlock; local streaming alone misses it.

**How to apply:** Preserve the durability boundary and lock ownership rather
than releasing safety locks early. Test the reviewed request together with
official persistence in a disposable process with a bounded deadline. Buffered
progress may arrive in one chunk, so the browser paint rule above still applies.
