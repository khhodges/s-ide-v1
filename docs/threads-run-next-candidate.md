# IDE-authored symbolic Turn

The default source now declares `Turn: U32 = 1` and accesses `Turn` by name.
Use [Program tuples by abstraction name](program-tuples-by-name.md) for the
explicit saved-artifact reservation, approval and simulator preparation flow.
The profile generator below is retained for variable-count native tests, not
as the programmer-facing tuple API. Historical offset-zero fixture evidence
is not proof of IDE binding or runtime initialization.

# Native `ide.threads.runNext`: C-list and Turn tuples

## Reviewed contract

The simplified design replaces the former service bindings
`ide.Controller.Thread`, `ide.TurnState RW`, `ide.TurnList L`, and
`ide.TurnListData R`. It is isolated source/test work, not a saved revision,
installed service, prepared image, or operational initializer.

`runNext()` has no arguments. It returns `DR1 = 0` after one worker explicitly
yields back, or immediately when the build-fixed worker list is empty.
Invalid Turn values and invalid authority fault; they are not treated as idle.

## Build-time layout

The executable's own C-list, addressed by CR6 during the CALL, contains:

| Row | Contents |
| --- | --- |
| 0 | SELF E |
| 1..N | Permission-free local Thread GTs in turn order |

The existing compiler permits 32 executable C-list rows, so this profile supports
0..31 worker entries. The former separate configuration object's 254-participant
geometry does not apply to this executable C-list. Repeated GTs may occur under
distinct tuple names; distinct names need not identify distinct Threads.

`Turn` is a named, one-word **data tuple owned by the threads instance**.
Its value is the actual C-list row, not a zero-based worker ordinal:
initially 1 for a nonempty list and 0 for an empty list.

The approved tuple environment uses CR5 for ordinary data. The compiler accepts
scalar declarations and named access:

```cloomc
tuples {
    Turn: U32 = 1;
}
// Inside runNext:
DREAD DR3, thread.self.Turn
DWRITE DR4, thread.self.Turn
```

`thread.self` denotes the originating Thread's tuple environment, not the
executing abstraction's SELF. The name is Thread-scoped; independent turns on
one Thread need distinct declared tuple names. Different Threads can use Turn
independently. There is no runtime string registry or additional access-control
boundary: normal CR5 checks still govern reads and writes.

The compiler also accepts I32 scalars and preserves legacy unqualified and
numeric native forms.
The integrity-covered embedded API retains the declarations and named access
sites in `tuple_contract`. Without an explicit destination layout, compilation
emits a deferred-binding warning and fault words at accesses, **not CR5[0]**.
It never initializes memory as a side effect of compilation.
`threads_run_next_profile.js` now supplies symbolic source and an explicit
disposable fixture layout; it no longer rewrites accesses to numeric offsets.
The compiler's `tupleLayout` option is a low-level destination-generation input,
not proof that a live instance has been reserved, reviewed or initialized.
The IDE now sends the Thread designer's exact selected Thread/Namespace
generation to the compiler server. The server resolves only its saved approved
tuple layout, not browser-provided offsets. It returns that immutable layout
for the browser's final compilation, and pins it in compiler caches and compact
source rebuilds. A missing, conflicting or stale approved layout is an explicit
error; compilation does not approve a draft or initialize a heap. With no
selected Thread, the portable artifact stays unresolved. Changing the selected
Thread during compilation rejects the pending result instead of applying it
to the new selection.

Names and initial values must agree exactly. In particular, the historical
`TurnState.turns = 0` actor tuple is not an alias for `Turn: U32 = 1`.
Updating a saved design, building a fresh Thread and adopting the new saved
software remain explicit operations, not compilation side effects.

## Root Amoeba setup

The local root profile is `simulator/cloomc/amoeba_thread_root.cloomc`, declaring
the same `ide.Amoeba` identity as a candidate later revision, not a new
abstraction. It uses:

```cloomc
main method Start() {
    initialize thread.self;
    // scheduling loop follows; it never branches back over setup
}
```

This explicit **source-language statement**, not an ISA instruction, expands
into ordinary native constant construction and DWRITE for each declared
scalar's initial value. It is allowed only once, first in Amoeba's main root
method. It does not execute during compilation or preparation. A fresh,
explicitly primed Thread runs setup on its first entry; a suspended Thread
resumes its existing continuation and must not be re-entered at Start to
“repair” a tuple. Ordinary calls and Run/Step continuation never reset Turn.

The local root repeatedly calls `threads.runNext` and HardFaults on a nonzero
service status. It contains no root RETURN or automatic fault recovery.
The optional `amoeba_dispatch_candidate.cloomc` profile performs the same setup
before its existing turn/Namespace-SWITCH loop. Its reciprocal Namespace
execution remains separately qualified. These are alternative source profiles
for the same identity; no saved revision was replaced.

