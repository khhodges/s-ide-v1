# Native Amoeba named-instance candidate

This is a **separate portable candidate**, not a replacement of saved Amoeba V3,
an installed Namespace, or an FPGA-qualified image. The old A/B Flag sources
and saved binaries remain unchanged.

## Owner decisions

On 2026-11-20 the owner selected local named instances and Queue, build-time
instance provisioning, and “Let the code HardFault with error id” for interrupted
Save. No Xpoint communication, network Room, runtime creation/resizing, automatic
retry, rollback or power-loss durability is included.

The governing review is `amoeba-named-instance-application-review.md`.

## Build and verify

```sh
node scripts/build_amoeba_named.js
node simulator/test_amoeba_named.js
node simulator/test_amoeba_named_rtc.js
node simulator/test_amoeba_named_root.js
node scripts/test_amoeba_named_artifacts.js
```

Output is under `generated-artifacts/amoeba-named/`, excluded from Git and
deployment. It includes canonical portable LUMPs, their exact embedded sources
and APIs, an allocation template, explicit binding manifest, and an RTC
instruction certificate. Rebuild to reproduce files; the scripts never import
the server or write live LUMP storage.

The four new suites are also registered as the script-only aggregate
`bash scripts/run-all-tests.sh amoeba-named-instance-tests`. These are native
simulator and artifact checks, not hardware release certification.

## Organization

One reusable `ide.Amoeba` executable serves multiple independent Thread
contexts. Each context belongs to exactly one current-generation Thread,
not a paired A/B context. Build-time context declarations create local
name selectors and private instance bindings. The default demonstration has
three Threads, each with `Work` and `Events`; these counts are demonstration
choices, not a machine limit.

`resolveName(binding, threadName, instanceName)` rejects undeclared names
during build and emits the local numeric selector. CLOOMC callers use that
compiled value in DR2, not a runtime string or public instance GT. This is an
offline source specialization, not new general CLOOMC string-call syntax.
The exported `ide.NamedDemo` shows the resolved calls.

The same `ide.Queue` code operates on all six default instances. Names are
local: A's `Work` is not B's `Work`. Each lookup compares the immutable
build binding with actual CR12 through native TPERM EXACT. Stale Thread
generations and unknown names HardFault. This is a local-Namespace profile;
cross-Namespace aliases or networking are not certified.

### Authority

- Applications receive Queue E, **not Amoeba E or store capabilities**.
- Queue receives Amoeba E and is trusted native code for these declared
  instance schemas. The E grant authorizes the whole service, not a new
  method-limited or name-limited token.
- Amoeba alone holds the private DATA RW and Church LS views of each store.
  Native DREAD/DWRITE/LOAD/SAVE enforce the actual permissions and bounds.
- Root activation selects Start explicitly. Its protected entry context is
  provisioned separately; it is not a public application Amoeba grant.
- RETURN masks expose only the payload CR1 where needed. Store capabilities
  never become public outputs.

There is no host caller-attestation callback and no access to diagnostic
`callStack` as authority. This profile uses a closed, exact native call graph.
Adding an unreviewed function with Amoeba E would give it service authority:
that is a new trust/provisioning decision, not a supported sandbox extension.

## Instance layout and API

The first schema is four `(U32, GT)` cells plus two generic U32 metadata
fields. Queue interprets the metadata as head/count. Amoeba itself does not
consume cells, append, or infer FIFO policy. Larger/multiword schemas require
a new compiled schema, not silent resizing.

Each instance occupies 64 words with a standard five-row C-list:

| Word / row | Purpose |
|---|---|
| word 0 | Native LUMP header, cw=0, cc=5 |
| word 1 | Dirty publication marker |
| word 2 | Nonwrapping revision |
| word 3 | Schema ID 701 |
| word 4 | Capacity 4 |
| words 5–6 | Generic metadata |
| words 7–10 | U32 cells |
| words 11–58 | Reserved |
| word 59 / C-list row 0 | SELF |
| words 60–63 / rows 1–4 | GT cells |

Working metadata is copied to CR5 words 1–3: revision, metadata0, metadata1.
CR5[0] is left untouched. No additional capability-environment register is
invented. A selected cell travels as DR3/CR1; copying the entire committed
store or granting application write access is unnecessary.

| Method | Selector | Inputs | Results |
|---|---:|---|---|
| Amoeba.Retrieve | 0 | DR2 name; DR4 0 metadata / 1 cell; DR5 cell | CR5 snapshot; DR3/CR1 for cell |
| Amoeba.Save | 1 | DR2 name; CR5 snapshot; DR4 0 metadata / 1 write / 2 clear; DR5 cell; DR3/CR1 on write | Success only after publication; preserves CR1/DR3 |
| Amoeba.Start | 2 | Native current Thread | Calls its bound application, then CHANGE to bound supervisor |
| Queue.Enqueue | 0 | DR2 name, DR3 message, CR1 GT | DR1 status |
| Queue.Dequeue | 1 | DR2 name | DR3 message, CR1 GT after Save succeeds |
| Queue.Peek | 2 | DR2 name | DR3 message, CR1 GT, no consumption |
| Queue.GetInfo | 3 | DR2 name | DR2 count, DR3 capacity |

