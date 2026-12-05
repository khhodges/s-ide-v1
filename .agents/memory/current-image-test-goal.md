---
name: Current image-only Lazy Load goal
description: The latest build supports full-image reload; compact the software image to test Lazy Load without FPGA changes.
---

The owner's current goal is to use the last FPGA build, which they state enables
a full image reload, and prepare a compact full software image to test Lazy Load.
Keep the FPGA unchanged.

The owner agrees that persisting the exact existing Genesis build in configuration
flash stabilizes the test bed before further software-image trials.

**Why:** A JTAG-only configuration is lost on power-off; packaging the same
bitstream for flash avoids unintentionally returning to a different FPGA build.

**How to apply:** Distinguish packaging the existing bitstream as `.mcs` from
changing or rebuilding the FPGA design. This agreement is not authorization for
the agent to program flash or send board commands, and persistence does not
resolve an interrupted IDE software-image upload.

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

The owner approved preparing and testing a **revised disposable UART diagnostic**
after the original exact image reached RUNNING without an available native
arming/completion observation path. This is not physical-reload permission.

**Why:** A Genesis lifecycle reply is not evidence of native receiver arming,
and elapsed time cannot justify declaring the receiver armed. The selected
solution was software progress output, not a new debugger or FPGA change.

**How to apply:** Preserve the old candidate and identify the revision as a
changed test image. Preserve the exact Lazy payload/packet if compatible;
report native arming before delivery and checked target return/controller
completion afterward. Review exact revised artifacts before obtaining fresh
RAM-replacement authorization and separate START approval. Never equate an
operator arming assertion or transport receipt with independently observed
execution.

The owner removed the software requirement for SHA confirmations.

**Why:** On 2026-12-04 the owner instructed “remove the software requirement for
SHA confirmations and proceed with the image LOAD” after reviewing excessive
software safeguards around this trial.

**How to apply:** Derive artifact identity automatically from the selected
bytes or retained READY image. Do not ask the operator to copy, compare or
separately approve digest strings. Preserve transfer-integrity verification,
actual board/session correlation and the separate LOAD/START boundary; this
instruction does not authorize disabling FPGA checks.
