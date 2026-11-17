# Phase 2 build-readiness audit — 16 November 2026

## Verdict

**NOT READY to freeze and synthesize the final Phase 2 application image.**
Ready for continued native software implementation and bounded integration
testing. This verdict does not withdraw acceptance of older, separately frozen
diagnostic candidates.

This was a read-only application/build audit. No saved LUMP, Namespace design,
binding, installed image or hardware was changed. Compilation requests produced
candidates only. Existing workspace saves were left untouched.

## Fresh checks

All seven current sources were submitted to the running IDE's `/api/compile`
endpoint, with language `javascript` (the CLOOMC++ compiler route). Every request
succeeded with **zero warnings**. This includes the actual trusted permission
boundary, not just standalone encoding. The approved UART R/W definition is
present in this workspace.

The current manifest has at least one non-archived saved file for every name
below. File existence was checked; exact source/binary identity, current
Namespace selection and saved method-table freshness were **not** certified.

| Abstraction | Fresh default IDE output, words | Saved non-archived file size(s), bytes | Missing integration |
|---|---:|---:|---|
| ide.PhysicalMemoryManager | 4,096 | 2,048 | Shared two-Namespace provisioning and composed acceptance |
| ide.consolidatedMint | 16,384 | 4,096 | InstallLump delegation to SR |
| ide.SecurityRegulator | 4,096 | 4,096 | MakeInformM, InspectBindingM, InstallLumpM, RetireLumpM |
| ide.Tunnel | 2,048 | 1,024 | Request, PollDelivery, ReleaseDelivery and complete native framing |
| ide.Amoeba | 2,048 | 8,192 | Retire, Collect, HandleDelivery and integrated scheduling |
| ide.AmoebaReadOnly | 4,096 | 4,096 | Generalize the bounded proof safely; not a second production Amoeba |
| ide.AmoebaStartup | 512 | 512 / 1,024 / 2,048 | Select and bind one exact intended revision |

**Size warning:** fresh requests used the API's default tier 2, embedding source
and comments. These counts are not a deployment runtime-footprint ledger.
Saved file sizes use bytes, not words. Different sizes do not by themselves
prove corruption or staleness. Neither these outputs nor the smaller standalone
candidate word arrays can be silently substituted for the selected build profile.
Freeze the intended profile and regenerate the placement ledger from those exact
bytes before claiming fit.

**Confirmed staging-capacity gap:** the current receiver holds one complete
LUMP in 16 KiB. The fresh default tier-2 consolidated Mint is 16,384 words
(64 KiB), so that artifact cannot use this receiver unchanged. The supported
LUMP size exponent permits up to 32,768 words (128 KiB), although actual
allocation must also fit available application memory. A compact deployment
profile may reduce the selected artifacts; its exact bytes must be measured
before declaring the 16 KiB buffer sufficient. No profile change, larger buffer,
chunked protocol or direct-to-final transfer is approved by this finding.

Machine-readable fresh observations:
`generated-artifacts/phase2-readiness/compile-audit.json`.

## Readiness by area

### 1. Software compilation — PASS, limited claim

The present source bodies compile. Missing methods remain missing.
Mint MakeInform/MakeOutform and Tunnel Fetch/Call retain explicitly unsupported
paths. General MakeOutform is **not** an additional prerequisite for the
pre-provisioned, slot-identity lazy-load loop.

### 2. Native allocation — bounded evidence exists

Allocate, Release, GetInfo and CanAllocate exist. The prior local
Mint/allocator RTL run reported ten passing cases; the simulator checks cover
non-mutating preflight, capacity and reuse. These tests were not rerun in this
audit. DATA allocation does not establish executable installation or exclusive
shared-manager custody across two Namespaces.

### 3. SR conversion and executable installation — BLOCKED

