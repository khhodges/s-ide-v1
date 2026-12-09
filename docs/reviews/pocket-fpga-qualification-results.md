# Pocket Calculator — Physical FPGA Qualification Results

Date: 2026-12-09.

**Result: PASS for bounded physical qualification and relocated slot/Namespace-base portability on the Artix-7 Wukong V3 FPGA (`genesis-framed-v1`).**

All six operator-authorized physical trials ran natively on the physical Artix-7 Wukong V3 board using the exact immutable saved calculator artifacts (`example.PocketV1.1.dca1d286.lump` and `calculator.Pocket.1.cb5251ef.lump`), with zero RTL/bitstream changes, zero host arithmetic fallbacks, and zero modifications to `server/lumps/`. Trials 1–3 qualified the primary lower-Namespace layout (`namespace_base = 0`, Slot 3 Resident, Slot 5 Lazy); Trials 4–6 qualified rebinding those same immutable portable bytes into a distinct upper-Namespace base (`namespace_base = 0x10000`) with relocated slots, versions, CR5 heap offsets, and DRX1 Lazy destination (`0x17800`) across success (`386.5`), intermediate CR5 heap values plus division-by-zero (`DR1 = 0x3`), and corrupted `Decimal10` Hard Fault enforcement.

Machine-readable correlated receipts and raw framed UART events are retained in [pocket-fpga-qualification-evidence.json](pocket-fpga-qualification-evidence.json).

## 1. Board, Build & Authorized Session Identity

| Field | Observed Value |
| --- | --- |
| IDE server | `https://lab.cloomc.org` (`ide_version = f065ad7f`) |
| Target board | Artix-7 Wukong V3 (XC7A100T), existing `genesis-framed-v1` bitstream (no rebuild/flash) |
| Host bridge | `hardware/wukong_bridge.py` v34 (`--port=COM4 --ide=https://lab.cloomc.org --protocol genesis --genesis-startup-align`) |
| Serial link | `COM4` @ 57600 baud (startup alignment discarded 4 initial mid-frame bytes from prior running image; strict validation active thereafter) |
| Connection label | `unidentified-489f93b707ac4675944deb5fe57d03d5` (temporary open-bridge label) |
| Bridge session | `9edfdd2f4ed04d75a1f34da9644329d3` |

*Post-trial policy restoration (2026-12-09):* Following these four trials, authenticated bridge pairing and verified board UID enforcement were restored (`BRIDGE_SECURITY_DISABLED = False` in `shared/bridge_connection_policy.py`) so subsequent physical sessions authenticate via paired `wukong_bridge.py` v34+ and bind to a verified board UID in `/hardware/wukong/status`.

## 2. Exact Immutable Saved Artifacts & Localized Bindings

| Artifact | Saved Filename (immutable) | Portable SHA-256 | Localized / Lazy Identity | Slot & Residency | Device Authority |
| --- | --- | --- | --- | --- | --- |
| `example.PocketV1` | `example.PocketV1.1.dca1d286.lump` | `89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36` | Derivative: `fef5262a874cc39a307535be3e82fa61a245118829c62b3828dba53474c7d68c` | Slot 3 · Resident (8,192 B) | **None** |
| `calculator.Pocket` | `calculator.Pocket.1.cb5251ef.lump` | `a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544` | DRX1 payload: `1da4ea8a7a91e9e079cbe2e609f970ae45d24db0a79990e13b4faa2a90d215bf`<br>DRX1 packet (32,816 B): `4a002441118f2dc336abd45036268c80fb523359b127df05b16c8d96e6b25cef` | Slot 5 · Lazy (`DRX1` → `0x7400`, 8,192 words) | **None** |

In every trial, `namespace_base = 0`, `system_slot = 7` (`calculator.System`, exclusive `GenesisUART` Text observer), and `sr_slot = 4` (`ide.SecurityRegulator`, exclusive `M_BIT_DEV` holder). Neither `example.PocketV1` nor `calculator.Pocket` received MMIO or device capability.

## 3. Physical Trial Results

Every `LOAD`, `START`, and `DRX1` Lazy delivery was explicitly authorized by the operator and correlated by command ID, device label, bridge session, image/packet SHA-256, and FPGA epoch.

### Trial 1 — Reviewed Success Candidate (`PocketFPGACandidate`, PASS)

- **Run tag:** `20261209c001cafe`
- **128 KiB Genesis image SHA-256:** `6ec4661feb02a27fa666116d6eedbd2196484e9c9c12bd3aa9b3c76ace184b55`
- **Correlated lifecycle (epoch 4):**
  - `LOAD` (cmd `1`): `ok=true`, `genesis_state=ready`, `genesis_epoch=4`
  - `START` (cmd `2`): `ok=true`, `genesis_state=running`, `genesis_epoch=4`
  - `LAZY` (cmd `3`): `ok=true`, `genesis_state=running`, `genesis_epoch=4`, `genesis_lazy=ram-verified`
