# Single-FPGA Xpoint starter

Status: design draft following owner review, 2026-11-18. No runtime implementation, live bindings or hardware changes are implied.

## Agreed model

One reusable Xpoint abstraction supports many crosspoints. A crosspoint is the directed pair (sender Thread, receiver Thread). Repeating the pair selects the same crosspoint; reversing it selects a different one. There is no independent channel ID and no Namespace slot per pair.

Each Amoeba execution context manages one Thread. Amoeba provides named tuple Read/Write: ordinary data through CR5 and GTs through C-list rows. Names resolve at compile time. The logical tuple is (name, message, GT); the name resolves locations rather than requiring a stored string.

Receiver-side tuple storage contains each pair's state. The receiver has Read authority and the sender Write authority. Selecting a pair is not itself an authority grant. One shared abstraction identity does not entitle a caller to another pair's tuple.

## Proposed logical interface

These are interface descriptions, not new accepted compiler syntax or a register ABI:

```text
Write(receiver, message, GT)   // sender is the actual originating Thread
Read(sender) -> (message, GT) // receiver is the actual originating Thread
```

The peer is an authorized binding, not an unchecked integer supplied as authority. Existing originating-Thread identity determines the caller side; no new identity subsystem or caller-selected self identity is introduced. The implementation must retain full identity/generation checks rather than comparing display names.

At compile/build time, each approved pair resolves to receiver data offsets, a payload capability row and the authorized access path. This is placement/binding information, not a second crosspoint identity. Multiple names for the same pair must not allocate independent crosspoints.

## Storage and authority

For each pair, reserve message storage and a GT row in the receiver's tuple store. Do not inherit the historical U32/eight-entry restriction as a generic contract.

### Proposed compiler-resolved layout

For a declared message of `n` words, let `d` be its allocated receiver data offset and `g` its allocated payload C-list row:

| Location | Meaning | Initial content |
|---|---|---|
| data[d] | Publication marker | CLEAN |
| data[d+1] | Publication revision | 0 |
| data[d+2] | Initialized indicator | 0 |
| data[d+3 .. d+2+n] | Message | Zero |
| capability[g] | Payload GT | NULL |

This costs `n+3` data words and one payload GT row per pair, excluding binding metadata. It costs no additional Namespace slot per pair. Compiler allocation must avoid existing reserved words, protected Thread state and SELF rows; these offsets are symbolic, not permission to use CR5[0]. Message shape is fixed by each compiled declaration, not a new runtime allocator.

Private binding metadata associates the directed identities with `d`, `n`, `g` and existing authorized data/capability views. It is not caller-writable. One receiver's tuples may share its existing backing allocation; this proposal must not reintroduce per-pair objects solely to obtain narrow GTs. Where hardware bounds cover the whole store, trusted native service code must check the pair and compiled offsets before access.

Read/Write are logical grants. DATA R/W alone cannot authorize capability LOAD/SAVE. Before coding, map these grants to the supported method and object permissions and show how unrelated tuples remain inaccessible.

| Operation | Native access required inside the service |
|---|---|
| Read publication metadata/message | DATA R via DREAD |
| Write metadata/message | DATA W via DWRITE; R for validation |
| Read payload GT | Church L via LOAD |
| Write payload GT | Church S via SAVE |
| Invoke service code | Church E via CALL |

These cannot be collapsed into one RWLS GT: the current simulator's `parseGT` uses mutually exclusive DATA and Church domains; Church E cannot mix with L/S. A mediated implementation therefore needs separate internal data and capability views. Public logical Read-GT/Write-GT representation and method restriction remain approval items: a common E-GT alone does not prove distinct read/write rights.

CR5 is context-relative: calling Xpoint does not automatically change the sender's CR5 into the receiver's heap. The receiving-store access path needs an explicit authorized binding and existing-ISA verification. No raw receiver-store capability should be returned to application code merely to bypass this requirement.

Proposed access sequence: identify the actual origin; resolve and authorize the directed pair; obtain the private receiver-store views from its provisioned binding; validate offsets and extents; perform the tuple operation. Receiver-local operations may use its CR5 view. Sender-side execution must use an explicitly authorized receiver view, or an approved receiver-context handoff; this draft chooses neither an invented CR5 switch nor implicit Thread activation.

### Inputs, results and status

Write takes the authorized receiver binding, the declared message value and one payload GT. Read takes the authorized sender binding and returns the same declared message shape plus payload GT. Origin is implicit in both. No backing-store GT is a public result.

Use the project convention DR1=0 on success and nonzero for ordinary status; HardFault is separate. Proposed symbolic statuses are UNINITIALIZED and REVISION_EXHAUSTED, with numeric assignments deferred to API review. Message/GT results are meaningful only on success. Invalid authority and dirty/corrupt publication do not become ordinary retry statuses.

CR1 is a candidate payload input/result, matching the existing native profile. The exact message/register-or-tuple ABI and peer-binding selector must be reviewed against the compiler: its current typed ABI allows only one capability input. Do not assume two new public capability arguments or DR4..DR15 result preservation; these registers restore on normal RETURN in the current profile.