The old bounded FIFO Retrieve/Save implementation is unchanged. This delivery
does not invent a new generic request ABI or hide Amoeba CALLs inside DREAD:
named scalar accesses stay native, using the environment set up by root Amoeba.

The instance builder must reserve that offset in the owning Thread's data-tuple
heap, check it against the real heap layout and all other tuple allocations,
and initialize it once before execution. The default standalone source uses
the configured worker names `Thread.2` and `Thread.3`, with
`Boot.Thread` running Amoeba. Turn must be initialized to 1 before execution.
These exact aliases are checked against the IDE's trusted hierarchy; invented
`ide.WorkerN.Thread` names are not valid substitutes.
That default is not authority to overwrite an
existing caller's heap. Multiple instances on one Thread need disjoint reserved
offsets and their corresponding compiled profiles; different Threads have
independent tuple heaps. No global cursor or extra Thread-context store exists.

The profile rejects invalid/duplicate capability names, more than 31 worker
entries, and Turn offsets outside the native immediate range 0..1023. An offset
within that encoding range still requires a real heap allocation. The fixture
checks actual heap bounds and marker reservations before execution.

## Native execution

For a nonempty list, the exact compiled code:

1. DREADs Turn from its build-resolved CR5 tuple offset.
2. Checks `1 <= Turn <= N`; malformed state explicitly HardFaults.
3. LOADs the selected Thread GT from CR6 row Turn into CR1.
4. Computes the next row, wrapping N to 1, and DWRITEs Turn.
5. Executes canonical ordinary `CHANGE CR1` (`0x27008000`).
6. Resumes after CHANGE when the worker explicitly yields back, then RETURNs
   success to the Amoeba-style caller.

Empty profiles emit no tuple access and no CHANGE. No mutable list-header read,
separate list capability, or controller-identity check is involved.

Native LOAD and CHANGE retain their authority, bounds, generation, type and
protected-frame checks. A fault after Turn publication does not undo that write
or cause a retry. Unselected entries are checked when selected.

Each worker has its return Thread GT in its **own executable C-list**. It LOADs
that GT and explicitly CHANGEs back to the Thread running Amoeba. Worker RETURN
only returns within the worker; returning through its root faults. A worker
that never yields never completes the controller's pending runNext call.
Ordinary CHANGE leaves the Namespace unchanged.

Removing the controller check is intentional: possession of service E authority
is no longer restricted by a hidden configured controller identity. Provisioning
must give each caller the correct local service/Turn tuple environment and each
worker its correct return GT. This is not a shared concurrent scheduler, runtime
registration API, or cross-Namespace Thread list.

CR1 and DR3..DR4 are service scratch under the existing CALL/RETURN ABI.
The method returns with capability keep-mask zero and DR1 zero.

## Verification and boundaries

Run `npm run test:threads-run-next` or the dedicated `threads-run-next-tests`
workflow. Disposable preinitialized Thread fixtures execute the exact compiled
native instructions, not a host scheduler. Evidence includes:

- Empty, singleton, 2-, 3-, and 7-worker rings and wraparound.
- Maximum executable C-list geometry (31 entries repeating a worker GT).
- Independent local instances with different Thread slots and native handoffs.
- Two instances on the same Thread, with different C-lists and disjoint Turn
  reservations; overlapping reservations are rejected before execution.
- Explicit nonzero tuple offset and adjacent private-data preservation.
- Suspended CALL/CHANGE continuations and nested worker CALL/RETURN.
- No return for a non-yielding worker; root RETURN faults rather than yielding.
- Exact native faults for NULL/stale/wrong-type/permission-bearing worker GTs,
  invalid Turn, missing tuple authority, and invalid incoming continuations.
- Empty success even without CR5 authority; no Turn read or write.
- Portable symbolic CALL binding to the actual candidate API and equivalent
  freshly compiled CALL execution.

The default two-worker profile measures 17 code words including method table
and compiler epilogue, 3 C-list words, 64 code-only allocation words, and 1024
words with embedded API/source. Turn uses one reserved word in an existing tuple
heap. There are no separate state or list LUMPs.

The legacy scheduling fixtures provision local bindings, initialized frames and
reserved tuples before execution. The additional native-root fixture leaves
Turn zero in a fresh Thread and executes the actual local Amoeba source to
initialize it; it verifies repeated native handoffs without reinitialization.
Protected Thread priming remains an explicit fixture prerequisite, not evidence
of operational Mint CREATE. No live allocation, saved-design replacement,
image adoption or physical FPGA acceptance is claimed.
No saved LUMP, Namespace design, prepared image, ISA/RTL, or physical hardware is
changed. Hardware qualification and operational integration remain separate.
