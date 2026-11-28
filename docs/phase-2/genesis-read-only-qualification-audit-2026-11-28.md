# Genesis experimental BIT: read-only qualification audit

**Audit date:** 28 November 2026  
**Task:** Final-form FPGA bitstream  
**Verdict:** retained experimental build is internally traceable and has passing
constrained implementation results; it is **not a qualified final-form release**.

## Scope

This audit read local retained files and compared their recorded identities.
It did not modify hardware sources, constraints, software designs, saved
LUMPs, images, or the existing evidence. It did not run elaboration, synthesis,
implementation, a remote command, or a board operation. This document is the
only new audit output.

Remote checkpoint existence and present board contents were not queried.
Recorded historical vendor outcomes are distinguished below from checks
performed during this audit.

## 1. Build identity and provenance

| Item | Retained identity |
| --- | --- |
| BIT | `experimental-genesis.bit`, 3,826,002 bytes |
| BIT SHA-256 | `19eb5e16b801f0cce292ac2c37198a21f361ef7116580ebc0731b37eab1286d7` |
| Corrected emitted Verilog SHA-256 | `705a042c1562082c4d2de2a6205196091c71a6eb2260364c44a56a164235a6be` |
| Synthesis checkpoint SHA-256 | `da18134e33de9d053c4f46df82b64a62885074460a87c3ddcf08a4962330f89f` |
| Implementation profile SHA-256 | `aa626ea059e0f12885d9256fb85cf2e6ae7c80e7d43e5ca45fdf61e579b7334e` |
| Terminal receipt SHA-256 | `fd99b66bbde5344035f457dcd19416bb4e5bb3803a7061a334a3052617282c61` |
| Routed checkpoint, recorded SHA-256 | `7a74684a0183e1fb7d877d76821c082cc5f4765e1cd58b69c4228d24a168a6f5` |
| Vendor / target | Vivado 2026.1; XC7A100T FGG676, speed grade −2 |
| Historical completion | 24 November 2026, 18:48:02.678779 UTC |

The synthesis and routed checkpoint identities are supported by retained
receipts and linked profiles, not fresh local hashing of those checkpoint
files. The routed checkpoint was explicitly retained remotely rather than
downloaded.

### Locally rechecked

- The implementation profile matches the terminal receipt's profile hash.
- All **10 implementation payload files** match their profile hashes, including
  the runner Tcl, clock guard, both original XDCs, and deferred physical XDC.
- All **111 frozen reference files** match the export experiment's recorded
  inventory.
- All **11 corrected synthesis-input payload files** match their profile hashes.
- The corrected synthesis input Verilog matches the implementation profile's
  source identity.
- The corrected synthesis profile points to the exact retained guarded profile.
- During the immediately preceding recovery check, the BIT and all **15**
  retained report/log files matched recorded sizes and SHA-256 hashes; no
  subsequent input changes were made.

The provenance chain identifies a particular historical build. It is not an
approval signature, a whole-design equivalence proof, or proof that the FPGA
currently contains that BIT.

## 2. Constraint context and implementation results

Both original constraint files are retained and hash-matched:

| Constraint | SHA-256 |
| --- | --- |
| Baseline Wukong XDC | `a50dbe318aaa62a092a0d4417c8ef9a8d1899bd84ad78710c145c98d3d7476e2` |
| Genesis SD overlay | `f5deda5dd44017b4b6b4c5280068bb38d45c565d2ccd02f076295e7ccd563ccc` |
| Deferred implementation XDC | `2264c530f0e877c352488dd7893f23568f71784513fba16f0701a4191da6763e` |

The successful vendor log records restoration of the complete original timing
context. Its actual clock collection was empty before reading the original
XDCs and contained the primary clock and generated clocks afterward:
`sys_clk_pin`, `clock25.feedback_raw`, and `clock25.divided`.

