# Controller Turn layout — review draft

**Status: draft only.** This document does not approve or save a Thread design,
replace a LUMP, build an image, start execution, or change hardware.

## Proposed reservation

Use the existing controller identity, `Boot.Thread`, in `Boot.NS`.
Keep the existing Thread allocation and stack size.

| Setting | Proposed value |
| --- | --- |
| Controller | `Boot.Thread`, Namespace slot 1 |
| Thread generation | 0 |
| Namespace | `Boot.NS`, generation 0 |
| Thread body | 256 words, unchanged |
| Stack | 32 words, unchanged |
| Tuple | `Turn` |
| Source reference | `thread.self.Turn` |
| Type | `U32` (one `uint32` field) |
| Initial value | 1 |
| Heap-relative offset | 0, proposed for a fresh controller revision |
| Reserved size | 1 word (4 bytes) |

The target generations above were observed in the saved Namespace configuration.
They must still match when a design is explicitly approved. They are not proof
of the running hardware's configuration.

For this geometry, the ordinary heap occupies Thread-body offsets 18–211
(194 words), the stack 212–243, and the capability homes 244–255.
The proposed tuple occupies body offset 18, addressed by the compiler as
CR5-relative offset 0. This is a relative reservation, not a fixed physical
address. The remaining 193 heap words are outside this reservation; this
document does not certify them as free.

There is no saved approved controller tuple layout in the inspected
configuration. That absence does **not** prove its current heap is unused.
Before adoption, check the exact selected controller and its dependent code
for existing heap use. If offset 0 is occupied, choose a reviewed non-overlapping
offset and compile both candidate executables against that same layout.
Do not initialize or reinterpret a suspended controller's existing heap.

## Draft design record

The following uses the existing tuple-design schema. It is a review record,
not an import instruction or a replacement for the configuration's design lists.
The field name `value` is schema detail; the source name remains
`thread.self.Turn`, not `Turn.value`.

```json
{
  "sizeWords": 256,
  "stackWords": 32,
  "tuples": [
    {
      "name": "Turn",
      "offset": 0,
      "policy": "initialize",
      "fields": [
        {
          "name": "value",
          "type": "uint32",
          "size": 1,
          "initial": 1
        }
      ]
    }
  ],
  "target": {
    "slot": 1,
    "sequence": 0,
    "namespaceSequence": 0,
    "name": "Boot.Thread",
    "namespaceName": "Boot.NS"
  }
}
```

The initialization policy records fresh-state intent. It does not authorize
changing an existing Thread or decide how a later builder constructs its body.
The candidate Amoeba root must still execute its explicit native
`initialize thread.self;` once on fresh entry. That source behavior must not be
replaced by test or builder pre-seeding as evidence.

## Relationship to the scheduler

Both candidate `ide.Amoeba` and `ide.threads` declare `Turn: U32 = 1;` and must
resolve it to this same originating Thread reservation. It is one shared
controller cursor, not a separate word per executable.

In the current two-worker source profile:

| `ide.threads` C-list row | Meaning |
| --- | --- |
| 0 | Executable SELF E; never a worker |
| 1 | `Thread.2` |
| 2 | `Thread.3` |

Thus initial Turn 1 selects `Thread.2`. The service writes 2 before changing to
that worker; the next turn selects `Thread.3` and writes 1 before changing.
Workers must explicitly CHANGE back using their own configured return Thread
GT. The layout alone neither provisions those capabilities nor switches Threads.

This initial value applies to the nonempty two-worker candidate. An empty-worker
profile requires a separately matching declaration/layout with initial value 0;
it must not silently reuse a mismatched contract.

## Preserve the actors

Leave both existing actor designs unchanged:

| Thread | Namespace slot | Existing tuple | Heap offset | Initial value |
| --- | --- | --- | --- | --- |
| `Thread.2` | 11 | `TurnState.turns` | 0 | 0 |
| `Thread.3` | 12 | `TurnState.turns` | 0 | 0 |

Those counters are not aliases for the controller Turn. Their offset 0 belongs
to each actor's separate heap and does not overlap the controller's heap.
Preserve their register initialization, capability bindings, and generations.
Do not copy the controller reservation onto every Thread.

## Conditions for a later adoption

Approval of this draft would permit preparation of a controller design only
within the subsequently agreed scope. It would not itself authorize activation.
Before executing a future candidate:

- Recheck the exact Thread/Namespace generation and heap ownership.
- Preserve other design records; avoid conflicting controller layouts across
  the saved initialization and tuple-annotation lists.
- Compile the exact chosen Amoeba and threads revisions against the same
  approved controller reservation, without unresolved tuple accesses.
- Prepare a fresh controller through the established protected Thread-entry
  mechanism; do not restart a suspended continuation at the root.
- Verify native root initialization and repeated alternating worker handoffs
  while preserving both actor counters.

Saved executable adoption, image preparation, activation, and physical hardware
testing remain separate explicit operations. None was performed for this draft.
