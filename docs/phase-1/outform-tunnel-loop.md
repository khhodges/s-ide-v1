# Slot-based Lazy Load and retirement: proposed end-to-end loop

Status: design for review, not implemented or hardware-qualified.
The Namespace-qualified slot identifies the designed LUMP. The IDE resolves
that reference internally; there is no separate ID request/reply. This does not authorize
provisioning, ISA/RTL changes or a new retained native identity table.

## Ownership

- **USER Thread:** owns the original operation and its exact Outform.
- **Amoeba / SYSTEM service in the requesting Namespace:** owns the pending
  request, tunnel exchange, loading decision and completion scheduling.
- **IDE:** supplies the exact LUMP assigned to the requesting Namespace/slot.
  Its internal IDs are not a prerequisite for issuing a Lazy Load request.
- **Shared PhysicalMemoryManager:** reserves/releases common physical memory;
  calls from the two Namespaces are serialized and run to completion.
- **Resident SR installation engine:** approved owner of executable
  installation and destination-local descriptor publication. Amoeba
  orchestrates; Mint delegates to the same engine without duplicating it.
  The installer is not implemented, and Mint's DATA-only CREATE is not its
  substitute.
- **SR MakeInformM:** checks a completed binding and converts the selected
  held GT; it does not initiate loading or substitute a newer revision.

## Sequence

1. **Prepare.** The Namespace has a pre-provisioned Outform slot for the
   required dot.name or its IDE-managed ID. The IDE knows the exact intended
   artifact for that Namespace/reference. The two Namespaces have independent
   slot meanings. Build preparation excludes all allocated LUMPs and reserved
   regions from the shared allocator's free range.

2. **Encounter the Outform.** The requesting operation cannot proceed using
   this reference. Preserve its GT, source location/register, operands,
   Namespace and Thread context. For CALL, suspend before committing CALL:
   no callee frame, context installation or advance past the CALL. This is
   the desired event boundary, not a claim that current hardware supports it.
   An architectural HardFault is not reinterpreted as a resumable miss.

3. **Accept one pending request.** SYSTEM retains the original operation and
   assigns its request correlation. The earlier tunnel design uses an
   IDE-issued session ID plus a non-reused request number; those identify a
   transaction, not object authority. Preserve the source generation so a
   reply cannot satisfy a slot that has since been reused. Do not allocate
   another pending record merely because the same request is still waiting.

4. **Check the existing local binding.** If the designed object is already
   resident and valid, use the completed-binding path without a tunnel request
   or another allocation. Slot identity selects the object; it does not by
   itself prove installation finished or that a descriptor is current.

5. **Request the LUMP once.** If absent, send one REQUEST for the Namespace and
   target slot. The IDE resolves its existing design assignment internally.
   The earlier target payload is the four Namespace metadata words plus the
   target slot, not the four words of the Outform slot. Keep request/session
   correlation in the envelope. Do not LOAD the target Outform just to send
   this message. There is no ID lookup exchange followed by a second fetch.

6. **Deliver and make room.** The IDE returns DELIVER with the exact assigned
   LUMP and validation information, echoing the request context. If it is
   unavailable/unready, retain the pending USER and accept a later delivery;
   do not busy-retry or substitute another revision. Before allocating, Amoeba
   ensures suitable free capacity. If needed, it explicitly retires an eligible
   resident body using the second half below. Do not use an allocator HardFault
   as a recoverable signal to attempt retirement.

7. **Validate and install once.** Accept only a complete, correlated delivery
   of the requested identity and bytes through the trusted admission path.
   Obtain physical space from the shared manager as needed, copy/validate the
   full object and perform authorized destination-local binding. Recheck the
   original Namespace/reference before publication. No executable grant or
   USER resume is permitted while installation or descriptor writes are partial.
   Preserve the pre-provisioned slot words until the final publication step.

8. **Complete binding and convert.** The authorized writer publishes a complete
   local descriptor and supplies completion evidence for this transaction.
   SR validates that the descriptor still belongs to this exact object and
   generation, then replaces only the selected Outform with its Inform.
   Preserve SR-entry permissions and other attributes except the necessary
   representation fields; DR1=0 on successful return.
   Retain the request identity through this handoff, not in a new permanent
   witness table. The native interface carrying that evidence remains to be
   specified and verified.

9. **Resume the original operation.** Mark the USER eligible. When selected,
   execute the original suspended instruction normally with all ordinary
   capability checks. Do not replay earlier instructions, skip the original
   operation, or resume by recovering from a HardFault.

10. **Close the transaction.** Release pending-message ownership only after
    successful conversion and the established scheduling handoff. The object
    remains allocated; finishing a request does not release its memory.
    Late/duplicate replies must not allocate again, republish a binding or
    execute the operation twice. Later accesses use the ordinary local path
    while the body remains resident.

## Second half: retire A, use its memory for B, reload A later

Retirement releases physical residency, not the Namespace slot or its assigned
LUMP identity. It is not Mint DESTROY and does not reassign A's slot to B.
The slot number remains the LUMP's ID within its Namespace. This lifecycle
does not require general MakeOutformM or a rewrite of every holder's GT.