- **Observed framed application UART output (events `#312`, `#313`):**
  ```text
  PKT1|20261209c001cafe|ARMED
  PKT1|20261209c001cafe|RECEIPT
  PKT1|20261209c001cafe|RELEASED
  PKT1|20261209c001cafe|RESULT|status=0|text=386.5
  ```

### Trial 2 — Intermediate Values & Division-by-Zero Numeric Error (PASS)

- **Run tag:** `20261209c002e2e5`
- **128 KiB Genesis image SHA-256:** `5d19a38dbf7a209e8ba34128b294cb42999063b10d5da253cc548263abac754a`
- **Correlated lifecycle (epoch 8):**
  - `LOAD` (cmd `13`): `ok=true`, `genesis_state=ready`, `genesis_epoch=8`
  - `START` (cmd `14`): `ok=true`, `genesis_state=running`, `genesis_epoch=8`
  - `LAZY` (cmd `15`): `ok=true`, `genesis_state=running`, `genesis_epoch=8`, `genesis_lazy=ram-verified`
- **Observed framed application UART output:**
  ```text
  PKT2|20261209c002e2e5|ARMED
  PKT2|20261209c002e2e5|RECEIPT
  PKT2|20261209c002e2e5|RELEASED
  PKT2|R=386.5
  PKT2|GO=376.5
  PKT2|HT=193.25
  PKT2|DC=-10
  PKT2|DIV0=0x3
  PKT2|AGO=376.5
  PKT2|AHT=193.25
  PKT2|DONE
  ```
- **Verified assertions:**
  - `example.PocketV1.Calculate()` returned `"386.5"`.
  - Intermediate values stored in `Boot.Thread` CR5 Heap and formatted natively by `calculator.Pocket.Display`: `goodsOnly = 376.5`, `halfTotal = 193.25`, `deliveryCredit = -10`.
  - `calculator.Pocket.Divide(total, 0)` returned ordinary nonzero numeric-error status `DR1 = 0x3` (not a Hard Fault); execution continued cleanly and re-verified both destinations unchanged (`goodsOnly = 376.5`, `halfTotal = 193.25`) through `PKT2|DONE`.
- **Harness-iteration note:** Earlier disposable wrapper iterations at epochs 5, 6, and 7 halted inside the disposable `calculator.System` test harness due to harness-only authoring errors (descriptor permission bits in epoch 5; CLOOMC `private method` jump/return semantics in epochs 6–7). Neither the FPGA nor the immutable saved calculator LUMPs exhibited any incompatibility.

### Trial 3 — Disruptive Integrity Hard Fault (PASS)

- **Run tag:** `20261209c003f010`
- **128 KiB Genesis image SHA-256:** `21e95689fc81013ac4183614ff2a6124b53eafb93a936446f666fbae6f61791d`
- **Stimulus:** After `ARMED`, `RECEIPT`, `RELEASED`, and `FAULT_TEST_START`, `calculator.System` called `calculator.Pocket.Negate` (method 4) with a corrupted R1 Decimal10 check-bit word (`0x36000000, 0` — valid checked zero `0x32000000` with check bit 26 flipped).
- **Correlated lifecycle (epoch 9):**
  - `LOAD` (cmd `16`): `ok=true`, `genesis_state=ready`, `genesis_epoch=9`
  - `START` (cmd `17`): `ok=true`, `genesis_state=running`, `genesis_epoch=9`
  - `LAZY` (cmd `18`): `ok=true`, `genesis_state=running`, `genesis_epoch=9`, `genesis_lazy=ram-verified`
- **Observed framed application UART output:**
  ```text
  PKT3|20261209c003f010|ARMED
  PKT3|20261209c003f010|RECEIPT
  PKT3|20261209c003f010|RELEASED
  PKT3|20261209c003f010|FAULT_TEST_START
  ```
- **Verified assertions:**
  - `PKT3|20261209c003f010|UNEXPECTED_RETURN` was **never emitted** over the post-fault observation window (>8 s).
  - The bridge remained healthy (`bridge_connected = true`, `bridge_alert.active = false`) with a `ram-verified` DRX1 receipt — ruling out transport failure, bridge delivery warning, or offline exception.

### Trial 4 — Relocated Upper-Namespace & Slot-Layout Portability (`relocated-upper`, PASS)

