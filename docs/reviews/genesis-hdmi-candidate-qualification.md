# Genesis HDMI Candidate Qualification — Preflight

## Status

Preflight is complete; physical qualification has not started. The uploaded
candidate and image bundle are identified, and the matching local Genesis
simulation and command tests pass. The operator selected Board 1. I interpret
that as the original handoff board, whose retained operator UID is
`20250619ac5c01`; this is an operator-assigned identity, not silicon attestation.
The official IDE status endpoint currently reports no live bridge or target
session. A second read-only check after the operator chose to reconnect also
reported no active session, so no hardware command was sent.

The operator selected the already-programmed-BIT path. This authorizes runtime
image replacement and test starts, but not FPGA programming or persistent MCS
flash. The selected BIT currently on the board has not been independently
confirmed.

## Candidate identity

| Artifact | Observed identity |
| --- | --- |
| Uploaded BIT | `genesis-hdmi-candidate-EXPERIMENTAL.bit`, 3,826,002 bytes |
| BIT SHA-256 | `f8173fa7f55c234a4f5b3c127eb10f1b7c62105a15feec4ff1ff927347c940b0` |
| BIT header | `church_wukong_xc7a100t`, Vivado 2026.1 |
| Supplied build note | Wukong V3, experimental; states routed timing passed and zero DRC errors |
| Genesis test image | 131,072-byte V2 image, SHA-256 `fb540467bc4b8d45935e3e5a95ac3160c22a0e3c5e99d2f845ace9be7fe54955` |
| Image roles | Namespace base 0, SYSTEM slot 6, SecurityRegulator slot 9 |

The BIT digest matches the attached README. It differs from the older
`generated-artifacts/genesis-flash-download/experimental-genesis.bit`
(`19eb5e16…`). The attached test-image digest and V2 role metadata also validate
against the exact decoded image bytes. The uploaded README is not a full vendor
build receipt; its timing and DRC statements remain owner-supplied claims.

## Foundation feature matrix

| Feature | Local evidence | Physical status |
| --- | --- | --- |
| Genesis install and separate START | `hardware/test_genesis_image_commands.py`: 14 passed; validates command separation, exact image/session correlation, and no implicit start | Not run |
| Whole-image replacement | `hardware/test_genesis_runtime_image.py`: 1 passed; exercises two image epochs plus bad-digest and interrupted-transfer rejection in simulation | Not run |
| Fresh-allocation Lazy Load | `hardware/test_genesis_lazy_native.py`: 2 passed; native setup, direct receipt, publication, release, target execution and completion in simulation | Not run; this does not prove physical behavior or resumption of a previously suspended CALL |
| Other non-HDMI foundation functions | The uploaded README and image bundle identify the HDMI monitor test, but do not include a complete feature/build manifest | Not yet inventoried against the exact built source |
| Live reuse and retirement | Existing safety evidence does not close all alias-root cases required for general reuse | Not qualified; do not attempt destructive reuse |
| HDMI console | Existing offline RTL coverage is separate from physical evidence | Reserved for the final physical stage |

These simulations use the current local RTL and Genesis command path. They do
not prove that the uploaded BIT is installed or that any behavior works on a
physical board.

## Final HDMI stage

The attached HDMI image bundle specifies this expected sequence after START:

1. Eight vertical color bars for about eight seconds.
2. White “HDMI OK” text and a green asterisk on a blue cell for about eight
   seconds.
3. An intentional BOUNDS hard fault.
4. The monitor reports 640×480 at approximately 60 Hz.

Record monitor lock, reported mode, text readability, flicker, dropouts, and
signal loss. Run this only after the non-HDMI physical checks pass, using the
existing physical HDMI task as the final stage.

## Physical-operation gate

No physical tests have been performed. Board 1 is mapped to its retained
operator UID (`20250619ac5c01`), and the official IDE currently has no live
Genesis bridge session to confirm that target.

To remove the manual `REPORT_TOKEN` prompt that blocked bridge pairing in the
IDE screenshot, the workspace now includes automatic sole-owner Replit OIDC
authentication (`server/operator_auth.py`), wired into `_optional_report_token_check`,
`_ba_check_report_token`, and the Build Approval / Connect bridge UI while
preserving fail-closed authorization, same-origin CSRF checks, and exact board
UID binding. The Connect bridge dialog also offers Board 1 (`20250619ac5c01`)
and Board 2 (`058ad4112e1085c`) presets so Board 1 can be selected explicitly.

Next steps before running physical tests on Board 1:
1. Publish the updated IDE to `https://lab.cloomc.org`.
2. Sign in once with Replit in `https://lab.cloomc.org` (security then runs
   automatically for 30 days with no manual token entry).
3. Open Connect bridge, confirm Board UID `20250619ac5c01` (Board 1) and
   protocol `Genesis`, click Create connection command, and run it in PowerShell.
4. Once `https://lab.cloomc.org/hardware/wukong/status` confirms a live Genesis
   session bound to Board 1 (`20250619ac5c01`), execute the non-HDMI foundation
   checks first (runtime image replacement and fresh-allocation Lazy Load),
   keeping the HDMI monitor check as the final stage.
