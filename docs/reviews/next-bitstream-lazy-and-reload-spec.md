# Next Genesis Bitstream Specification: Whole-Image Reload & General Lazy Load

## 1. Purpose & Design Rule

This specification consolidates the hardware and wire-protocol contract for the next Artix-7 Wukong (`xc7a100tfgg676-2`) Genesis bitstream (`genesis-runtime-image-25mhz-v1`, wire protocol `genesis-framed-v1`).

- **Application-agnostic hardware:** The bitstream holds mechanisms and machine rules only (`startsEmpty=True`, 128 KiB allocation RAM + 16 KiB staging RAM, 25 MHz MMCM, Artix7 V1 MMIO + SPI SDHC). It bakes in zero application images, LUMP hashes, slot tables, or fixed Namespace partitions.
- **Software delivery:** All future software ships through either whole-image reload (`BEGIN` -> `FINISH` -> `START`) or runtime `DRX1` Lazy Load (`LAZY`), without rebuilding the bitstream.
- **Evidence boundary:** This document governs RTL implementation, offline RTL simulation, and guarded RTL export (`hardware/gen_rtlil.py` / `hardware/genesis_build_verify.py`). Physical FPGA programming requires separate operator authorization.

## 2. Flexible Power-of-Two Namespace Geometry & Common Memory Zone

Hardware admission (`CandidateBootMetadata` and `NamespaceV2Bootstrap`) enforces no fixed 64/64 split:

- **Arbitrary power-of-two Namespace extents:** Any V2 Namespace header (`NSH2`, `0x4E534832`) encodes `total_words = 2^(N + 13)` (`N` in `0..2` inside the 128 KiB / 32,768-word RAM envelope: 32 KiB, 64 KiB, or 128 KiB) at any word-aligned base where `base_byte + total_words * 4 <= 131,072`.
- **1 or 2 Namespaces + shared common zone:** An image may place 1 Namespace (e.g. 32 KiB root + 96 KiB common Lazy zone, or 128 KiB full-RAM root) or 2 co-resident Namespaces (e.g. 32 KiB + 32 KiB + 64 KiB common zone, or 64 KiB + 32 KiB + 32 KiB common zone) with strictly disjoint physical allocations.
- **Initial residency:** Amoeba (`system_slot`) and SecurityRegulator (`sr_slot`) are software-configured through Genesis V2 metadata supplied with `BEGIN`, validated against actual RAM descriptors and seals during `VERIFYING`, and never hardwired in RTL.
- **Independent Lazy pool:** `CandidateRuntimeCoreTop` bounds the direct receiver to `[0, 131072)` so native SYSTEM/SR may allocate Lazy destinations inside a Namespace or in the shared common memory zone outside both Namespaces.

## 3. Direct-Receive Custody Gates (Gates R & W)

All runtime `DRX1` Lazy transfers execute through `DirectReceiveWindow`, `DirectLumpReceiver`, `CandidateDirectMemory`, and `CandidateMemory`:

- **Gate R (Private Custody Before Reception/Clearing):**
  - While `reservation_active` (`w.owned | w.start`) is asserted, `CandidateMemory` rejects all CPU reads (`ns`, `clist`, `data`), instruction fetches (`fetch`), and writes overlapping `[reservation_base, reservation_end)`.
  - `CandidateMemory.reservation_reads_pending` tracks any already-accepted synchronous CPU read or instruction fetch whose response is still live and overlaps the offered range; `w.fabric_quiescent` deasserts and `w.start` fails closed until those reads drain.
  - Setup-edge exclusion protects the offered range on the `w.start` cycle itself.
- **Gate W (Writer Exclusion & Drain Before Actual-RAM Hashing):**
  - Competing writers (`cpu`, `image`, `clear`, `receive`) are rejected over the reserved range while custody is active.
  - `DirectReceiveWindow` transitions `RECEIVING -> DRAINING -> SEALED` and asserts `ready_for_verification` only when all words have committed and no write is pending or in flight (`~pending & ~inflight`).
  - `DirectLumpReceiver` withholds `DirectReceiveSHA256` until `w.ready_for_verification & r.transport_complete` (exact outer `0x7e` frame closure).