The required completed-binding proof and four missing SR methods are not
implemented in the current candidate. A matching slot number, type-bit edit or
host map is not proof. Exact unchanged Inform/Outform outcomes and NULL status
still need native acceptance. Resident SR remains the approved installation
owner; lazy Mint must delegate rather than provide a second installer.

### 4. Hardware and transport — real partial progress, not absent

Current `hardware/core.py` and `hardware/ordinary_change.py` contain internal
LLR integration and protected handoff machinery. Existing records describe
checked capacity, Boot recovery, full CSI3 installation, Namespace-aware
receiver ownership and native service-MMIO checks.

Do not confuse that guarded CALL handoff with general Outform materialization:
the mLoad/SR conversion boundary still needs its own proof.

The qualified candidate transport has CRQ1/Namespace-aware ownership; older
CAR1/CLA1 slot-only semantics are not sufficient for two Namespaces. The current
Tunnel source and the newer installation-record codec are not automatically
compatible with that qualified interface. Reconcile one end-to-end contract
before composing the final native service.

The retained UART receive/retry physical PASS qualifies a different frozen
diagnostic, not today's seven-source application. No new RTL simulations,
synthesis, timing checks or physical tests were run by this audit.

### 5. Retirement and reuse — BLOCKED for general integration

The bounded read-only Amoeba candidate provides real lifecycle evidence.
That does not discharge the two-Namespace reference-coverage obligation:
live/saved CRs, suspended Threads, RETURN frames and other retained access must
be accounted for before physical release. Shared-range retirement remains
outside the first single-owner scope; mutable/modified bodies stay resident.

### 6. Final image, bindings and fit — NOT ESTABLISHED

Required before freeze:

- Select exact saved revisions, especially the three non-archived
  AmoebaStartup candidates; do not select by filename or assume the latest.
- Reconcile the seven current source candidates with the approved resident
  Amoeba/SR copies, lazy services and single shared PhysicalMemoryManager.
- Verify both Namespace tables, reciprocal references, private service grants,
  SYSTEM/USER Thread homes and the bounded UART address/limit definition.
- Calculate common free-space ranges after all allocated LUMPs, manager state,
  Namespace/Thread structures, staging and alignment are excluded.
- Produce the exact image/source/configuration hashes and final placement map.

The seven-source compilation list is not the complete boot/application inventory.
This audit did not certify the 16-slot layouts or a final RAM-fit claim.

### 7. Release evidence — NOT READY

The final native two-Namespace program has no established integrated acceptance
here for cold load, exact resume, multiple waiters, wrong/stale delivery rejection,
retire A → reuse for B → reload A, and continued isolation.

Only after that composition is frozen should its exact exported RTL, constraints,
resource/timing/DRC reports and separately authorized physical tests qualify the
new candidate. Historical PASS results cannot be carried over by name alone.

## Recommended completion order

1. Reconcile the native service/protocol ABI with the existing guarded LLR and
   Namespace-aware receiver; settle completed-binding and reuse proof obligations.
2. Implement the missing SR methods, native Tunnel service, Amoeba orchestration
   and Mint installer delegation. Preserve explicit unsupported behavior elsewhere.
3. Compile and select exact saved artifacts under the intended output profile.
4. Bind both Namespace designs and compute the final common-memory ledger.
5. Run one integrated exact-byte native acceptance suite, then freeze the build
   inputs. Synthesis and physical operations remain separately authorized.

## Evidence consulted

- `Lazy-Load API.md` and `Lazy-Load Implementation.md`
- `docs/phase-2/README.md` and `docs/phase-2/test-checklist.md`
- `docs/lazy-lifecycle-unified.md`
- `docs/phase-2/next-fpga-core-integration-status.md`
- `docs/phase-2/next-fpga-build-inputs.md`
- `docs/phase-2/next-fpga-delivery-ownership-review.md`
- `docs/phase-2/uart-retry-physical-result.md`
- Current candidate sources, current manifest and saved-file existence
- Fresh real IDE compiler responses, with source SHA-256 recorded
