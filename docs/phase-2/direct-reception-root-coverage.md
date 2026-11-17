# Direct reception: private-custody gate investigation

16 November 2026. Offline source inspection and native-instruction simulator
probe only. No live Namespace, saved LUMP, hardware or production RTL changes.

## Result: Gate R remains blocked by incomplete reference coverage

The current bounded collector recognizes saved references by target **slot
number**. It does not establish that every other descriptor or retained resolved
reference is disjoint from the physical range being collected.

An isolated adversarial fixture reproduced this distinction:

| Case | Native Collect result | Following load of B |
|---|---|---|
| Saved USER home holds A's own slot | 1 — retained | No free block |
| Saved USER home holds another slot naming A's physical range | 0 — collected | 0 — B loaded into that range |

The second case retains the alias GT in a scanned USER home and leaves its
descriptor valid at the reused address. The replacement body matches B's bytes.
The root scanner therefore misses this physical alias even **within one
Namespace**; two-Namespace coverage cannot be inferred from its current PASS cases.

This fixture provisions the alias before execution. It does not prove the
approved final image permits such an alias, or demonstrate an exploit against
a saved image. It shows why either alias exclusion must be proved for the exact
image or overlapping references must be handled by the native collector.

## Evidence and limits

Command: `node scripts/audit_direct_receive_roots.js`.

Observed: `BLOCKED_ALIAS_COVERAGE`, deliberate exit status **2**. This is a
diagnostic blocker result, not a passing safety test. Machine-readable evidence
is written to `generated-artifacts/direct-reception/root-coverage.json`.

The fixture executes the unchanged native lifecycle and CheckRoots instructions.
It uses the existing word-addressed JS simulator and byte-source device model.
It is not RTL parity, transport verification or a saved-image replay.

The existing read-only lifecycle and PhysicalMemoryManager simulator suites
also passed in this investigation. Their passing bounded cases do not negate
the demonstrated coverage gap.

**Earlier write boundary:** Allocate clears the chosen range before returning.
For recycled storage, reuse safety must therefore already hold before that
clearing write, not merely before the UART's first byte. Proving custody only
after calling Allocate would be too late. The admitted release/free-pool
invariant must justify reuse before allocation can clear it.

## What the current code establishes

| Reference or state class | Current evidence | Missing obligation |
|---|---|---|
| Allocator tickets | Reject stale/duplicate release requests | Tickets do not revoke object authority |
| Released records | Reused whole and zeroed before return | Clearing bytes does not revoke read/write access |
| Provisioned Thread homes | Twelve saved capability homes scanned per listed Thread | Prove the inventory complete and interpret each reference in its owning Namespace |
| Protected RETURN frames | Native frame-chain checks and target-slot retention | Cover aliases and all relevant Namespace/Thread contexts |
| Same-range alias via another slot | Counterexample above | Prove absent or retain the affected range |
| Live resolved CRs/caches | Not discharged by saved-home scan alone | Capture/check or exclude every live authority path |
| Stored GTs in heaps, queues or C-lists | No general scan in the bounded collector | Classify future resolution versus retained physical authority; prove exclusions |
| SR, Mint, manager pool grants | Broad trusted service views exist in the design | Prove exclusive custody and authorized behavior throughout the window |
| Receiver, debug and other memory masters | Outside this slot-based root scan | Separate write-access exclusion and Gate W surrender/drain proof |

## Approved resolution direction — not yet implemented

The user approved this approach on 16 November 2026. The
[range-retention contract](range-retention-contract.md) defines the required
checks and remaining native dependencies. This approval does not close Gate R.

Use conservative **physical-range retention**, with Namespace-qualified
reference interpretation, rather than treating different slot numbers as
evidence of disjoint storage. A valid retained reference capable of reaching
any part of the candidate range prevents release. Missing coverage or malformed
context must not produce a successful collection result.

This preserves stable slot identity and does not require automatic version
increments, rewriting every holder, or inventing a hardware pin bit. It still
needs the exact root inventory, native inspection authority, context mapping
and exclusive execution argument before implementation can claim Gate R closure.

An exact-image proof that certain alias classes cannot exist may reduce the
inspection required. Such exclusions must be supported, not assumed from this
fixture or from an allocator's fresh/released flag.

Trusted maintenance views such as the allocator's whole-pool grant need explicit
custody/behavior proof; naively treating them as ordinary USER roots would pin
the whole pool. Conversely, calling a holder "trusted" is not permission to
omit it without showing that its authority cannot escape or interfere.

Until resolved, do not enable direct reception into recycled application
storage. A never-exposed range is not automatically exempt: its private custody
and exclusion from all pre-existing broad grants must also be established.
