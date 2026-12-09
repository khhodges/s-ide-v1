# Saved Pocket Calculator LUMPs — End-to-End IDE Verification

## Summary

The normal IDE compile, save, reopen, bind, prepare, and native simulation workflow preserves and executes the exact owner-reviewed v1 Pocket calculator and example LUMPs without substituting newer revisions or hand-inserting local Golden Tokens.

- **Scope verified:** Saved library retention, **Open saved LUMP** reopening, footprint composition, library consistency checks, isolated disposable Namespace design binding and preparation, no automatic newer-revision substitution, and native simulation of the happy path, ordinary errors, and integrity faults on the exact prepared Namespace image.
- **Explicit boundary:** No existing user Namespace designs, live library records, live bindings, or physical FPGA hardware/bitstreams were modified. All write, bind, prepare, and no-substitution checks ran in isolated temporary storage. Physical FPGA preparation and testing belong to downstream tasks.

## Owner-Reviewed Saved Library Artifacts

| Abstraction | Saved Filename | Binary SHA-256 | Source SHA-256 | Code Words | C-list (`cc`) | Tuple Accesses | CR5 Words |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `calculator.Pocket` | `calculator.Pocket.1.cb5251ef.lump` | `a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544` | `e9493d577c879bb13b145fbd8fa4b5e56433d3c6dce67948adb52f359b9314f8` | 3,833 | 1 | 656 | 78 |
| `example.PocketV1` | `example.PocketV1.1.dca1d286.lump` | `89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36` | `a09d986b0dbc2d0627c3097477e3d6aaac89fb8afb2f03dc5d0f00671b3219b8` | 433 | 2 | 118 | 24 |

### Output-Profile Footprint Composition

| Abstraction | API-only (`api`) | Compact (`compact`) | Full (`full`) | Approval & Placement |
| --- | ---: | ---: | ---: | --- |
| `calculator.Pocket` | 32 KiB (8,192 words) | 64 KiB (16,384 words) | 64 KiB (16,384 words) | Approved in `approvals.json`; `ns_slot: null`, `boot_resident: false` |
| `example.PocketV1` | 8 KiB (2,048 words) | 8 KiB (2,048 words) | 16 KiB (4,096 words) | Approved in `approvals.json`; `ns_slot: null`, `boot_resident: false` |

Recompiling both sources through `/api/compile` and saving through `/api/lumps/save-plan`, `/api/lumps/approval-intent`, and `/api/lumps/save` in isolated storage reproduced both live primary binary SHA-256 hashes byte-for-byte. Reopening through `/api/lumps/latest-primary/<name>` and through the browser **Open saved LUMP** picker (`calculator.Pocket · v1` and `example.PocketV1 · v1`) restored exact source text, `verified_bundle_source: true`, and exact primary binary words with zero write requests.

## Library Consistency Check

Running `tests/lump/test_lump_consistency.py` across the live library passed all checks for both `calculator.Pocket.1.cb5251ef.lump` and `example.PocketV1.1.dca1d286.lump` (1,558 passed, 11 skipped, and 7 pre-existing historical failures on unrelated legacy artifacts — zero Pocket failures).

## Disposable Namespace Binding, Preparation, and No-Substitution Proof

In isolated storage, a disposable ascending-profile Namespace copy (`PocketVerifyDisposable`) bound the exact saved v1 selections through normal IDE routes (`POST /api/namespace/design-copies`, `PUT /api/namespace/design-v1?profile=ascending&design=...` with `bind: true`, and `/api/simulation/design/ascending/{prepare,approve,activate}`):

- **NS[1] `Boot.NS`**, **NS[2] `Boot.Thread`** (1,024 words; explicit `heapReservations` for caller words `0..23` and `calculator.Pocket` words `24..101`, `policy: initialize`), **NS[3] `example.PocketV1`** (boot target), **NS[4] `calculator.Pocket`**.
- All C-list rows, all 6 named calls (`Multiply`, `Add`, `Subtract`, `Divide`, `Negate`, `Display`), and all 774 tuple accesses (118 caller + 656 calculator) bound cleanly without hand-inserted local Golden Tokens and without mutating the immutable library `.lump` files.
- **No automatic newer-revision substitution:** After binding v1, a newer revision (`v2`, changing `delivery: 10` to `delivery: 999`) of `example.PocketV1` was compiled and saved into the isolated library. Preparing and activating `PocketVerifyDisposable` afterward retained the exact selected v1 binary hashes and produced the exact v1 image (`a27157e914ae923c8b3cb96c245b9ce2ba706b74fb91340bf657505785d324c8`, `hardwareCertified: false`), which computed `delivery = 10` and `total = 386.5` (not `999`).

