---
name: Current image-only Lazy Load goal
description: The latest build supports full-image reload; compact the software image to test Lazy Load without FPGA changes.
---

The owner's current goal is to use the last FPGA build, which they state enables
a full image reload, and prepare a compact full software image to test Lazy Load.
Keep the FPGA unchanged.

**Why:** On 2026-12-04 the owner corrected goal drift: “The last buld enables a
full image reload-the nest goal is a full image compact to test laxy load, any
FPGA changes will upset this plan”. This supersedes treating a new bitstream,
hardware build or hardware qualification programme as the next deliverable.
The reload capability is owner-reported; do not describe it as newly verified.

**How to apply:** Focus on software-image composition, exact selected saved
LUMPs, full-image reload and observing initially absent code load lazily on the
existing FPGA build. Do not change RTL, rebuild or flash a bitstream, or add
hardware work as a prerequisite. If testing exposes an apparent hardware
limitation, report the exact evidence and stop for the owner's decision rather
than changing the FPGA. This goal correction is not permission to perform a
physical reload or start execution without the applicable authorization.

The owner selected **Minimal Lazy test** for the first image rather than the
full Alice/Mallory startup.

**Why:** The selected application startup depends on an unassigned worker
service. The owner chose to isolate Lazy Load instead of making worker
initialization a prerequisite to this first test.

**How to apply:** Prepare a separate disposable diagnostic candidate; preserve
the saved Alice/Mallory pair. Keep one initially absent target and observable
native progress as the first acceptance scope. Do not present a fixed-target
direct-delivery trial as automatic library fetching, fault-driven CALL
resumption, worker scheduling or cross-Namespace qualification.
