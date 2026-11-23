---
name: Generated source IPC
description: Pass large generated compiler inputs through stdin rather than command-line arguments.
---

Pass generated source or large structured compiler input through stdin, not one
command-line argument.

**Why:** Linux enforces a per-argument size limit as well as aggregate argument
limits. A growing native qualification program hit `E2BIG` before Node or the
compiler ran; that was an IPC failure, not a compiler or hardware limit.

**How to apply:** Preserve the exact source/JSON bytes through a subprocess input
pipe. Do not truncate input, change compilation semantics, or infer a smaller
machine/program limit from an operating-system argument-size failure.