1. **Select A explicitly.** For the first implementation, A must be read-only,
   unchanged from its admitted artifact and have a single-owner physical
   allocation. Keep mutable/modified bodies and shared physical ranges
   resident. Shared-range retirement is deferred; sharing the allocator does
   not imply sharing allocated bodies. Do not introduce checkpointing or
   automatic LRU selection.
2. **Check continued use.** Amoeba runs exclusively, with no concurrent USER
   execution, but must still protect executing service code, RETURN frames
   and suspended continuations in both Namespaces that require A's body.
   Shared physical allocations are outside this first retirement scope.
   Do not assume equal names imply shared allocation.
3. **Remove resident access first.** Through the authorized lifecycle path,
   put A's binding into the nonresident/Outform condition while retaining its
   slot and exact IDE assignment. No old Inform or cached context may retain
   usable authority to the soon-reused physical range. This requires a proven
   invalidation mechanism; replacing descriptor words alone is not that proof.
4. **Release A's range.** Only after that safety condition holds, call shared
   PhysicalMemoryManager.Release with A's exact address and allocation ticket.
   Do not release twice or discard required state after a failed operation.
5. **Allocate B.** The manager may reuse the released capacity for B if it
   fits. B keeps its own Namespace slot; no compaction or coalescing is assumed.
   Validate/install/bind B and resume its waiting operation.
6. **Later access to A.** A's retained slot identifies the same LUMP as before.
   Issue the same REQUEST/DELIVER pair, allocate whatever physical range is
   available, rebind A there and resume. A need not return to its old address.

For unchanged read-only bodies, the IDE already holds the reloadable artifact:
no save-body upload, retirement message or custody acknowledgement is required
in this first loop. Mutable/modified retirement is deliberately excluded.
If later authorized, durable saving and custody acknowledgement must precede
release; dropping changed bytes is never a simplification.

If no eligible retirement can provide space, do not evict protected/modified
objects or manufacture allocation success. Report the resource problem through
the established failure path; automatic recovery is not part of this proposal.

## Minimal application-level messages

| Message | Direction | Meaning |
|---|---|---|
| REQUEST | SYSTEM → IDE | Supply the LUMP assigned to this Namespace/slot, for this correlated request |
| DELIVER | IDE → SYSTEM | Matching artifact plus required validation information, or an explicit availability/error status |

There is no separate GET_ID/ID pair, local retirement request, load-complete
acknowledgement or resumed-execution acknowledgement. Necessary framing,
session setup and transport integrity are not removed by this simplification.
Availability status does not close a pending request as successfully loaded.

## Already-held Outforms after an earlier installation

A different holder may still have an Outform after another request loaded
the object. Its Namespace/slot and generation still identify the designed
object. Verify the completed local binding, then convert without an IDE
identity round trip, second download or allocation.

The designed slot assignment removes the need to look up a separate ID.
It does not remove runtime binding/version/attribute checks. The native
completed-binding check remains an implementation gate, not something this
diagram supplies. A reused slot cannot inherit approval from an old reply.

## Status and failure rules

| Condition | Outcome |
|---|---|
| Valid Inform supplied directly to MakeInformM | Retain exact Inform; DR1=0; no tunnel or fetch |
| NULL supplied to MakeInformM | Retain NULL; DR1 nonzero |
| Missing/unfinished binding supplied to MakeInformM | Retain exact Outform; DR1 nonzero; no implicit fetch |
| Assigned artifact not yet available | Outer Lazy Load request remains pending; USER stays on hold |
| Stale/duplicate or wrong-context delivery | Do not install, allocate or resume from that reply |
| Malformed/mismatched artifact or broken invariant | Reject; use the established fault path where applicable, never success |
| Interrupted installation | No partial grant or resume; no automatic rollback/recovery is assumed |

There is no new PassKey scheme. Request IDs are not credentials. The tunnel
must deliver through the trusted IDE/board control boundary; echoing a request
number is not authentication. Transport integrity, complete-message admission,
disconnect behavior and setup freshness require implementation, not assumptions.

## What is still missing

This closes the proposed control-flow definition, not the implementation:

- Current native Outform LOAD fails closed with `OUTFORM_UNAUTH`; safe
  suspend/resume ingress under unchanged ISA/RTL is not established.
- The editable Tunnel source has raw UART helpers, not this framed REQUEST/DELIVER
  protocol or a proven native receive path.
- Reply correlation and trustworthy completed-binding evidence still need
  concrete native interfaces; no separate ID-discovery interface is required.
- General LUMP installation, safe publication and SR MakeInformM are incomplete.
- Safe removal of resident authority before physical release, including cached
  contexts and continuations, is not yet established by this design.

Minimum acceptance includes cold load, already-resident conversion, NULL,
unfinished binding, wrong artifact, delayed/duplicate/stale reply, reused slot,
two Namespaces using the same slot number, and exactly-once original-operation
resumption. Also test retire-A/load-B/reload-A at a different physical address,
protected/mutable-body rejection, and no stale access after memory reuse.
Test exact native instruction bytes without host identity-map
substitution. No passing end-to-end result is claimed.

General MakeOutformM is outside this loop's prerequisites: the retained slot
is the LUMP ID. Implement and verify the slot's residency transitions and
safe physical-access removal without treating arbitrary GT rewriting as
required. This does not waive the native absence/resumption or reuse checks.
