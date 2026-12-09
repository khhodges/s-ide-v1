# Pocket Calculator — Genesis FPGA Software-Image Candidate

## Status & Evidence Boundary

- **Status:** Disposable software-image candidate prepared and verified offline, and **physically qualified on Artix-7 Wukong V3 (`genesis-framed-v1`) on 2026-12-09** — see [pocket-fpga-qualification-results.md](pocket-fpga-qualification-results.md) and [pocket-fpga-qualification-evidence.json](pocket-fpga-qualification-evidence.json) for correlated receipts, framed UART output (`386.5`, intermediates, `DIV0=0x3`, and native integrity Hard Fault), and evidence limits.
- **Out of scope here:** Bitstream rebuild/flash, silently changing residency, modifying immutable saved library LUMPs, or claiming cross-board portability across time/place from one board run.
- **IDE inspection:** Open **Namespace Designer** (or **Development Image** / **Build DNA**) and select **PocketFPGACandidate** (read-only exact candidate inspection; no writes or board commands).

## 1. Existing Board, Build & Approved Output Transport Inventory

| Component | Existing Verified Hardware / Protocol | Notes |
| --- | --- | --- |
| Target board | Artix-7 Wukong V3 (XC7A100T) | Existing Genesis bitstream; **zero RTL/bitstream changes** |
| Build profile | `genesis-framed-v1` (`hardware/genesis_runtime.py`) | 25 MHz MMCM clock, 128 KiB (32,768-word) RAM envelope + 16 KiB staging |
| Wire protocol | `genesis-framed-v1` (`shared/genesis_framing.py`) | Framed host commands (`LOAD`/`VERIFY`/`READY`/`START`/`LAZY`) & `Frame.application` UART bytes |
| Host bridge | `hardware/wukong_bridge.py` v34 (`--protocol genesis`) | Decodes `Frame.application` bytes to console without legacy debugger fallback |
| Direct Lazy receiver | `GenesisReceiver` (`0x4000001c..0x40000028`) + `DirectLumpReceiver` | Power-of-two `DRX1` payloads up to 32,768 words written directly into reserved RAM and SHA-256 verified |
| Approved output transport | `GenesisUART` (`hardware/genesis_uart.py`) inside `ARTIX7_MMIO_V1` (`0x40000000`, limit `0x3FF`) | `UART_TX = 0x40000040` (word +16), `UART_STATUS = 0x40000044` (word +17) |

## 2. Exact Approved Calculator Artifacts (Portable vs Localized Derivatives)

Immutable saved library files in `server/lumps/` are read-only inputs and remain unmodified.

| Artifact | Saved Filename (v1) | Portable Binary SHA-256 | Localized Derivative / Lazy Payload SHA-256 | Slot & Residency | Device Authority |
| --- | --- | --- | --- | --- | --- |
| `example.PocketV1` | `example.PocketV1.1.dca1d286.lump` (token `ce71ef8d`) | `89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36` | `fef5262a874cc39a307535be3e82fa61a245118829c62b3828dba53474c7d68c` | Slot 3 · **Resident** (8,192 B; 6 bound calls, 118 tuple accesses) | **None** |
| `calculator.Pocket` | `calculator.Pocket.1.cb5251ef.lump` (token `cddf744b`) | `a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544` | Derivative: `89690fb89dd049934c6e80bd08315139ed647a867736f0aa42ed1ab844fc513d`<br>DRX1 payload (SELF=0): `1da4ea8a7a91e9e079cbe2e609f970ae45d24db0a79990e13b4faa2a90d215bf` | Slot 5 · **Lazy** (32,768 B; absent in initial image, delivered via `DRX1` to `0x7400`, 656 tuple accesses) | **None** (`Display` retains zero MMIO authority) |

## 3. Residency, Output Isolation, Thread Heap & Total Image Footprint

### Genesis Image & DRX1 Packet Identities (`run_tag = 20261209c001cafe`)

- **128 KiB Genesis image SHA-256:** `6ec4661feb02a27fa666116d6eedbd2196484e9c9c12bd3aa9b3c76ace184b55`
- **Role slots:** `namespace_base = 0`, `system_slot = 7` (`calculator.System`), `sr_slot = 4` (`ide.SecurityRegulator`)
- **Bundled `DRX1` Lazy packet SHA-256:** `4a002441118f2dc336abd45036268c80fb523359b127df05b16c8d96e6b25cef` (delivers `calculator.Pocket` to Slot 5 at `0x7400`, 8,192 words)

