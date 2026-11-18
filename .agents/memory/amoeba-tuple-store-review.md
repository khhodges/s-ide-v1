---
name: Amoeba tuple store review
description: Single-Thread Amoeba context and generic named data/GT storage before Q and Flag.
---

Each Amoeba execution context manages one Thread, not an A/B pair. Its private named tuple store is the starting point for generic Q and Dijkstra Flag abstractions.

**Why:** In the 2026-11-18 review the owner corrected the fixed two-Thread model and preferred generic abstractions for long-term value, while accepting the specialised FIFO as a tradeoff.

**How to apply:** Do not carry fixed ThreadA/ThreadB selection into the general design. Recode later: this review does not authorize implementation. For the Flag case, the agreed logical tuple is name, message, GT; names resolve at compile time. Amoeba offers Read/Write with ordinary data accessed through CR5 and GTs stored in C-list rows. Do not invent a register for that C-list or conflate its rows with ordinary data words. Resolve exact layout and ABI before implementing. Generic tuple storage must not silently add queue consumption or synchronization semantics.

One Xpoint abstraction supports many crosspoints without a Namespace slot per crosspoint. The directed (sender, receiver) pair defines the crosspoint; it is not a separate arbitrary channel ID. Receiver Read-GT and sender Write-GT authorize access; Amoeba knows the receiver tuple-store binding. Current starter scope is a single FPGA; networking is future scope.

**Why:** The owner rejected unnecessary per-crosspoint Namespace slots, specified that sender and receiver define the crosspoint, and limited today's proposal to one FPGA.

**How to apply:** Keep sender authority endpoint-specific. Do not treat logical Read/Write names as sufficient proof of DATA and capability permissions. Semaphore Wait/Signal, single-pending-message limits and consuming reads were assistant proposals, not settled owner requirements.