**These are new candidate method indices, not the old Amoeba ABI.**
Callers must use the new exact API; never replace a bound older executable
in place. DR1=0 means success; Queue EMPTY=1 and FULL=2 are ordinary results.
NULL is a valid payload and is distinct from EMPTY.

## Save and HardFault

Retrieve copies working metadata without granting a committed-memory view.
Queue modifies that snapshot. Save validates name, Thread, schema, cell bounds
and expected revision before mutation. It marks DIRTY, writes the selected
cell and metadata, advances revision, and clears DIRTY last.

- Fault before the first publication write: committed bytes are unchanged.
- Fault during publication: later access detects DIRTY and HardFaults.
- Fault after clearing DIRTY but before reply: state committed, caller may
  not have received success. No automatic retry or rollback.
- A second local instance remains independent of a damaged first instance.

Authored faults set DR1 to a diagnostic ID before the existing HARDFAULT
encoding; this is **not a normal RETURN**. Exact-source diagnostic metadata
also contains the symbolic ID. Architectural faults keep their native causes
and are never postponed to write an application ID.

| ID | Meaning |
|---|---|
| AMOEBA_101 | Unknown instance / Thread generation |
| AMOEBA_102 | Incomplete publication |
| AMOEBA_103 | Incompatible schema/capacity |
| AMOEBA_104 | Invalid tuple operation/index |
| AMOEBA_105 | Stale working revision |
| AMOEBA_106 | Revision exhausted |
| AMOEBA_107 | Payload requires resolution outside local RTC |
| QUEUE_201 | Invalid queue metadata |
| QUEUE_202 | Demonstration enqueue failed |

Native SAVE clears B. Ordinary LOAD may transport a stale Inform unchanged;
using that stale authority faults normally. Outform payloads can be stored
unchanged, but this local RTC candidate rejects their retrieval with
AMOEBA_107 before LOAD can request an external fetch. This includes valid-slot
Outforms, not only missing targets. Peek and Dequeue leave such tuples intact.
Resolving an Outform belongs outside the local transaction; it is not
implemented or silently retried here. This is an explicit service restriction,
not a change to global LOAD semantics. No M grant or raw GT conversion is added.

## Run-to-completion boundary

The evidence is for a **resident cooperative local execution profile**:
no armed timer IRQ, host-dispatched services, lazy service loading, mutable
service code, or device callbacks during an operation. The profile does not
disable a live timer or override the scheduler; incompatible configurations
are rejected by the offline verifier.

The build verifies final Retrieve/Save and Queue instruction bytes: only
forward branches, bounded local instructions, and exact Queue calls to
Retrieve/Save are admitted. It rejects CHANGE, SWITCH, Lambda, computed/backward
branches and arbitrary nested CALLs in that call chain. Thus the ordinary
native instruction sequence has no scheduling exit between Retrieve and Save.
Start's CHANGE is outside the transaction, after the application returns.
The certificate supplies a conservative instruction bound for Queue operations.
HardFault remains an immediate exit, never masked.

`verifyFixture` checks exact installed service bytes, native bindings, local
RAM extents and no timer/host-dispatch configuration for isolated execution.
It also rejects Namespace handler overrides and already-pending external fetches.
This is a build/provisioning verification boundary, **not a new hardware
interlock against a debugger or external writer**. The native simulator tests
hold that configuration fixed during instruction stepping.

This does not certify RTC for the existing live IDE image, arbitrary interrupt
handlers, asynchronous hardware timers or a different call graph. Those require
separate exact-image admission and physical evidence before adoption.

## Provisioning and adoption

Use the manifest's per-context bindings, not names guessed from the old
FlagState/FlagEntries rows. Allocate a distinct template for every instance;
initialize SELF through the normal authorized destination binding path.
Bind each data/capability pair to the **same** allocation with RW/LS respectively,
and bind each Thread identity with its actual generation.

Bind Queue's sole service import to this exact Amoeba candidate. Application
C-lists receive Queue only. Bind each context entry to the reviewed application
E-GT and the supervisor to its existing Thread GT. Initialize Thread homes and
protected continuation through the normal approved preparation path.

The template is runtime state, not a new executable/catalog artifact.
The demo fixtures create these allocations only in private simulator RAM;
they do not constitute permission to allocate over live Namespace entries.

The implementation's tests cover native operations and exact artifacts.
No published server, saved Namespace, live boot image, or physical board was
changed. Physical acceptance and any live adoption remain explicit next steps.
