# Heap-first Counter: packaging review

**Current Counter:** The owner removed the helper and unreviewed example
material from this task. The current editable and saved `heap.counter` only
reads Count, increments it, writes it back, sets DR1 to zero and returns the
scalar in DR2. Its only capability declaration is SELF E. Heap preparation is
still explicit; this change does not bind, initialize or run anything.
The report and original source below are retained **historical v1 evidence**,
not the current implementation.

**Result:** One full-source `heap.counter` compiled and saved through the
ordinary trusted compiler, save-plan, approval-intent and save routes, inside
an empty disposable test library. This is packaging evidence, not execution.

## Open in the existing IDE

For ordinary editor access, open **Open File Catalog**, search `heap.counter`,
and choose **Editable source · heap.counter**. The discoverable working copy
is `simulator/cloomc/heap.counter.cloomc`; its explicit CLOOMC language header
prevents opening it under the previously selected Assembly mode. The current
working source removes the helper and future-example comments. Editing it does
not change the immutable historical packaging evidence.

**Open saved LUMP** is a separate picker: it lists only actual saved library
artifacts, not editable source files or isolated packaging reports. Its Sort
control offers A–Z and latest compile date, using retained compile timestamps
with unknown dates last. Selecting a sort does not open, compile or run a LUMP.

**Subsequent library publication, 2026-12-06:** After the owner reported that
the saved-LUMP picker still could not find Counter, the ordinary trusted
compile/save path saved `heap.counter` v1 into the development IDE's actual
library. Its full binary SHA-256 matches the retained artifact below.
It is now available through **Open saved LUMP**, not just source discovery.
No Namespace slot was assigned; saved Namespace and boot configuration bytes
were checked unchanged. No initialization, binding or execution was performed.
This later library publication does not alter the historical isolated report.

In the Namespace view, choose **Review historical Counter v1**. A read-only
deep link is also supported: append
`?debug=1&packagingReview=heap-counter#namespace` to the IDE's simulator URL.
Opening, inspecting, closing or reopening does not compile, save, select a
LUMP, reserve heap space, bind a destination, initialize RAM or send commands.
The historical Requester and its DATA-dependent physical trial remain held.

## Exact retained input and result

- Source: `server/heap-counter-review/counter.cloomc`
- Source SHA-256:
  `8bfb257e89c13973812042f86c576dd54e933bd3064df6894ce75275403f1e14`
- Private-library filename: `heap.counter.1.72c2535a.lump`
- Binary SHA-256:
  `be8484d48e236aaa3d78596efd1fe89ca337bf1a9b92629e836d25addf3539be`
- Complete stored bytes, decoded words, embedded API, component accounting,
  compiler-signed record and operation results are retained in
  `server/heap-counter-review/evidence.json`. The test library itself was
disposed of; that isolated attempt **did not add it to the live library**.
The subsequent explicit library publication is recorded above.

The ordinary save path verified compiler provenance. The saved binary's
compiler attestation was independently checked before disposing of the backend.
The retained reader checks decoded bytes, source identity, the exact embedded
source, API, layout, sizes, unresolved instruction sites and zero C-list entries.
The provenance record is historical evidence, not a destination grant.

| Component | Words | Bytes |
|---|---:|---:|
| Header | 1 | 4 |
| Instructions (dispatch prefix plus method body) | 6 | 24 |
| Embedded API frame | 206 | 824 |
| Embedded full source frame | 272 | 1,088 |
| C-list | 2 | 8 |
| Allocation padding | 25 | 100 |
| **Total** | **512** | **2,048** |

Frame costs include their length/marker words and byte-alignment padding.
Allocation padding is reported separately. Stored and decoded sizes are both
2,048 bytes for this retained file. No comparison with a stripped historical
payload is implied.

## Contract and unresolved requirements

The compiler/API preserve the owner-selected spelling `heap.counter`. Here
`heap` means the actual active Thread's CR5 Heap context, **not** a fixed global
data owner. The symbolic `Count` scalar is U32, one word, initially zero.
No concrete offset or Thread was supplied to compilation or saving. This
does not establish a runtime string lookup or automatic instance selection.

`Advance() -> U32` has no caller-supplied state. Its body reads symbolic Count,
increments DR2, writes Count, calls the unbound `diagnostic.Helper.Check`, then
returns without exporting capabilities. DR1 forwards helper status (zero
success, nonzero failure), while DR2 carries the scalar. The helper's reviewed
requirement is DR2 in/out unchanged, with DR1 for status. No helper implementation
or method selector was invented. The unresolved call is still a fault
placeholder, not a callable local GT. SELF and helper C-list entries are zero.

The source, scalar initial value and method API are embedded in the full
portable artifact. Ordinary application state has no standalone RW data GT.
Fresh-session preparation must initialize the eventual reservation once;
inspection, binding and method entry must not reset it. Reservations last
for that prepared session. Future explicitly selected Left/Right derivatives
share one Thread trust domain; their disjoint reservations are not security
fences. CALL/RETURN do not switch to an instance-specific CR5.

## Verification and stopping point

Focused tests exercise the real trusted compiler/save path in a fresh isolated
process, forbid repository writes and live service startup, compare all live
library/configuration digests, validate retained byte identities, and reject
tampered evidence. IDE tests check the actual read-only review entry, its
source/API/schema/costs, error/blocker presentation and preservation of drafts
and selection state. GET never runs a packaging attempt.

**Stop for review here.** No initialization, localization, destination binding,
native execution, host-emulated counter, physical operation or Lazy conversion
was performed. The one-session small-value sequence, helper ABI/result
preservation, scheduler/re-entry profile, interruption semantics, teardown/reuse,
output provider and transport require separate preparation and execution review.
There is no claim of purity, same-Thread adversarial isolation, general
arithmetic behavior or universal portability.
