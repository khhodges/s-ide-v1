# Pocket Calculator — Memory-Saving Compact Runtime Replacement

## Status & Evidence Boundary

- **Status:** Compact runtime derivative contract implemented, Pocket calculator Genesis V2 candidate re-prepared with `packaging="compact-runtime"`, and verified in offline Genesis RTL replay (zero RTL, ISA, or bitstream changes).
- **Evidence boundary:** Offline RTL replay and IDE inspection only. Physical FPGA execution on Artix-7 Wukong V3 requires separate operator authorization. Historical qualified baseline (`PocketFPGACandidate`, `6ec4661f...`) and immutable portable library files in `server/lumps/` remain untouched.
- **IDE inspection:** Open **Development Image**, **Namespace Designer**, or **Build DNA** and select **PocketFPGACompactCandidate** alongside **PocketFPGACandidate**.

## 1. Compact Runtime Derivative Contract

A localized executable LUMP prepared for FPGA RAM or DRX1 Lazy delivery (`runtime_only()` in `server/design_simulation.py`) omits build-time embedded source and `0xAB` API/symbolic-binding JSON frames while preserving every word the Church Machine CPU reads at runtime:

| Word Range | Contents | Notes |
| --- | --- | --- |
| `0` | LUMP header (`magic=0x1F`, `n_minus_6`, `cw`, `typ=0`, `cc`) | `n_minus_6` shrunk to minimum power-of-two `>= max(64, 1 + cw + cc)` |
| `1 .. cw` | Executable code words | Identical method-table prefix + patched `CALL` / CR5 tuple offsets |
| `cw + 1 .. size - cc - 1` | Zero-filled padding | No `0xAB` API frame or embedded source |
| `size - cc .. size - 1` | Exact tail C-list words | Exact destination GTs (or `0` for `SELF E` in DRX1 payload localized by SR) |

Every stripped runtime derivative carries an explicit `church.runtime-derivative-provenance/v1` record linking:
- `portableBinarySha256` + `savedFilename` (immutable portable `.lump` in `server/lumps/`)
- `boundApiSha256` (localized API-only derivative before stripping)
- `runtimeBinarySha256` / `runtimeLittleEndianSha256` / `lazyPayloadSha256` (exact compact bytes in RAM / DRX1)
- `bindingPlan` + `bindingPlanSha256` (exact slot, version, residency, CR5 heap reservation, bound calls, tuple accesses)

## 2. Measured Footprint Savings (Unchanged `genesis-framed-v1` Bitstream)

| Artifact | Policy | API-Only Baseline | Compact Runtime | Saved | Code Words (`cw`) | C-list (`cc`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `example.PocketV1` | Resident (Slot 3) | 8,192 B (8 KiB) | **2,048 B (2 KiB)** | **6,144 B (6 KiB)** | 433 | 2 |
| `calculator.Pocket` | Lazy DRX1 (Slot 5, `0x7400`) | 32,768 B (32 KiB) | **16,384 B (16 KiB)** | **16,384 B (16 KiB)** | 3,833 | 1 |
| **Calculator Subtotal** | — | **40,960 B (40 KiB)** | **18,432 B (18 KiB)** | **22,528 B (22 KiB)** | — | — |
| **Primary Namespace Free Headroom** | 64 KiB Primary NS | 3,008 B | **25,536 B (25+ KiB)** | **+22,528 B** | — | — |

## 3. Exact Candidate Identities (`run_tag = 20261209c001cafe`)

- **128 KiB Genesis image SHA-256:** `e2d0215076375933b00ecc1486cafaeeb1f7c13482c430c4aec5e6b1d59eb6d5`
- **16 KiB compact `DRX1` Lazy payload SHA-256:** `80bc9188bfbd9e9716e7fe6541ae9c4037cdbcb8bfab76d02ff85696eacf4dd5`
- **Bundled `DRX1` packet SHA-256:** `ce0a2dbc7b2441e0a54650429ef653913a117404bfebe7ef6c6291a75d966b1f`
- **Trust domain & confinement:** `example.PocketV1` and `calculator.Pocket` share `Boot.Thread` (NS[1], disjoint CR5 heap reservations `0..23` and `24..101`) and retain zero MMIO/device authority. Only `calculator.System` holds `ARTIX7_MMIO_V1` (`GenesisUART` / `GenesisReceiver`); only `ide.SecurityRegulator` holds `M_BIT_DEV`.
