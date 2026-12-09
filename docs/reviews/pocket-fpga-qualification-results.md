# Pocket Calculator — Physical FPGA Qualification Results

Date: 2026-12-09.

**Result: PASS for bounded physical qualification on the Artix-7 Wukong V3 FPGA (`genesis-framed-v1`).**

All three operator-authorized physical trials ran natively on the physical Artix-7 Wukong V3 board using the exact immutable saved calculator artifacts (`example.PocketV1.1.dca1d286.lump` and `calculator.Pocket.1.cb5251ef.lump`), with zero RTL/bitstream changes, zero host arithmetic fallbacks, and zero modifications to `server/lumps/`.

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

## 4. Evidence Limits & Scope Boundaries

1. **Board and bitstream identity:** The connection used the temporary open-bridge label (`unidentified-489f93b707ac4675944deb5fe57d03d5`), not a hardware-attested board UID; bitstream identity (`genesis-framed-v1`) is operator-confirmed rather than independently read back over JTAG.
2. **Hard Fault observability:** The `genesis-framed-v1` runtime intentionally excludes the legacy debugger and has no post-`HARDFAULT` UART snapshot channel. Native Hard Fault in Trial 3 is established by `FAULT_TEST_START` followed by permanent absence of `UNEXPECTED_RETURN` under healthy transport and `ram-verified` receipt; the board's catastrophic fault LED is physical-only and not read back over UART.
   - **Review decision (2026-12-09):** Adding a read-only catastrophic-fault status bit to Genesis `REPLY` frames (proposed as bit 7 / `0x80` of the `state` byte while `RUNNING`, keeping the 11-byte version-1 `REPLY` format intact) and surfacing explicit on-demand `QUERY` status in the IDE status panel are **deferred until the next bitstream revision**. No RTL, framing codec, bridge, or IDE code changes were made in this review.
3. **Portability and general policy:** This qualification covers one physical Artix-7 Wukong V3 board, one primary Namespace, and fixed slot assignments (`Slot 3` Resident, `Slot 5` Lazy). It does not claim cross-board portability, rebinding across time/place, multi-Namespace operation, or general Lazy loader policy — those remain separate review work.
