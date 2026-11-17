# Namespace-aware physical-range retention

## Decision and status

The user approved **Namespace-aware physical-range retention** on 16 November
2026. This replaces slot-only comparison as the intended safety argument for
shared-pool reclamation. The existing bounded native collector has not yet
been upgraded to satisfy this contract.

The user subsequently approved the [bounded read-only inspection design
scope](sr-root-inspection-design.md) across both Namespaces. Neither approval
installs inspection grants or authorizes a new witness table, ISA/RTL changes,
live provisioning, or a bitstream build. The
[counterexample](direct-reception-root-coverage.md) remains valid.

The selected access model is object-bounded R views with native SR field
restrictions, not hardware-enforced subregion views. This avoids adding
subregion objects solely for inspection, without asserting that the required
cross-Namespace bindings already exist.

## 1. Candidate range

Start with the protected allocator record for the exact allocation being
retired. Establish ownership and current state through the authorized native
service path. The allocation ticket correlates the record; it is not a secret
or an authorization credential.

Use the **whole allocation capacity**, including slack, not merely the old
artifact's byte length or the incoming payload length. Release and subsequent
Allocate can reuse/clear the whole block.

Represent the candidate as `[base, end)` in physical **bytes**. Convert word
counts with checked multiplication and calculate the exclusive end with checked
addition. Reject malformed, zero-length, out-of-pool or wrapping extents. A
word-addressed simulator fixture is not evidence of byte-addressed RTL parity.

For a valid reference extent `[rBase, rEnd)`, overlap is:

```
rBase < end AND base < rEnd
```

Adjacent ranges do not overlap. Partial overlap, containment, and identical
ranges do. Never use equality of starting addresses as the overlap test.

## 2. Reference interpretation

Each reference must carry its authoritative owning Namespace context. A slot
number alone is not global identity. Resolve against that context, not whichever
Namespace happens to be active during inspection.

Distinguish:

- **Known NULL:** no authority.
- **Unresolved reference:** do not LOAD it, invoke Lazy Load, flip type bits or
  assume it is a cached physical reference. Establish its actual native semantics
  and whether any resolved authority survives alongside it.
- **Resolved live authority:** inspect its effective physical extent, or prove
  that the relevant cached authority was discarded before inspection. Reading a
  newer Namespace descriptor alone cannot disprove a surviving old cached extent.
- **Saved references and continuations:** interpret them with the Namespace
  context required when restored; include execution/return access, not only
  data R/W permissions.

An ordinary USER reference that can reach any part of the candidate range
requires retention even when its slot, generation or declared artifact name
differs from the retiring object. Metadata names and simulator host identity
maps are not native proof of reachability or absence.

## 3. Complete inventory, not a caller-selected subset

The exact admitted two-Namespace design must account for:

1. Every participating Thread and its saved capability homes.
2. Protected RETURN frames and suspended execution continuations.
3. The currently executing register/cache state and its transition to the
   inspection window.
4. Capabilities stored in heaps, queues, C-lists or other objects, with a
   demonstrated distinction between future name resolution and retained
   physical access.
5. Alternative Namespace entries/views that can expose the same physical bytes.
6. Trusted maintenance grants and non-CPU memory writers.

This is a coverage obligation, not a demand to scan arbitrary untyped memory
and interpret every integer as a GT. Each class needs a native inspection path
or a proved exclusion for the exact image. Missing classes do not default to
empty. No new permanent inventory/witness object is selected by this document.

## 4. Trusted maintenance views

SR, the allocator and other explicitly authorized maintenance code may hold
whole-pool views. Treating every such view as a USER root would permanently pin
the pool; ignoring every SYSTEM-held view would be unsafe.

Any exception therefore needs evidence of exact holder/code identity, view
bounds and rights, permitted operations, confinement from USER code, and
exclusive custody throughout inspection, transition and reuse. A PetName,
privileged-looking slot, E-GT or caller-supplied “trusted” flag is insufficient.
This contract grants no new exception and does not widen any view.

## 5. Results and ordering

The following are proof outcomes, **not new public method names, ordinals or
numeric status assignments**:

| Outcome | Meaning | Allowed action |
|---|---|---|
| RETAINED | A valid ordinary reference overlaps the range | Leave storage unavailable for release/reuse |
| UNPROVEN | Missing coverage, context, custody or valid geometry | No successful collection; stop fail-closed under the native fault contract |
| CLEAR | Complete coverage and custody established, with no disallowed overlap | Continue the existing validated retirement sequence within the same exclusive window |

CLEAR is not a reusable certificate. Another Thread, root mutation, reentrant
handler or loss of custody invalidates the argument. Keep the relevant checks,
descriptor transition and release decision in the approved exclusive execution
window; do not introduce concurrency control as an assumed existing guarantee.

Only after safe retirement may the allocator expose the range as released.
**The proof must precede Allocate's clearing writes**, not merely the receiver's
first payload byte. Receiver write-authority surrender and draining remain the
separate Gate W obligation; this range check does not discharge it.

The first scope still excludes mutable/modified bodies and shared-owner
reclamation. Overlapping authority causes retention, not automatic eviction,
version increments, holder rewriting, or an expanded reclamation scope.

## 6. Native implementation dependencies and acceptance

Before implementation can claim coverage, identify the concrete admitted root
inventory, Namespace provenance of each root, existing native inspection
access, cache-discard/inspection evidence, and justified maintenance exceptions.
These are not supplied by the approval of the algorithm.

The current SR native contract supplies `Namespace RW` for the **active**
Namespace table and `SRConfig R` for its extent. Those imports alone do not
establish inspection authority over both Namespaces' complete root sets.
Cross-Namespace read-only inspection design scope is now approved; the existing
grant is not thereby widened. Concrete native access paths, exact bounds and
the complete admitted root inventory still need to be established.

Required cases include same-slot and different-slot overlap; cross-Namespace
overlap and same-number/disjoint slots; partial and slack-only overlap;
adjacency; malformed/wrapped extents; saved RETURN and suspended roots;
unclassified/missing roots; and a purported trusted view escaping to USER.
Extend the isolated alias diagnostic into a native acceptance case once the
implementation exists. Do not change its BLOCKED result into a PASS by deleting
the alias, suppressing the result, or using a host-side reachability oracle.

Gate R remains open. This contract also does not supply the completed-binding
evidence required by MakeInformM; safe reclamation and Inform conversion remain
distinct native obligations.
