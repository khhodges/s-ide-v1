# Amoeba and Flag — native build and binding guide

These are portable, unbound executable candidates, not an installed Namespace
or a qualified FPGA release. Build with `node scripts/build_amoeba_flag.js`;
test with `node simulator/test_amoeba_flag_native.js`.

## First-build profile

- `ide.Amoeba`: Start (0), Retrieve (1), Save (2).
- `ide.Flag`: Put (0), Take (1), Peek (2), Info (3).
- Two compile-time Thread bindings A/B and eight entries per Thread.
- Each entry is one U32 message and one GT.
- Name 0 means own Inbox. Name 1 means peer Outbox and allows append only.
- Existing ISA GT semantics are approved: SAVE clears stored B; LOAD can
  resolve Outforms or HardFault. No raw M is granted to either abstraction.

Ordinary LOAD can return a stale Inform GT unchanged; the subsequent consumer
operation faults on its stale authority. A completed Take is not rolled back
by that later consumer fault. An unresolvable Outform faults during Retrieve,
before Take consumes the entry. Neither case silently upgrades the GT.

This implements a bounded typed FIFO-instance profile of Retrieve/Save, not a
general-purpose tuple allocator. Save receives an append/consume edit and
validates its revision against private storage; it does not accept arbitrary
live-memory handles. Additional schemas require a separately compiled profile.

## Working tuple and publication

Reserve CR5 words 1..3 for head, count, and revision. Word 0 remains reserved
for existing SR tuple work. DR4..15 follow normal CALL preservation, so the
working snapshot crosses calls in the Thread heap rather than invented DR
return registers. Operations are bounded, non-yielding, and non-reentrant
within this reserved workspace.

Amoeba alone receives the instance storage capabilities. Retrieve returns
only the working snapshot and optional message/GT, not the writable store.
Save checks the binding, operation, revision, bounds, and occupancy before
mutation. It writes a dirty marker before any mutation, then clears it only
after metadata and payload changes finish. Dirty instances HardFault on
subsequent access. There is no automatic rollback, retry, or repair.
Revision exhaustion returns status 6 rather than wrapping.

This is fail-stop publication, not power-loss durability. HardFault can occur
after publication but before result delivery; successful commit and receipt
are different facts.

## Required bindings — do not infer them from names

Amoeba's C-list:

| Row | Declaration | Required binding |
|---|---|---|
| 0 | SELF E | Amoeba's local Enter GT |
| 1 | ide.ThreadA | Exact current-generation Thread A identity, no data grant |
| 2 | ide.ThreadB | Exact current-generation Thread B identity, no data grant |
| 3 | ide.FlagStateA RW | A's private instance backing object, DATA RW |
| 4 | ide.FlagEntriesA LS | The same A object, capability LS |
| 5 | ide.FlagStateB RW | B's distinct private instance backing object, DATA RW |
| 6 | ide.FlagEntriesB LS | The same B object, capability LS |
| 7 | ide.EntryA E | Thread A application entry, method 0 |
| 8 | ide.EntryB E | Thread B application entry, method 0 |
| 9 | Boot.Thread | Supervisor Thread for explicit CHANGE after application return |

Flag has SELF E and ide.Amoeba E. No committed-storage capabilities may be
given to Flag or ordinary application code. A/B must be distinct Thread
identities and their backing objects must be distinct, non-overlapping objects.
Bindings are destination-local derivatives; the exported originals stay zero.

The owner approved these declarations under the local `ide` node. Earlier
downloads used undefined foreign `app.*` names and failed IDE compilation;
use the corrected source, not that earlier embedded copy. The offline artifact
build now validates the actual trusted hierarchy and records canonical leaves.
This does not create the declared objects or grant destination authority.

The Start root identifies the current Thread with existing TPERM EXACT against
CR12, calls its configured application entry, then yields to the configured
supervisor with CHANGE. Resuming that continuation dispatches the next
application iteration. This does not initialize Threads or alter fault roots.

## Instance provisioning

The two executable files are not the mutable instances. Each participating
Thread also requires a private 64-word storage allocation:

```text
0       LUMP header: size 64, cw 0, cc 9
1       dirty (initially 0)
2       revision (initially 0)
3       head (initially 0)
4       count (initially 0)
5..12   messages
55      immutable SELF capability
56..63  payload GT rows 1..8
```

`flag-instance-template.bin` is a zeroed runtime template, not an executable
LUMP for catalog upload. Instantiate it separately for A and B and bind row
zero through the normal authorized provisioning path. Do not reuse an existing
live allocation or overwrite a saved Thread.

## Call ABI

DR2 is the compiled name, never a Thread argument.

| Method | Other inputs | Outputs |
|---|---|---|
| Put | DR3 message, CR1 GT | DR1 status |
| Take / Peek | none | DR1 status, DR3 message, CR1 GT |
| Info | none | DR1 status, DR2 count, DR3 capacity |
| Retrieve | DR4=0 own metadata, 1 own oldest tuple, 2 append metadata | DR1, CR5[1..3]; DR3/CR1 on tuple read |
| Save | DR4=1 append or 2 consume; DR8 expected revision; DR3/CR1 tuple | DR1 status; CR1 preserved only on success |

Statuses: 0 OK, 1 EMPTY, 2 FULL, 3 BAD_BINDING, 4 BAD_OPERATION,
5 CONFLICT, 6 EXHAUSTED. Machine authority/LOAD faults and dirty/corrupt state
remain HardFault. Outputs are meaningful only when DR1 is zero.

Flag.Put/Info scrub general capability results. Take/Peek return only CR1.
The methods do not publish an instruction that raises or clears a Boolean flag:
the named Flag is a FIFO.

## Import and release boundary

Use the two `.lump` files as portable candidates in the IDE's existing
upload/admission workflow. Do not bypass its integrity or provenance checks.
Adding the two executable entries alone does not provision the required
Threads, stores, or bindings. Inspect and bind those separately before running.

No manifest, saved Namespace, boot image, installed Amoeba, or physical board
is modified by the offline build. Cross-Namespace routing, network transport,
Room ownership, and automatic recovery are not implemented in this profile.

## Verification scope

The native regression script executes actual CALL/RETURN and Start/CHANGE
instructions. It covers independent Thread FIFOs, producer endpoints,
wraparound, full/empty non-mutation, NULL, B clearing, stale Inform use,
unresolvable Outforms, revision conflicts/exhaustion, capability scrubbing,
generation mismatch, missing storage authority, and publication interruptions.
It also triggers a real missing-S HardFault after the dirty marker and confirms
that subsequent reads reject the partially written instance.

The exported files are checked for matching embedded source/API, canonical
filename hashes, declared sizes, and zero portable C-list rows. The test fixture
localizes only its private copies; the exported bytes remain unbound.
The test is script-only and is not a claim that the full project release suite
or RTL/physical hardware qualification passed.
