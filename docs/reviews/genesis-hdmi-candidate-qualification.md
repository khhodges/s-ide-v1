# Genesis HDMI Candidate Qualification — Preflight

## Status

Non-HDMI physical foundation qualification **PASSED** on Board 1 (operator UID
`20250619ac5c01`, session `0d877a32c14549e599f48fe2bfd3f0d8`, COM4 @ 57600 baud,
`wukong_bridge.py` v34, `genesis-framed-v1`). All non-HDMI stages (QUERY,
INSPECT, install without implicit START, explicit START, whole-image replacement
across epochs 1 → 2, retained restart to epoch 3, and physical fresh-allocation
Lazy Load at epoch 4 with `ram-verified` and post-release INSPECT readback)
completed with zero hard faults.

Staging the final HDMI test image (`cmd 16`, SHA-256
`fb540467bc4b8d45935e3e5a95ac3160c22a0e3c5e99d2f845ace9be7fe54955`) was consumed
by the bridge but did not return an acknowledgement within 120 seconds
(`upload_in_flight: true`). Awaiting the PowerShell bridge console output before
taking any recovery or HDMI START action.

The candidate bitstream (`f8173fa7f55c234a4f5b3c127eb10f1b7c62105a15feec4ff1ff927347c940b0`)
was subsequently converted to SPIx4 `.mcs` (`9fa90a80f07619059d2ce482d5df4db73ab2b49e199c1d87d8e707d3c1b8f115`,
10,521,876 bytes, validated by `scripts/validate_mcs.py`) and programmed +
verified into Board 1's on-board Micron N25Q064 SPI NOR flash via Vivado
Hardware Manager (`localhost:3121/xilinx_tcf/Xilinx/20250619ac5c01`,
`Mfg ID: 20, Memory Type: ba, Memory Capacity: 17`, `Program/Verify Operation
successful`, 3m 46s).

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

| Feature | Local evidence | Physical status (Board 1, `20250619ac5c01`) |
| --- | --- | --- |
| Read-only QUERY & INSPECT | Covered in `hardware/test_genesis_image_commands.py` | **PASSED** (`id=1, 2`): initial `state=idle`, `epoch=0`, `hard_fault=false`, clean live header readback |
| Genesis install and separate START | `hardware/test_genesis_image_commands.py`: 14 passed | **PASSED** (`id=3, 4, 5, 6`): Image 1 (`dbeb2010…`) installed in 24.8s to `READY` (`epoch=1`, no implicit start), `INSPECT` confirmed `header_tag_valid=true`, `binding_valid=true`, `boot_entry_byte=16384`; explicit `START` entered `RUNNING` (`epoch=1`, `hard_fault=false`) |
| Whole-image replacement & retained restart | `hardware/test_genesis_runtime_image.py`: 1 passed | **PASSED** (`id=7, 8, 9, 10`): distinct Image 2 (`afa3cb16…`) replaced running Image 1 in 25.9s (`READY` → `RUNNING`, `epoch=2`, `hard_fault=false`); `genesis-restart` reloaded retained Image 2 in 24.9s (`READY` → `RUNNING`, `epoch=3`, `hard_fault=false`) |
| Fresh-allocation Lazy Load | `hardware/test_genesis_lazy_native.py`: 2 passed | **PASSED** (`id=11–15`): Lazy image (`5d678799…`, `system_slot=7, sr_slot=4`) installed to `epoch=4` (25.6s) and started (`RUNNING`); pre-lazy `INSPECT` confirmed `receiver_owned=true, lazy_verified=false`; DRX1 packet (`418360bd…`, 304 bytes) delivered in 1.5s with `genesis_lazy=ram-verified`; post-lazy `INSPECT` confirmed `receiver_owned=false, lazy_verified=true, last_lazy_slot=5, last_lazy_base=32768, last_lazy_words=64 (256B), hard_fault=false` |
| Live reuse and retirement | Existing safety evidence does not close all alias-root cases required for general reuse | Not qualified; not attempted |
| HDMI console | Existing offline RTL coverage is separate from physical evidence | **PENDING**: staging install (`id=16`) consumed by bridge without ACK after 120s; awaiting bridge window output |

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
