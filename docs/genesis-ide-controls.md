# Genesis-aware IDE controls

The FPGA status page identifies its control mode from target-scoped Genesis
lifecycle evidence or the bridge's explicit protocol report. Host bridge
version alone never proves that legacy debugger commands are supported.

## Restart image

In Genesis mode, **Restart image** replaces legacy Reboot. After confirmation
that volatile RAM and execution state will be discarded, it:

1. Requests reload of the exact image retained from a successful Genesis
   installation on the selected board/session.
2. Waits for a correlated READY acknowledgement.
3. Requires the bridge to be live again after the long upload.
4. Requests a separate START and checks its matching image, board/session and
   epoch before reporting RUNNING.

Restart does not flash the FPGA, pick a newer saved design, deliver a Lazy
payload, or promise a boot banner. Native output depends on the loaded program.
There is no automatic retry or legacy-command fallback.

The retained source is in-memory, target/session-bound and not a new saved
design. A server restart or bridge-session change can make Restart unavailable.
The page then requires installing the exact reviewed Genesis image again; it
must not silently substitute a catalog or filesystem image.

## Other controls

- **START** is enabled only for a confirmed READY image.
- The running state is displayed as **RUNNING**, not as a working Pause button.
- Step, Stop/Halt, breakpoints and the legacy upload control are disabled for
  Genesis mode. Unsupported direct debugger requests are rejected by the
  server without invalidating the admitted image.
- A modern bridge without an explicit protocol report or current Genesis
  evidence is marked unconfirmed; debugger controls stay disabled until the
  protocol is known. Updated bridge version 32 reports its selected protocol.
- The updated bridge sends an explicit negative acknowledgement for a refused
  legacy debugger command. Older bridge versions remain protected by server
  rejection when the protocol is known or unconfirmed.

Timeout messages describe an unconfirmed write and direct the user to the
bridge's concrete error. They no longer assume an old bridge, recommend an
unrelated Chromebook setup, or claim that a replaced delivery record succeeded.

## Verification boundary

Tests exercise the actual isolated HTTP handlers, the bridge executor with a
deterministic serial protocol double, command-refusal receipts, and the actual
browser control functions with mocked HTTP/DOM. They cover separate READY and
START, exact retained bytes and packet, wrong identities/epochs, transient
upload liveness, user cancellation and duplicate clicks.

No physical install, reboot, START, Lazy delivery or bitstream change is part
of implementing or testing this control fix.
