---
name: Dual-Namespace receiver qualification
description: Separates native Namespace switching from admission to the Lazy receiver.
---

Qualify reciprocal Namespace continuations and per-Namespace Lazy receiver
authority separately. Passing one does not license the other.

**Why:** Native execution entered and resumed both SYSTEM continuations, yet
the peer SecurityRegulator's actual receiver setup write was denied because
its execution did not match an admitted receiver origin. Two Namespace tables
or a multiple-context component in source are not proof that the installed
reload profile provisions both recipient records.

**How to apply:** Observe the exact protected receiver request, executing
Namespace/service and recognized origin. Keep model evidence separate from
the installed bitstream and physical acceptance. Do not widen identity
matching, impersonate the primary Namespace, or grant broad peer-memory
access to bypass a missing admission. Follow the image-only/no-FPGA-change
scope in [the current goal](current-image-test-goal.md).

Do not turn a direct peer receiver denial into a claim that every
dual-Namespace Lazy-loading arrangement requires FPGA changes.

**Why:** Receiver-origin qualification and the destination of received bytes
are distinct boundaries. Independent allocation ranges already have separate
ownership requirements; the receiver's identity is not the identity of every
eventual executable consumer.

**How to apply:** Review primary-owned reception followed by a protected
software handoff separately. Such a broker is not qualified merely because
the receiver accepts a physical range: require explicit reservation,
inspection completion, custody release, a protected handoff and peer-local
publication. Do not silently adopt that design or treat it as physical proof.

The owner approved a bounded **offline, fixed-target handoff**: primary
SYSTEM receives/releases and writes a restricted mailbox; primary SR
verifies/localizes; peer SR checks the handoff and publishes only its own
Namespace entry. It does not approve operational adoption or physical work.

**Why:** The owner chose a software-only loader-handoff proof rather than a
switching-only demonstration or an FPGA change.

**How to apply:** Keep the ordinary primary SR Namespace grant read-only
when it does not publish. Preserve primary-SYSTEM mailbox W, peer-SR mailbox
R, a read-only peer payload alias, release-before-handoff and explicit
one-shot reservation ownership. Extending this to dynamic/repeated loading,
the saved application or a physical trial needs its corresponding review;
prototype approval is not that permission.

Use a valid ordinary fresh continuation when testing Boot-to-SYSTEM CHANGE;
do not substitute a Boot-only root-return sentinel or inject an already
running context.

**Why:** Special boot/handoff entry and ordinary CHANGE accept different
continuation states. A malformed private fixture can produce a context fault
before reaching the mechanism being investigated.

**How to apply:** Qualify the real startup transfer first. Do not report an
invalid fixture's first fault as an FPGA incompatibility.

Qualify each diagnostic's starting conditions separately when moving from
explicit delivery to demand loading. A delivery destination and an object that
can legally trigger an unavailable CALL are not interchangeable preconditions.

**Why:** Reusing the empty destination of a successful direct-delivery test
caused a structural fault before the unavailable-CALL handoff was reached.
Correcting the disposable software fixture allowed the offline native request/wait/
worker/resume check to pass without changing RTL.

**How to apply:** Establish startup admission and valid nonresident object
representation before interpreting an offline failure as an installed-hardware
limitation. Keep model evidence separate from the later physical test.

Demand-loading acceptance must separately observe transport receipt, native
publication/custody release, and the original suspended CALL completing.

**Why:** A physical free-running trial emitted the missing-CALL request and
worker progress and received a matching RAM-verified acknowledgement, but the
bounded observer did not obtain release or resumed-CALL records. The same
software had passed the preloaded native model. Neither model success nor
transport acknowledgement closed the physical completion boundary.

**How to apply:** Preserve exact image/session/epoch evidence and report missing
completion as unqualified, not successful. Missing UART records alone do not
establish whether the cause is native execution or output delivery. Investigate
that distinction without automatic retries, resets or FPGA changes.

Prove the UART observation stream is contiguous and has reached the relevant
execution period before treating absent completion records as a native failure.

**Why:** The physical observer received a damaged stream covering only a short
span of bridge-source time despite a much longer observation window. Offline
reproduction showed that successful console HTTP submissions could discard
text, while tiny-fragment posting could leave later output queued.

**How to apply:** Separate acquisition timestamps from server arrival and board
execution. Check truncation, queue coverage and record continuity first; do not
extend waits or infer that the CPU stopped solely from missing live-log records.