- **Multi-slot sequential reuse:** Releasing custody returns `DirectReceiveWindow` to `IDLE` while preserving monotonic `last_ticket`, allowing subsequent Lazy loads to different slots and RAM destinations within the same `RUNNING` epoch.

## 4. Wire-Protocol Extensions (`genesis-framed-v1`)

All existing frame kinds (`APPLICATION=1`, `COMMAND=2`, `REPLY=3`, `EVENT=4`) and opcodes (`QUERY=0`, `BEGIN=1`, `FINISH=2`, `START=3`, `ABORT=4`, `LAZY=5`) remain unchanged in format and semantics for ops `0..4`.

### 4.1 Exact Verified DRX1 Destination Reporting (`Kind.LAZY_RECEIPT = 5`)

When `GenesisSerial` completes a `LAZY` (`op=5`) command, it replies with a single fixed-size `Kind.LAZY_RECEIPT (5)` frame (19-byte big-endian body):

| Offset | Field | Type | Description |
| --- | --- | --- | --- |
| `0..3` | `request` | `u32` | Correlated host request ID |
| `4` | `command` | `u8` | `5` (`LAZY`) |
| `5` | `result` | `u8` | `0` = `OK` (actual-RAM SHA-256 verified), `1` = `REJECTED` |
| `6` | `state` | `u8` | Lifecycle state (bit 7 = latched Hard Fault when `RUNNING`) |
| `7..10` | `epoch` | `u32` | Current image epoch |
| `11..14` | `destination_byte` | `u32` | Exact verified RAM byte address (`w.frozen_base`) on `OK`, else `0` |
| `15..18` | `destination_words` | `u32` | Exact verified payload word count (`w.frozen_words`) on `OK`, else `0` |

`PendingReply` for `op=5` accepts both legacy `Kind.REPLY` and `Kind.LAZY_RECEIPT`. The bridge and server propagate `destination_byte` and `destination_words` directly into `_wukong_genesis_last_lazy_receipt` and the FPGA Memory Condition view.

### 4.2 Read-Only Live RAM/Namespace Header Inspection (`op = 6`, `Kind.INSPECT = 6`)

A read-only command `INSPECT` (`op=6`, `length=0`) lets the host inspect the board's live admitted Namespace header, lifecycle/epoch/Hard-Fault state, and last verified DRX1 destination across server restarts without touching CPU execution or RAM ports.

`CandidateBootMetadata` latches the four verified NSH2 header words (`word0`, `word1`, `word3`, `word4`) read from FPGA RAM during admission. `GenesisSerial` answers `op=6` with a single fixed-size `Kind.INSPECT (6)` frame (42-byte big-endian body):

| Offset | Field | Type | Description |
| --- | --- | --- | --- |
| `0..3` | `request` | `u32` | Correlated host request ID |
| `4` | `result` | `u8` | `0` = `OK` |
| `5` | `state` | `u8` | Lifecycle state (bit 7 = latched Hard Fault when `RUNNING`) |
| `6..9` | `epoch` | `u32` | Current image epoch |
| `10..13` | `root_base` | `u32` | Admitted root Namespace byte base (`0` if unverified) |
| `14..17` | `header_word0` | `u32` | Admitted NSH2 word 0 (`total_words` & `slots`) |
| `18..21` | `header_word1` | `u32` | Admitted NSH2 tag (`0x4E534832`) |
| `22..25` | `header_word3` | `u32` | Admitted NSH2 `table_offset` (words) |
| `26..29` | `header_word4` | `u32` | Admitted NSH2 `boot_entry` (byte address) |
| `30..33` | `last_lazy_base` | `u32` | Last RAM-verified DRX1 destination byte in this epoch (`0` if none) |
| `34..37` | `last_lazy_words` | `u32` | Last RAM-verified DRX1 word count in this epoch (`0` if none) |
| `38..39` | `last_lazy_slot` | `u16` | Last RAM-verified DRX1 target slot in this epoch (`0` if none) |
| `40..41` | `flags` | `u16` | Bit 0: `binding_valid`, Bit 1: `lazy_verified`, Bit 2: `receiver_owned` |

## 5. Out of Scope / Deferred

- Physical FPGA flashing / Vivado synthesis sign-off (requires separate operator approval).
- Asynchronous Hard Fault UART reporting (tracked separately).
- FW=3 authenticated/encrypted UART transport (separate security milestone).