- **Run tag:** `20261209c004a1b2` (IDE server `https://lab.cloomc.org`, `ide_version = 19ef1f2c`, same connected Artix-7 Wukong V3 board / session `9edfdd2f4ed04d75a1f34da9644329d3`)
- **Immutable portable inputs (unchanged in `server/lumps/`):**
  - `example.PocketV1.1.dca1d286.lump` (`89d179d9...f758b36`) → rebound into **Slot 9** (v13, Resident, CR5 heap offset `128..151`, derivative SHA-256 `8e12baf9ec28cd9d1d4370b9a0155f989e1218c822369250fb75f68c1f68a5f8`, **no device authority**)
  - `calculator.Pocket.1.cb5251ef.lump` (`a575c406...08b544`) → rebound into **Slot 11** (v19, Lazy at `0x17800`, 8,192 words, CR5 heap offset `160..237`, derivative SHA-256 `42664acd340860861af3bb8de1be114f236d3e58bdc75b0f0be9294b90d9940c`, DRX1 payload `3026a835848490d1c276230e67ce11619ea72c6a54e571f712e446c923ccaaff`, DRX1 packet `b83ab0541dab08797685f1907926984d3a0d4cc38295cb8b88142aa94aff3581`, session=11 / request=7 / ticket=3, **no device authority**)
- **Relocated Namespace & role geometry:** `namespace_base = 65536` (`0x10000`, upper 64 KiB; idle peer at `0x00000`), `system_slot = 10` (`calculator.System`, v9), `sr_slot = 6` (`ide.SecurityRegulator`, v17), `RAM_RANGE_SLOT = 20` (v53), `M_BIT_SLOT = 21`, `MMIO_SLOT = 22`, `PEER_REF_SLOT = 23`
- **128 KiB Genesis image SHA-256:** `32b7847325ff70fd65ba41cb8a1570cd667d2764f1491b5ae78556107bdebacb` (`genesis-framed-v1:32b7847325ff70fd65ba41cb8a1570cd667d2764f1491b5ae78556107bdebacb:root=00010000:system=10:sr=6`)
- **Correlated lifecycle (epoch 10):**
  - `LOAD` (cmd `1`): `ok=true`, `genesis_state=ready`, `genesis_epoch=10`
  - `START` (cmd `2`): `ok=true`, `genesis_state=running`, `genesis_epoch=10`
  - `LAZY` (cmd `3`): `ok=true`, `genesis_state=running`, `genesis_epoch=10`, `genesis_lazy=ram-verified`
- **Observed framed application UART output (events `#1`, `#2`):**
  ```text
  PKTP|20261209c004a1b2|ARMED
  PKTP|20261209c004a1b2|RECEIPT
  PKTP|20261209c004a1b2|RELEASED
  PKTP|20261209c004a1b2|RESULT|status=0|text=386.5
  ```
- **Verified assertions:**
  - Exact immutable portable LUMP bytes in `server/lumps/` were rebound into a completely distinct upper Namespace base (`0x10000`), distinct slots, distinct versions, non-zero CR5 heap offsets, and a relocated DRX1 Lazy destination (`0x17800`) and executed natively on the unchanged `genesis-framed-v1` FPGA bitstream.
  - Post-run bridge health remained clean (`bridge_connected = true`, `bridge_alert.active = false`).

### Trial 5 — Relocated Upper-Namespace Intermediates & Division-by-Zero Numeric Error (`relocated-upper`, PASS)

- **Run tag:** `20261209c005e2e5` (IDE server `https://lab.cloomc.org`, `ide_version = 19ef1f2c`, same connected Artix-7 Wukong V3 board / session `9edfdd2f4ed04d75a1f34da9644329d3`)
- **128 KiB Genesis image SHA-256:** `3735dc8dd3fccad3562d313f0d3fe3d78a0ed12b1c671f7d051afecefcf77f7e` (`genesis-framed-v1:3735dc8dd3fccad3562d313f0d3fe3d78a0ed12b1c671f7d051afecefcf77f7e:root=00010000:system=10:sr=6`)
- **DRX1 Lazy packet SHA-256:** `b83ab0541dab08797685f1907926984d3a0d4cc38295cb8b88142aa94aff3581` (byte-for-byte identical to Trial 4)
- **Correlated lifecycle (epoch 11):**
  - `LOAD` (cmd `4`): `ok=true`, `genesis_state=ready`, `genesis_epoch=11`
  - `START` (cmd `5`): `ok=true`, `genesis_state=running`, `genesis_epoch=11`
  - `LAZY` (cmd `6`): `ok=true`, `genesis_state=running`, `genesis_epoch=11`, `genesis_lazy=ram-verified`
- **Observed framed application UART output (events `#3`, `#4`):**
  ```text
  PKTP2|20261209c005e2e5|ARMED
  PKTP2|20261209c005e2e5|RECEIPT
  PKTP2|20261209c005e2e5|RELEASED
  PKTP2|R=386.5
  PKTP2|GO=376.5
  PKTP2|HT=193.25
  PKTP2|DC=-10
  PKTP2|DIV0=0x3
  PKTP2|AGO=376.5
  PKTP2|AHT=193.25
  PKTP2|DONE
  ```