## Native Simulation Results on Exact Prepared Images

### 1. Full v1 Named-Value Example (`example.PocketV1.Calculate`)

- **Prepared image SHA-256:** `a27157e914ae923c8b3cb96c245b9ce2ba706b74fb91340bf657505785d324c8`
- **Execution:** 90,018 steps, 6 native `calculator.Pocket` `RETURN`s, `DR1 = 0` (`Success`), `Display` returned `"386.5"` (`DR8 = 5`), both `pvstate.active` and `native0.active` cleared to `0`.
- **CR5 named values:** `price = 125.5`, `quantity = 3`, `delivery = 10`, `total = 386.5`, `goodsOnly = 376.5`, `halfTotal = 193.25`, `deliveryCredit = -10`.
- **Boot-return boundary note:** After completing all calculations and returning `"386.5"`, boot-entry `example.PocketV1` executed its outward `RETURNAL #0` at PC 222 and hit `STACK_UNDERFLOW` through Boot.Thread's root sentinel frame. Startup/return continuation and physical output plumbing are addressed in downstream FPGA preparation.

### 2. Ordinary-Error Suite (Exact Prepared Image)

Each probe entered `NS[4]` (`calculator.Pocket`) through a real `LOAD CR1, CR6, #1` and E-authorized `CALL` on the exact prepared image (zero faults, 1 `RETURN`, `native0.active = 0`):

| Case | Method | Steps | `DR1` | Status Label |
| --- | --- | ---: | ---: | --- |
| `Divide(386.5, 0)` | `Divide` | 1,900 | 3 | Division by zero |
| `Add(9.999999999e99, 1e99)` | `Add` | 20,334 | 4 | Numeric overflow |
| `Divide(1e-99, 10)` | `Divide` | 3,416 | 5 | Numeric underflow |

In addition, a compiled failure-case caller (`example.PocketV1Failure` executing `Set({goodsOnly: 7, halfTotal: Divide(total, 0)})`) bound in a second disposable design against the exact same saved v1 `calculator.Pocket` returned ordinary status `DR1 = 3` (`Division by zero`), left all seven CR5 named values unchanged (`goodsOnly = 376.5`, `halfTotal = 193.25`), and cleared both active guards.

### 3. Integrity-Fault Suite (Exact Prepared Image)

Each probe entered `NS[4]` (`calculator.Pocket`) through the real bound E-GT and tripped a native `INVALID_OP` (`0xf7000000`) Hard Fault in slot 4 with 0 `RETURN`s and `native0.active = 1` retained, correlated directly to `calculator.Pocket`'s signed `hardfault_sites`:

| Probe | Method | Steps | Fault PC (NS[4]) | Correlated Reason | Source Line |
| --- | --- | ---: | ---: | --- | ---: |
| `Display(386.5 ^ 1)` (CRC-5 flip) | `Display` | 874 | 3160 | `R1_CHECK` | 3599 |
| `Add(Binary56(42), 1)` (wrong R1 tag) | `Add` | 877 | 113 | `R1_TYPE` | 200 |
| `Divide(noncanonical Decimal10, 2)` | `Divide` | 942 | 2171 | `R1_ENCODING` | 2498 |
| `Display(386.5)` with `native0.active = 1` | `Display` | 4 | 3798 | `POCKET_WORKSPACE_ACTIVE` | 4335 |

## Repeatable Verification Commands

- `python3 -m pytest tests/server/test_pocket_saved_lump_verification.py -v`
- `python3 -m pytest tests/server/test_pocket_compact_save.py -v`
- `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npx --yes playwright test tests/e2e/calculator_outline.spec.js`
- `node tests/simulator/test_pocket_display_and_example_native.js`