## Example: three Threads, four crosspoints

| Pair | Receiver-owned tuple |
|---|---|
| A -> B | B's tuple for A |
| C -> B | B's tuple for C |
| B -> A | A's tuple for B |
| A -> C | C's tuple for A |

A -> B called twice is the same crosspoint. B -> A is independent. All four use the same Xpoint abstraction, not four executable Namespace entries. Counts are fixture sizes, not architecture limits. Actual storage and capability-table capacity still apply.

## Tuple publication proposal — requires approval and proof

Message and GT are separate machine writes. Neither ordinary access nor a single FPGA proves atomic tuple publication.

A candidate is a per-pair write-in-progress marker: mark before mutation, write data and capability, and clear only after completion. A reader must reject an incomplete tuple rather than return mixed contents. This proposal is valid only after proving the scheduling/interleaving assumptions, including read-side consistency and writer re-entry. A marker alone is not a mutual-exclusion mechanism.

Proposed sequence for review:

1. Writer checks authorization, CLEAN state and revision exhaustion before mutation.
2. Writer sets DIRTY, writes all message words, SAVEs the payload GT, sets initialized, advances revision without wrap, then clears DIRTY last.
3. Reader checks CLEAN and captures the revision, reads initialization and the tuple, then rechecks CLEAN and the same revision before returning results.
4. A changed revision or DIRTY observation HardFaults under this fail-stop candidate; no automatic retry is introduced. An initial CLEAN/uninitialized tuple returns UNINITIALIZED with no payload result.

For serialized writers and ordered completed word accesses, a reader spanning a completed write detects a revision change; one spanning an interrupted write detects DIRTY. Nonwrapping revision prevents an ABA match. Writer re-entry between the initial CLEAN check and marking DIRTY is not solved by this sequence: the single-Thread sender model must actually exclude that scheduling case or the candidate is insufficient. Native LOAD may itself fault before the second check, which is acceptable fail-stop behavior, not successful mixed delivery.

This is a conditional feasibility argument, not a native or RTL proof. The existing fixed-profile Save marks dirty before DWRITE/SAVE and clears it after revision publication, but its non-yielding/non-reentrant fixture cannot establish the new general scheduling assumptions. No new atomic instruction, scheduler lock or recovery service is assumed.

Retain native stale-GT faults and SAVE/LOAD semantics. No automatic retry, repair, version substitution or hidden host publication. Do not claim this supplies power-loss durability or exactly-once delivery.

## Deliberately separate policies

Amoeba tuple Read is non-consuming and Write replaces contents in the proposed storage interface. These storage operations alone are not message delivery guarantees.

Flag notification, empty/full representation, consuming reads, overwrite versus rejection, and blocking/wake-up rules require separate review. Do not silently adopt Wait/Signal or the old specialised FIFO. Generic Q supplies queued delivery when specified; Xpoint supplies pair identity, binding and access, not an implicit queue.

## Current implementation gap

The native Amoeba candidate currently compares fixed ThreadA/ThreadB identities and selects fixed state/entries rows. The current Flag implements an eight-entry circular FIFO. Neither is this general pair-indexed Xpoint model. Preserve those candidates as historical evidence until replacement is explicitly authorized.

## Verification required before implementation acceptance

- Four pairs above resolve independently, with no per-pair Namespace slot.
- Repeated selection of one directed pair reaches the same tuple.
- Unauthorized pair access and forged caller identity fail under existing authority rules.
- Data offsets and capability rows are independently bounded.
- GT transfer follows native SAVE/LOAD semantics, including stale authority.
- Interruption between message and GT publication cannot yield a mixed successful read.
- Scheduling interleavings and re-entry cannot violate pair isolation.
- Tests execute native services; host fixtures may provision isolated state but may not implement delivery.

## Next review

First settle the concrete receiver-store authority path and Read/Write ABI. Then settle publication and Flag delivery semantics. No network transport, compiler implementation, live migration, synthesis or FPGA flashing is authorized by this draft.

## Evidence and approval boundary

- `simulator/cloomc/amoeba_instances.cloomc`: current fixed identity selection, separate RW/LS views, dirty-before-write sequence and explicit failures.
- `simulator/cloomc/flag_fifo.cloomc`: current queue wrapper and CR5 scratch snapshots, not generic Xpoint code.
- `simulator/simulator.js`, `parseGT` / `createGT`: DATA/Church domain separation and legal Church permission combinations.
- `simulator/cloomc_compiler.js`, `_typedAbiSignature`: supported permission signatures and one-capability-input restriction.
- `scripts/build_amoeba_flag.js`: portable C-list rows remain zero; binding and runtime storage templates are separate.
- `docs/amoeba-flag-native-build.md`: existing call-result convention, non-reentrant fixture scope, and native SAVE/LOAD behavior.

The specification is complete as a review deliverable. Implementation readiness is not claimed: public grant encoding, receiver-view provisioning, exact ABI, scheduling assumptions and Flag delivery policy still need approval/proof.