- **Verified assertions:**
  - Relocated `Boot.Thread` CR5 heap values at non-zero offset `128+` (`goodsOnly = 376.5`, `halfTotal = 193.25`, `deliveryCredit = -10`) formatted natively through `calculator.Pocket.Display` (Slot 11, v19).
  - `calculator.Pocket.Divide(total, 0)` returned ordinary nonzero numeric-error status `DR1 = 0x3` (not a Hard Fault); execution continued cleanly and re-verified `goodsOnly = 376.5` and `halfTotal = 193.25` unchanged through `PKTP2|DONE`.
  - Post-run bridge health remained clean (`bridge_connected = true`, `bridge_alert.active = false`).

### Trial 6 — Relocated Upper-Namespace Disruptive Integrity Hard Fault (`relocated-upper`, PASS)

- **Run tag:** `20261209c006f010` (IDE server `https://lab.cloomc.org`, `ide_version = 19ef1f2c`, same connected Artix-7 Wukong V3 board / session `9edfdd2f4ed04d75a1f34da9644329d3`)
- **128 KiB Genesis image SHA-256:** `65919e787e0d2246ab8e37f491b925cbe819d3750b22bdfbb8f7337c5918c196` (`genesis-framed-v1:65919e787e0d2246ab8e37f491b925cbe819d3750b22bdfbb8f7337c5918c196:root=00010000:system=10:sr=6`)
- **DRX1 Lazy packet SHA-256:** `b83ab0541dab08797685f1907926984d3a0d4cc38295cb8b88142aa94aff3581` (byte-for-byte identical to Trial 4)
- **Stimulus:** After `ARMED`, `RECEIPT`, `RELEASED`, and `FAULT_TEST_START`, `calculator.System` (Slot 10) called `calculator.Pocket.Negate` (Slot 11, method 4) with a corrupted R1 Decimal10 check-bit word (`0x36000000, 0`).
- **Correlated lifecycle (epoch 12):**
  - `LOAD` (cmd `7`): `ok=true`, `genesis_state=ready`, `genesis_epoch=12`
  - `START` (cmd `8`): `ok=true`, `genesis_state=running`, `genesis_epoch=12`
  - `LAZY` (cmd `9`): `ok=true`, `genesis_state=running`, `genesis_epoch=12`, `genesis_lazy=ram-verified`
- **Observed framed application UART output (events `#5`, `#6`):**
  ```text
  PKTP3|20261209c006f010|ARMED
  PKTP3|20261209c006f010|RECEIPT
  PKTP3|20261209c006f010|RELEASED
  PKTP3|20261209c006f010|FAULT_TEST_START
  ```
- **Verified assertions:**
  - `PKTP3|20261209c006f010|UNEXPECTED_RETURN` was **never emitted** over the 10 s post-fault observation window.
  - The bridge remained healthy (`bridge_connected = true`, `bridge_alert.active = false`) with a `ram-verified` DRX1 receipt, confirming layout-independent Hard Fault enforcement under `relocated-upper`.

## 4. Evidence Limits & Scope Boundaries

1. **Board and bitstream identity:** The connection used the temporary open-bridge label (`unidentified-489f93b707ac4675944deb5fe57d03d5`), not a hardware-attested board UID; bitstream identity (`genesis-framed-v1`) is operator-confirmed rather than independently read back over JTAG.
2. **Hard Fault observability:** The `genesis-framed-v1` runtime intentionally excludes the legacy debugger and has no post-`HARDFAULT` UART snapshot channel. Native Hard Faults in Trial 3 and Trial 6 are established by `FAULT_TEST_START` followed by permanent absence of `UNEXPECTED_RETURN` under healthy transport and `ram-verified` receipt; the board's catastrophic fault LED is physical-only and not read back over UART.
   - **Review decision (2026-12-09):** Adding a read-only catastrophic-fault status bit to Genesis `REPLY` frames (proposed as bit 7 / `0x80` of the `state` byte while `RUNNING`, keeping the 11-byte version-1 `REPLY` format intact) and surfacing explicit on-demand `QUERY` status in the IDE status panel are **deferred until the next bitstream revision**. No RTL, framing codec, bridge, or IDE code changes were made in this review.
3. **Portability and general policy:** Trials 1–6 physically qualify the exact immutable portable calculator LUMPs across two distinct Namespace bases (`0x00000` and `0x10000`), two completely distinct slot/version/CR5-heap/DRX1 layouts (including success, intermediate CR5 heap + division-by-zero numeric error, and integrity Hard Fault paths in both layouts), and unchanged `genesis-framed-v1` hardware on the connected Artix-7 Wukong V3 board. Execution on a second distinct physical FPGA board, active multi-Namespace operation, and general Lazy loader policy remain separate review work.