The retained clock report gives a 20 ns board input period and a 40 ns generated
execution-clock period: **50 MHz input, 25 MHz execution**.
Original voltage/configuration properties and the stronger Error policy for
enabled NSTD-1/UCIO-1 checks were restored rather than weakened.

| Historical result | Evidence / limitation |
| --- | --- |
| Vendor exit | 0; no timeout |
| Completion | Exact executed `IMPLEMENTATION_TRIAL_COMPLETE` line and successful `write_bitstream` command |
| Routing | 65,865 routable nets fully routed; zero routing errors |
| Worst setup / hold slack | +0.260 / +0.055 ns |
| Routed DRC | Zero reported violations |
| Bitstream gate | Zero Errors and Critical Warnings |
| Slice LUTs | 36,515 / 63,400, 57.59% |
| Slice registers | 28,670 / 126,800, 22.61% |
| Block RAM tiles | 100.5 / 135, 74.44% |

These establish that this experimental netlist fit and met its constrained
internal timing checks. Earlier checkpoint-context failures were superseded
by this successful run; they are not outstanding placement/timing failures.

### External timing remains incomplete

The routed timing report explicitly lists:

- No input delays for `sd_card_detect_n` and `sd_miso`.
- UART RX has its original false path, not an external input-delay budget.
- No output delays for `led0`, `led1`, `sd_clk`, `sd_cs_n`, `sd_mosi`,
  and `uart_tx_pin`.
- Zero unconstrained internal endpoints, clock-multiplicity findings, or
  disconnected generated clocks.

Not every asynchronous peripheral necessarily needs a synchronous external
delay constraint. However, this report does not establish the missing SD
board/card timing budget or fitted-socket insertion polarity. Those remain
explicit qualification obligations, not permission to add guessed delays,
exceptions, or different clocks.

## 3. Retained hardware profile

The frozen guarded profile records:

| Contract | Recorded value |
| --- | --- |
| Allocation memory | 131,072 bytes, 128 KiB |
| Staging memory | 16,384 bytes, 16 KiB |
| UART | 57,600 baud |
| Image protocol | `CSI3-namespace-v2` |
| Wire protocol | `genesis-framed-v1` |
| Power-on software state | `startsEmpty: true` |
| Source fingerprint | `df30e4fbf7c1218a70c477a1e76f19ec4e22bd5b066405423cc556783e2a475d` |

The Genesis preflight documentation separates this hardware-only profile from
historical image-pinned exports. It reports source-level software-independence
and preloaded-image rejection checks. The existing independence test compares
production RTL exports while changing legacy image/program inputs; it is
stronger than merely comparing different test labels.

This audit inspected that test's scope but did not rerun it or generate new
hardware. Its existence and prior reported pass are not proof that the complete
replacement/lazy-load lifecycle succeeds on this exact BIT.

The 16 KiB staging field must not be casually reinterpreted as the approved
maximum deliverable LUMP: delivery-path behavior and the separately approved
permanent limit need to be reconciled explicitly. Likewise, the profile itself
does not establish final owner acceptance of every permanent machine limit.

## 4. Differences from today's source

Of the **103** source files in the frozen dependency manifest, **four** differ
from their corresponding current workspace files:

| File | Observed difference | Qualification consequence |
| --- | --- | --- |
| `hardware/dread.py` | Current code latches the accepted capability and removes the fixed Namespace-slot check from exact M-device recognition. | The retained BIT cannot be credited with those current RTL changes. |
| `hardware/dwrite.py` | Current code removes the fixed Namespace-slot check from exact M-device recognition; explanatory comments also changed. | Another functional RTL difference requiring an explicit source-baseline decision. |
| `hardware/hw_types.py` | Comments clarify the legacy M-device slot constant's role; the shown diff does not change executable statements. | Hash drift exists, but this diff alone is not a behavior change. |
| `server/boot_image.py` | Current builder rejects unresolved source-defined tuple programs from boot images. | Software build/admission behavior differs; inclusion in the dependency manifest alone does not prove different FPGA gates. |

