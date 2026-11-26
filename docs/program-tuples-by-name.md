# Program tuples by abstraction name

Named tuple access is compiler software. There is no new instruction, register
alias, string registry, scheduler or per-abstraction heap protection.

```cloomc
abstraction ide.threads {
    capabilities { SELF E, Thread.2, Thread.3 }
    tuples {
        Turn: U32 = 1;
        Progress { count: I32 = -1; }
    }
    method Example() {
        DREAD DR3, Turn
        DWRITE DR4, Turn
        DREAD DR5, Progress.count
        IADD DR1, DR0, #0
        RETURNAL #0
    }
}
```

## Grammar and types

One `tuples { ... }` block belongs directly inside the abstraction, outside
methods. Scalar declarations are `Name: U32 = literal;` or
`Name: I32 = literal;`. Structured declarations contain scalar fields:
`Name { field: U32 = literal; }`. Decimal and hexadecimal literals are supported.
Initial values must fit the declared unsigned/signed 32-bit type.

Tuple and field components contain up to 32 letters, digits or underscores,
starting with a letter or underscore. Duplicate names, including case-only
duplicates, are errors. References use the exact declared case. There are at
most 64 tuples and 64 fields per tuple, with at most 1024 scalar words total.

The first delivery supports only scalar data accesses. `U32` maps to the
designer's `uint32`, `I32` to `int32`, both one word. Existing designer `utf8`
and `words` reservations remain valid unrelated reservations, but are not
silently exposed as scalar symbols. GTs stay in the executable's C-list.

`DREAD[condition] DRn, Tuple[.field]` and
`DWRITE[condition] DRn, Tuple[.field]` are standalone native statements.
Existing explicit `DREAD DRn, CR5, #offset` and other numeric native forms are
unchanged. Symbols lower to ordinary native operations with the reviewed
CR5 immediate offset; no offset-zero default exists.

## Source, layout and runtime are different

1. **Source schema:** types, field order and literal initial values belong to
   the exact saved source. Requirements and named access sites are also
   embedded in the integrity-covered binary API, including API-only output.
2. **Draft reservation:** the selected Thread designer proposes disjoint
   ranges from that saved program. Names use the declared abstraction:
   `ide.threads.Turn`, not invented `first.Turn` / `second.Turn` owners.
3. **Approved layout:** saving the reviewed Thread design freezes its exact
   Namespace/Thread names, slots, generations, geometry, executable hash and
   reservations. It does not build, initialize or activate anything.
4. **Initialized runtime words:** the explicit simulator preparation action
   reviews and materializes new reservations in a matching, stopped simulator.
   Its result reports reserved words and changed values separately.
5. **Current runtime values:** subsequent native DWRITEs are normal volatile
   state. Repeating preparation does not restore initial values.

For multiple instances of one abstraction on one Thread, use an explicit
abstraction-qualified instance name such as `ide.threads.Background`.
Instance dot-names are limited to 96 characters; qualified reservation names
are limited to 160 characters.
Its tuple becomes `ide.threads.Background.Turn`. The portable program still
uses `Turn`. Each instance needs a separate localized executable copy and a
distinct reservation; there is no contextual CALL dispatch. Separate Threads
may use the same abstraction-qualified names without sharing memory.

## IDE workflow

1. Write the source, compile using the normal IDE compiler, and save through
   the normal review flow. No helper script is required.
2. Open **Builder → Thread Lump**, select the originating named Thread, then
   find **Source-defined tuple instances** below its existing tuple designer.
3. Click **Refresh saved tuple programs** and select the exact saved executable.
   The instance name defaults to its declared abstraction name.
4. Click **Review new reservation**. Review qualified names, heap ranges and
   source initial values. Accepting changes this design draft only. Existing
   drafts and unrelated reservations are preserved.
5. Inspect the reservations in the existing tuple designer. Editing their
   schema or initial values inconsistently with source is rejected at approval;
   change source and explicitly select a new saved binding instead.
6. Use **Save for next build** to approve the exact layout. This action does
   not require building or installing a boot image.
7. With a matching disposable simulator context loaded and stopped, click
   **Review simulator preparation** for the selected instance. Review the
   proposed private executable slot and reservation writes, then accept.
8. The result identifies the localized executable and E GT for an explicit
   native caller. Preparation never invokes a method or modifies a caller's
   C-list implicitly. Use ordinary native CALL / CHANGE / RETURN conventions.

An unbound portable binary contains terminal fault words at named access
sites, not executable CR5[0] guesses. Ordinary symbolic capability binding alone
leaves the tuple status unresolved. Explicit preparation verifies exact saved
bytes and the approved layout, then changes a private simulator code copy.
Canonical saved binaries are never localized in place.

## Rejection and lifecycle

Preparation rejects a different/unapproved draft, missing/stale executable,
changed Thread or Namespace generation, wrong geometry, occupied code slot,
overlapping ranges, and untracked nonzero reservation contents. It never
adopts or repairs an unknown runtime context. Run and Walk must be stopped.
Existing native context words must have explicit reservations in the selected
Thread layout; a zero-looking or unlabelled area is not inferred to be owned.
Preparation initializes only the selected source instance, not unrelated
reservations or the whole Thread.
If review becomes stale before confirmation, no tuple writes are applied.
Re-preparing an unchanged instance preserves its current values and reports
zero changes. Reset discards the simulator's preparation record; there is no
durability promise across resets or rebuilding a Thread.

Existing **design-intent evidence** and build annotations are not proof that a
runtime instance has been prepared. The existing explicit full Thread-build
initializer remains a separate operation and may initialize fresh generated
bodies; it is not silently treated as this simulator preparation record.
The separately reviewed native root-Amoeba startup interface is also retained;
it does not implicitly initialize or bind these source-owned local instances.

All code running on a Thread still has the Thread's ordinary CR5 authority.
Dot-names prevent naming collisions; they add no privacy or ACL. Native
capability checks, Thread isolation and exact machine faults remain unchanged.

## Verification

- `node simulator/test_named_tuples.js`
- `python3 -m pytest tests/server/test_named_tuples.py tests/server/test_symbolic_binding.py -q`
- `node simulator/test_tuple_preparation.js`
- `node simulator/test_threads_run_next.js`
- `bash scripts/run-named-tuples-e2e.sh`

The browser acceptance uses isolated copies of all writable IDE state. It
selects the copied saved Namespace explicitly, labels its generated Threads from
the saved Thread-count/layout authority, and leaves unrelated actor-admission
experiments lazy. The setup refuses workspace files and links to them; it does
not rebuild or replace the retained boot image or relax artifact admission. It
exercises the real compile/ownership, save/reopen, reservation approval and
simulator preparation paths, then steps the localized native accesses. Native
scheduling tests separately cover worker selection, publication before CHANGE,
wraparound, empty success, explicit worker return and exact faults.
