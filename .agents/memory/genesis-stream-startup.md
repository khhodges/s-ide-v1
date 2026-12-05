---
name: Genesis stream startup
description: Distinguish attaching mid-frame to active native UART output from malformed FPGA traffic.
---

A new serial handle is not necessarily the beginning of a framed stream.
Continuous application output can make the first received byte a body byte or
a closing delimiter. The strict fresh-stream decoder can reject that starting
position even when subsequent complete frames are valid.

**Why:** A receive-only physical capture after a v33 startup error began inside
an application frame. Offline inspection of its complete-frame suffix yielded
valid application output, a checked-return marker, and the known diagnostic run
prefix. The reported framing error was not evidence that native execution had
failed or that the FPGA needed replacement.

**How to apply:** Preserve raw receive-only evidence and distinguish offline
inspection of a bounded capture from live decoder resynchronization. Do not
reset the failed decoder, scan garbage, change strict defaults, or automatically
retry commands. Any explicit startup-alignment policy requires review and must
retain bounded acquisition, visible discarded-prefix accounting, strict
post-acquisition validation, and unchanged command/epoch authorization.