The other 99 entries matched. This comparison does not authorize reverting
current code or updating the frozen bundle.

There is no finding here that the old BIT necessarily fails because of these
differences. The finding is narrower: **the old BIT is not evidence that the
current DREAD/DWRITE mechanisms have been synthesized or qualified.**

## 5. Evidence gaps against the final-form acceptance criteria

| Required outcome | Audit status | What remains |
| --- | --- | --- |
| No application-specific build inputs; two software sets produce identical hardware | Partial source-level evidence | Bind the exact chosen release baseline to retained independence evidence; do not substitute a different export or count a test definition as a BIT-level lifecycle result. |
| Whole-design behavior preserved through export and synthesis | Open | The experimental path includes export changes; receipts explicitly keep `behavioralEquivalenceEstablished: false`. Local compatibility and selected-cone results do not close it. |
| Startup state preserved | Bounded evidence only | Retained accounting covers 54 physical zero-INIT mappings plus nine source bits proved irrelevant, not 63 physical INIT observations or whole-design equivalence. |
| Whole image A, changed image B, changed/new lazy LUMPs, retirement/reuse on the same hardware | Not established for this exact BIT by audited evidence | An exact-build lifecycle record, including native install/resume evidence and rejection cases. |
| Two-Namespace operation and approved memory/delivery limits | Not closed by the profile alone | Exact-build execution evidence and reconciliation with the reviewed contract. |
| Watchdog, reset/fault boundaries, and wrong-owner rejection | Not closed by this implementation receipt | Exact-build behavioral evidence; positive internal timing is not functional proof. |
| Frozen source, constraints, resource/timing/DRC provenance | Experimental provenance available | Select and approve the release baseline; current RTL differs from the retained source. |
| External SD behavior | Open | Board/card timing, both SPI rates, electrical assumptions, and fitted-socket detection polarity. |
| Three repeatable physical acceptance runs and IDE operation | Open | Separately authorized programming/testing tied to the exact BIT and raw observations. No board was queried here. |
| Final release acceptance | Open | The terminal receipt explicitly records `releaseVerified: false` and `physicalQualificationPassed: false`. |

“Not established” means the inspected evidence does not close that requirement;
it is not a claim that no related test or implementation exists elsewhere.
This was a bounded retained-build audit, not an exhaustive project-wide search.

## 6. Recommendation and next authorization boundary

Do **not** repeat synthesis just because the earlier worker stopped: the retained
experimental run already completed. Do not flash it under this read-only
authorization or label it final-form.

The next decision is the source baseline:

1. **Continue qualifying the frozen experimental BIT:** preserves the existing
   build and its older DREAD/DWRITE behavior. It cannot demonstrate the newer
   RTL fixes.
2. **Prepare a current-source candidate for later qualification:** first do a
   bounded local impact/acceptance review of the two functional RTL differences
   and the unresolved exact-build behavior gates. This audit does not authorize
   RTL edits, elaboration, a new vendor run, or programming.

For a release intended to include the current fixes, option 2 is recommended.
Its next step should be local impact review, not an immediate rebuild.

The final-form FPGA task remains open. No final completion is claimed.

## Evidence locations

- Retained implementation profile, payloads, BIT, receipt and reports:
  `generated-artifacts/genesis-bitstream-original-constraints-2026-11-24/`
- Frozen source snapshot and guarded profile:
  `generated-artifacts/genesis-candidate-preflight-2026-11-23-sv/`
- Export experiment's frozen-file inventory:
  `generated-artifacts/genesis-export-experiment-2026-11-24/export-summary.json`
- Corrected synthesis inputs:
  `generated-artifacts/genesis-corrected-init-vendor-check-2026-11-24/inputs/`
- [Experimental bitstream run history](genesis-experimental-bitstream-attempt.md)
- [Genesis build preflight](genesis-build-preflight.md)
- [Startup irrelevance evidence](genesis-stash-upper-bit-irrelevance.md)
