# Native reuse lifecycle qualification

## Status

All **nine native lifecycle cases passed** in focused local runs: two-cycle
success, six exact-site native HARDFAULTs, partial reception, and transport
interruption during actual RAM hashing. This extends the
[independent-pool composition](native-reuse-delivery.md). It changes disposable
software and test tooling only, not production RTL, saved applications or board
state.

## Consecutive cycles

One preloaded image, hardware model, image epoch and Thread perform two native
retirement/reuse/reception/installation/execution cycles. There is no reset or
host RAM repair between them:

- Retire slot 5, allocate ticket 43, receive and publish slot 26, execute result 88.
- Clear ordinary cached/saved homes and the temporary scratch GT, rebind CR5
  to the disjoint readable Work object required by normal CALL, retain only
  structural C-list M authority, then advance a private scalar round counter.
- Inspect the actual updated inventory and localized body, retire slot 26,
  allocate ticket 44, receive and publish slot 27, execute result 99.

Both cycles use the actual PhysicalMemoryManager and clear the complete
512-word allocation before reception. Detached rows keep their generations,
limits and identities. Only the location and its seal change. A second immutable
localized-body copy is admitted as software evidence; it is not receiver data or
a host-supplied runtime decision.

The same native SR implementation recognizes two exact inventory states.
The private scalar counter selects expected bytes, not a precomputed safe
outcome. Both states still undergo Namespace/binding, root, frame, C-list,
overlap and unchanged-body checks before retirement.

## Interruptions

Native HARDFAULT instructions are compiled at six boundaries. Their actual
fault PCs must map to the specific injected instruction in the compiler's
source map, not another failure with the same fault code.

| Boundary | Required retained state |
| --- | --- |
| Retirement seal invalidated | Old location retained, seal zero, old allocation still live; no clearing or reception |
| Allocator Release returned | Detached old row, released record and old ticket; no allocation or clearing |
| First allocator zero | New ticket consumed and record allocated; only one word cleared, no receiver setup |
| First C-list localization | Verified receiver and SR inspection retain custody; no publication |
| New location written before seal | Partial destination remains unsealed; custody retained, no execution |
| Publication before inspection ends | Published row remains inside owned/inspection-held receiver range; no execution |

Another interruption is a partial outer frame. Some payload words arrive,
but hashing, verification, publication and execution must remain absent while
custody is held. This is a bounded in-flight observation, not a claim of timeout,
terminal cancellation or restart recovery.

The hashing case closes the complete frame, observes the real RAM hasher busy,
and asserts the existing external ingress-recovery input used by the BREAK
path. Native SYSTEM must take its actual delivery-error HARDFAULT. The receiver
must remain owned and failed, with no verification, publication or execution.
This does not force an internal failure flag or claim physical BREAK detection.

After an injected HARDFAULT, an additional bounded observation checks that
allocator, destination and payload writes do not continue. None of these cases
claims transactional rollback, automatic release, implicit repair or successful
continuation of the faulted operation.

## Evidence boundary

The startup assumption is explicit preloaded, verified RAM. The earlier
one-cycle production wire-admission proof is separate; this suite does not
claim repeated wire image installation, physical UART timing or board evidence.

Unknown USER histories, general heaps/queues, shared ownership, watchdog
recovery and automatic resumption of an original missing-target CALL remain
outside this closed-image proof. No new device ABI, ISA rule or recovery
strategy is introduced.

The original default retirement and one-cycle replacement images and emitted
retirement programs remain byte-identical. The large generated fixture is sent
to the existing compiler through stdin to avoid operating-system argument-size
limits; this changes no compilation or machine semantics. The lifecycle suite
is included in the existing Genesis Lazy Load validation and release command.
