# SR native binding reconciliation

Working baseline: the user-selected tracked
`sr-inspection-binding-review.json`. The older saved Namespace copies remain
comparison evidence only. This report does not provision bindings, change RTL,
resize a Namespace or select an executable image.

## Native routing result

`hardware/mload.py` fetches a GT from the source capability's base plus its
word index, but passes **active CR15** to `hardware/ns_gate.py`.
The gate addresses the descriptor at `CR15.base + GT.slot * 16` bytes.
Changing the source C-list address does not change that Namespace context.
M authorization does not supply another Namespace identity.

The isolated test `hardware/test_sr_inspection_namespace_routing.py` exercises
two source addresses against two active Namespace bases. All four cases reach
the descriptor in the active Namespace. It deliberately stops before accepting
any descriptor: this proves routing, not binding validity, inspection safety,
completed installation or MakeInformM correctness. No host identity resolver,
Lazy Load, live grant or RTL modification is involved.

Consequently, a bounded R view of the peer table lets SR inspect table words,
but **does not automatically make GTs found there usable as peer-object views**.
Equal slot numbers are not cross-Namespace identity.

## Allocation, view and slot are different quantities

| Requirement | Backing storage | Binding issue still to resolve |
|---|---|---|
| Local Namespace table | Existing Namespace allocation | Exact descriptor extent and native address order |
| Local starter Thread | Existing Thread allocation | Object-bounded R grant; reuse its entry if geometry matches |
| Peer Namespace table | Existing peer allocation | Reciprocal reference must provide the required bounded R view |
| Peer Threads | Existing peer Thread allocations | Peer-local GTs cannot simply be loaded under the local root |
| Mint bookkeeping and result | Reserved pool metadata, not two new storage LUMPs | Current code imports distinct bookkeeping and result views; verify their bases and bounds before merging entries |
| SRWork S and RW | One private 64-word allocation | Current SAVE index 1 and DREAD offset 62 refer to the same word through different bases |
| SRConfig | Current explicit configuration view | Cannot remove it until native code obtains the extent another approved way |
| PhysicalMemoryState and PhysicalMemoryPool | Allocator metadata and managed allocation range | Current code requires distinct state/pool views; metadata must remain excluded from returned free ranges |
| Artix7.UART and MControl | Hardware register regions | Separate bounded access: UART RW must not convey M-control W |
| Amoeba's legacy target/receiver/control imports | Old fixture dependencies | Replace or bind the actual imports; grouping them under Artix7 is not an implementation |

In particular, the current SR source saves at S-view offset 1 and reads at
RW-view offset 62. The native SAVE address is the cached base plus four times
the index. Those accesses coincide only if the S base is 61 words above the
RW base. A shared allocation therefore does **not** establish that one ordinary
Namespace descriptor can supply both current views. This requires explicit
layout/binding reconciliation, not simply two permissions on one slot.

**Subsequent SAVE qualification:** that paragraph records the old raw-index
implementation. Authorized SAVE fixes now resolve canonical c-list homes from
the object header. A guarded full-core test proves S and RW imports can share
one descriptor for the 64-word scratch object and address the same word.
Keep the conservative support allowance until the exact candidate is bound;
the test does not provision its private SRWork object.

Do not count every import as a new storage object either: local Namespace and
Thread entries may be reusable, and multiple grants can share an entry when
their native base, extent and identity requirements really match.

## Six inspection requirements, not six automatic new slots

The inventory contains two tables and four Threads:

- Boot.Services table and Boot.Thread.
- AliceMallory.Application table, Boot.Thread, Thread.2 and Thread.3.

For inspection executing in Boot.Services, its table and starter Thread already
have logical entries. The reciprocal peer-table reference is also required by
the approved design. Access to the three peer Threads remains unresolved.

The user approved an explicit local object-bounded R binding for each peer
Thread as the unchanged-ISA design route. It must be visible in the slot budget,
identify the exact peer object and preserve SR's field restrictions. It is not
permission to manufacture aliases or allocate duplicate Thread bodies.
The selected route is recorded in the tracked candidate with unassigned local
slots and physical bindings. The baseline requires three such entries in
Boot.Services and, for inspection by its local SR, one in AliceMallory.Application.
These counts depend on the declared Thread membership; the owner-slot labels
are not native binding proof. No new Thread-body memory is required.

