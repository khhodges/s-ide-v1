# Independent-pool retirement and replacement reception

## Status and boundaries

Implementation and bounded local verification passed. All five composed cases
passed, including actual wire admission in the production top. This extends the
[closed-image retirement proof](native-reuse-closed-image.md), not the saved
application design or physical board.

The owner approved independent-pool reception on 2026-11-23. The previous
Namespace-body-only setup restriction prevented composing the two existing
paths: the recycled allocation at `0x10000` lies beyond the local 64 KiB
Namespace. Production setup now uses the physical RAM aperture. Namespace,
protected Thread and executable views still qualify the admitted SYSTEM/SR
origin. Receiver setup does not establish allocator ownership.

The composition also exposed a runtime-role mismatch: direct CALL produces an
X execution view, while normal RETURN's existing cLoad reconstructs RX. Runtime
role matching now accepts those two exact views of the admitted executable.
It still requires the same Namespace, Inform type, domain, B flag, slot,
generation, code base and extent. The controller must still provision the
canonical X role record; arbitrary rights variants are not admitted. Historical
static recipient matching and CALL/RETURN RTL are unchanged.

## Native sequence

1. Boot calls SYSTEM, which calls native SR retirement. The exact declared
   two-Namespace inventory, three Threads, external C-lists, allocator record
   and unchanged body/slack are checked before any release.
2. SR detaches old slot 5, preserving its version, limit and Word-3 identity.
   Actual PhysicalMemoryManager Release and Allocate replace ticket 42 with
   ticket 43 and clear all 512 words before returning the replacement reservation.
3. SYSTEM checks the allocator's returned address and ticket. It stages those
   actual returned values, the full 512-word capacity, 64-word replacement size,
   new destination slot 26 and expected SHA-256 through the production receiver.
4. Framed bytes arrive directly at the independent allocation. The packet
   supplies transfer identity and bytes, never allocation authority or address.
   RAM hashing cannot begin until exact outer-frame closure.
5. SR checks frozen and measured evidence, including Namespace, slot, counts,
   session, request, ticket and both digests. It checks the exact unresolved
   destination name, opens inspection, localizes two C-list entries and performs
   seal-last publication into new slot 26. The old slot remains detached.
6. SR ends inspection. SYSTEM explicitly releases custody before constructing
   the one new-slot Enter GT in private scratch and calling it. The changed
   program returns `DR2=88`, distinct from the retired program's `77`.

The replacement is a separately compiled changed software artifact, not a
hardware parameter. The native test services contain the fixed expected
artifact, assignment and bindings as software. No runtime host callback decides
whether to retain, writes the descriptor, clears memory or localizes a GT.

## Closure argument changes

The new image adds existing M-control and Artix7 device capabilities. Their
prevalidated descriptors use byte addresses, unlike RAM's word locations.
The native resolver recognizes only these exact descriptor pairs as disjoint
from RAM; it does not ignore arbitrary addresses or device slot numbers.

Private scratch becomes capability-bearing only **after** retirement,
publication and custody release. Before retirement, the fixed executing path
has neither created that GT nor performed the M-control/scratch operation.
Afterwards it creates only the exact new-slot GT and clears its scratch word.
This temporal source restriction replaces the simpler earlier image's absence
of any such operation. It is not a generic M API or proof for arbitrary USER
histories, callbacks or unknown capability stores.

Only the exact SR pool-read and allocator pool-write imports receive the
previously justified maintenance exceptions. Other holders still retain an
overlapping range. Receiver custody is never active during allocator clearing;
once armed it excludes ordinary CPU reads, writes and fetches over the whole
allocation, including slack.

## Checks

`hardware/test_native_reuse_delivery.py` covers:

- Successful complete composition with the explicit preloaded-image assumption.
- Successful composition through actual framed image upload, RAM hashing,
  runtime role admission and START in the production top.
- A retained peer reference: no descriptor retirement, allocator mutation,
  clearing or receiver arming.
- A corrupt replacement: digest failure, no publication or execution, custody
  retained for explicit recovery rather than an invented rollback.
- An old ticket in the incoming transfer: no publication or execution.

Observations check ordering from old-descriptor detachment through release,
reservation, whole-capacity zeroing, receiver arming, measured verification,
two localizations, publication, custody release and target execution. First-clear
cached authority is checked without feeding a decision into native software.
After publication, ordinary cLoad may rewrite the identical authority word while
clearing G. The observer requires SYSTEM, released custody and the CPU commit
lane for that bookkeeping; it never counts it as another publication. Location
or seal changes remain forbidden, and a Word-3 cache write requires the NS port.

Related tests retain physical-RAM edge/alignment/overflow/capacity checks,
admitted-role isolation, existing fresh-allocation Lazy Load, CPU custody and
software-independent production RTL export.

Local results:

- Composed native cases: **5 passed** (preloaded and wire success, retained peer,
  corrupt digest and old ticket).
- Receiver bounds and protocol checks: **29 passed**.
- Runtime role checks and production software-independence export:
  **19 passed**, including canonical-role-record rejection of RX and exact
  acceptance of the machine's legal post-RETURN view.
- Checked-memory direct custody regression: **15 passed**.
- Existing fresh-allocation native preloaded case: **1 passed**.
- The original closed-retirement image and emitted program remain byte-identical
  to their prior versions when the replacement extension is disabled.

This is one closed-image replacement cycle. It does not qualify arbitrary
heaps, prior USER relocation histories, shared ownership, interrupted retirement,
watchdog recovery, all-image lifecycle behavior or physical FPGA operation.
The final target CALL is explicitly issued by SYSTEM; this is not proof of
automatically resuming a USER CALL that originally faulted on an absent object.

The accelerated byte-level fixture retains the existing native-delivery test's
inter-byte spacing while execution is active. Sending direct payload bytes every
simulation clock can overrun the actual shared-memory receiver; that rejection
must not be bypassed or mistaken for a failed digest. Whole-image upload uses
its separate held-core fast path.

The [native lifecycle qualification](native-reuse-lifecycle.md) now extends this
with two consecutive native cycles and eight interruption outcomes. Its
preloaded startup and bounded fault/transport evidence remain distinct from
this document's one-cycle production wire-admission result.