### Required Resident Bootstrap/Runtime Dependencies

1. **Slot 0 (`Boot.NS`):** Primary Namespace V2 header (64 B) + 64-slot table (1,024 B).
2. **Slot 1 (`Boot.Thread`, 4,096 B / 1,024 words):** 32-word stack + 962-word CR5 heap:
   - `example.PocketV1`: CR5 words `0..23` (24 words: `pv0..pv6` initialized once to checked R1 zero `0x32000000, 0`, `pvstate`, `pvwork`).
   - `calculator.Pocket`: CR5 words `24..101` (78 words: `native0` + `native1` scratch initialized once to `0`).
   - **Total reserved:** 102 / 962 heap words (860 words free).
3. **Slot 7 (`calculator.System`, `system_slot`, 8,192 B):** Resident bootstrap + Lazy receiver setup + explicitly bound `GenesisUART` Text observer. Holds `ARTIX7_MMIO_V1` (Slot 14), **no `M_BIT_DEV` authority**. Calls `example.PocketV1.Calculate()`, checks `DR1 = 0` and `1 <= DR8 <= 16`, unpacks returned R1 String chunks from `DR2..DR7`, and emits framed ASCII output over `GenesisUART`.
4. **Slot 4 (`ide.SecurityRegulator`, `sr_slot`, 8,192 B):** Exclusive `M_BIT_DEV` holder (Slot 13). Verifies `calculator.Pocket`'s actual-RAM SHA-256, localizes its single `SELF E` C-list row (word 8,191), publishes Slot 5's V2 descriptor seal-last, and ends inspection.
5. **Slot 3 (`example.PocketV1`, 8,192 B):** Resident localized v1 caller (zero device authority).
6. **Peer Namespace (`0x10000..0x1FFFF`, 2,368 B live):** Structurally valid inactive peer Namespace.

### Footprint & Capacity Checks (PASS)

| Region | Live (Resident) | Lazy Reserved | Total Allocated | Capacity | Headroom |
| --- | ---: | ---: | ---: | ---: | ---: |
| Primary Namespace (64 KiB) | 29,760 B | 32,768 B | 62,528 B | 65,536 B | **3,008 B** |
| Peer Namespace (64 KiB, idle) | 2,368 B | 0 B | 2,368 B | 65,536 B | 63,168 B |
| **Total 128 KiB Genesis Envelope** | **32,128 B** | **32,768 B** | **64,896 B** | **131,072 B** | **66,176 B** |

## 4. Bounded Physical-Run Checklist & Acceptance Criteria (For Task #4166)

1. Confirm target board is Artix-7 Wukong V3 running the existing `genesis-framed-v1` bitstream with `hardware/wukong_bridge.py` v34 (`--protocol genesis`). Do not rebuild or flash the bitstream.
2. Export the inert `church-genesis-image-bundle/v1` JSON via `python3 scripts/prepare_pocket_fpga_candidate.py --output <new-dir> --run-tag 20261209c001cafe` and select `pocket-fpga-image-bundle.json` in **Builder > Testing > Install Image**. Confirm exact image SHA-256, `namespace_base = 0`, `system_slot = 7`, `sr_slot = 4`, and bundled `DRX1` packet SHA-256.
3. Wait for correlated `READY` acknowledgement with a fresh nonzero image epoch. Confirm execution stays stopped until separate `START`.
4. Issue separate `START` for that exact `READY` epoch. Expected framed application UART line:
   - `PKT1|20261209c001cafe|ARMED`
5. Deliver the retained `DRX1` Lazy packet for that exact `RUNNING` epoch. Expect RAM-verified receipt and framed UART lines:
   - `PKT1|20261209c001cafe|RECEIPT`
   - `PKT1|20261209c001cafe|RELEASED`
6. Observe native calculator execution and UART Text output:
   - `PKT1|20261209c001cafe|RESULT|status=0|text=386.5`
7. **Fault-observation criteria:** Any `HARDFAULT`, LED catastrophic or install-error indication, missing stage line, `PKT1|...|ERR`, or `text != 386.5` fails acceptance; stop immediately and retain raw UART/bridge logs without retrying.