Changing CR15 or executing SWITCH to inspect the peer would be a different
execution-context design. The current read-only inspection approval does not
authorize that shortcut.

## Slot-budget disposition

**The user approved a 32-slot Boot.Services planning budget. No saved or live
Namespace has been resized. The other Namespace's target remains unselected.**
Keep the intended service inventory visible: Artix7 hardware views, reciprocal
Namespace reference, Amoeba, SecurityRegulator, SelfTest, WukongCallHome,
consolidated Mint, CapabilityTest, PhysicalMemoryManager and Tunnel, alongside
metadata, self and starter Thread. Lazy services still need their assigned slots.

The earlier logical allocation of one SR workspace row, one pool row and
transport contingency is not a finished native binding count. The support
views above and peer inspection paths must be reconciled before declaring
remaining rows free. Do not silently restore MintCleaner/PassKeys, drop required
services, enlarge the live table or promise a minimum count from import names alone.

The following lower bound counts distinct required entries, not every import:

| Required entries | Count |
|---|---:|
| Metadata, self, starter Thread | 3 |
| Reciprocal Namespace reference | 1 |
| Eight named services listed above (including PMM and Tunnel) | 8 |
| Bounded UART and separate SR-only M-control views | 2 |
| Explicit R views of the peer's three Threads | 3 |
| **Subtotal before private/support views** | **17** |

This deliberately does not count an extra Artix7 group entry, and does not yet
add SR workspace/configuration, allocator state/pool, Mint bookkeeping/result,
or unresolved transport support views. Lazy services still consume assigned
slots; shared physical backing does not merge distinct executable identities.
Thus keeping this inventory and access route cannot fit 16 entries. This is
not a claim that 17 is the complete requirement or that 32 is already verified.

The three peer-view descriptors account for 12 table words (48 bytes), not
three new 256-word Threads. Under the existing power-of-two table convention,
32 slots is the approved planning boundary: 128 words / 512 bytes of table,
versus 64 words / 256 bytes at 16 slots. Support-view accounting must still
finish before promising that the larger candidate fits.

### Current support-view allowance

For planning, allow a separate descriptor for each current support view rather
than assume unproved sharing:

| Support views | Provisional entries |
|---|---:|
| SRWork S, SRWork RW, SRConfig R | 3 |
| PhysicalMemoryState RW, PhysicalMemoryPool RW | 2 |
| MintBookkeeping RW, MintResult L | 2 |
| Legacy AmoebaTargets L, AmoebaReceiver R, AmoebaControl W | 3 |
| **Support allowance** | **10** |
| **With the 17-entry core** | **27** |
| **Uncommitted contingency within 32** | **5** |

This is a conservative planning allowance, not 27 final assigned slots.
Mint remains one executable. Its two data views refer to reserved bookkeeping
storage, not extra Mint executables. SR's two workspace views share one backing
allocation. No Thread bodies are duplicated for inspection.

The five contingency entries are **not declared free**. Remaining Artix7
hardware views and exact service imports still need accounting. Amoeba's
UserThread/SystemThread execution bindings cannot inherit authority from SR's
R-only inspection grants. Its legacy receiver/control/target imports also
need replacement or verified bindings under the selected receiver contract.
Descriptor reuse requires matching native geometry and identity; sharing a
physical allocation or a group name alone is insufficient.

## Address-profile discrepancy

Current native SR `_Descriptor` computes a descending word offset:
`tableWords - 4 - 4 * slot`. The inspected default RTL Namespace gate uses
ascending byte offsets: `namespaceBase + 16 * slot`.
The candidate must explicitly select and verify the same physical profile
through its source and native execution tests. An `ascending` saved-copy label
does not prove these implementations agree. This report changes neither path.

## Remaining implementation dependencies

The access route and 32-slot planning budget are selected. Freeze object
extents and finish native support-view reconciliation. Do not remove services or
pretend that group labels supply differently bounded views from one descriptor.
The address-profile discrepancy above remains unresolved; planning capacity
does not authorize changing RTL or silently installing a different layout.

This does not replace MakeInformM's independent completed-local-binding proof.
A valid descriptor seal alone does not establish that its requested artifact
has completed installation. Native MakeInformM remains unfinished.
