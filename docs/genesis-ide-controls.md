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

## Interrupted install after a bridge restart

If an install was consumed by an older bridge session but never acknowledged,
the page offers **Clear interrupted upload** instead of another install.
The operator must confirm that the previous bridge processes have stopped.
This clears only the abandoned server record, never sends UART traffic, and
does not claim the physical operation succeeded or failed. START stays disabled.
A fresh, separately confirmed RAM install must reach READY before START.

The authenticated endpoint checks the exact interrupted command, previous
session and current live target again under the command lock. It refuses
same-session operations, queued commands, other boards, legacy uploads and
changed/completed operations. Old receipts cannot restore lifecycle authority.
Leave the current bridge running during installation; delivery-only HTTP
timeouts are not FPGA fault evidence.

The retained source is in-memory, target/session-bound and not a new saved
design. A server restart or bridge-session change can make Restart unavailable.
The page then requires installing the exact reviewed Genesis image again; it
must not silently substitute a catalog or filesystem image.

## Other controls

**Install Image** remains available in confirmed Genesis mode, including after
a server restart with no retained image. Choose a reviewed
`church-genesis-image-bundle/v1` JSON file. The bundle contains exact source
bytes, their digest, explicit Namespace/SYSTEM/SR roles and optionally a retained
Lazy packet. It contains no board/session authorization. The current verified
IDE target and a fresh user confirmation are required before an install POST.
The existing server checks the image and packet before queueing.

Confirmation is an in-page dialog, not `window.confirm()`: embedded browser
frames can suppress native JavaScript popups. Selecting a file shows its name
and reading status immediately; the dialog and its pending status appear before
any board POST. Cancel, Escape, rejected files and unavailable confirmation
report explicitly that no command was sent. The operation is locked while the
dialog is open to prevent duplicate submissions.

Installation replaces RAM only, waits for matching READY evidence, and stops.
START is a separate button. Selecting a file, cancelling, malformed input or a
failed acknowledgement never starts execution or delivers a Lazy packet.
`scripts/export_genesis_image_bundle.py` exports exact retained installation
inputs after verifying their hashes and stripping board identity and approval.

- **START** is enabled only for a confirmed READY image.
- The running state is displayed as **RUNNING**, not as a working Pause button.
- Step, Stop/Halt and breakpoints are disabled for Genesis mode; Install Image
  instead uses the Genesis file-selection path. Unsupported debugger requests are rejected by the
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

The real-browser regression runs both standalone and inside an iframe without
`allow-modals`. It exercises the actual file picker and in-page confirmation,
Cancel/Escape and install → READY → separate START, with every hardware POST
intercepted before it can reach the server.
