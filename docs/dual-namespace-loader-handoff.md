# Bounded dual-Namespace loader handoff

## Result and scope

**The offline native handoff passed. No FPGA change or board command was made.**

This is the user-approved, one-payload software-only proof, not the full saved
Alice/Mallory application or an approved physical-install candidate. It keeps
the existing single receiver context; the peer never operates receiver MMIO.
The earlier direct-peer receiver denial remains valid, but does not prevent
this mediated arrangement.

The test preloads a private 128 KiB image and feeds a real framed Lazy packet
through the model's byte ingress. It uses the production core, RAM, receiver,
protected origin checks and Namespace switching. It does not prove a full
framed image upload, physical UART timing, an installed FPGA revision, or
execution on the board.

## Native sequence

1. Both target entries begin unprepared. The dedicated payload reservation and
   handoff mailbox contain zero bytes; there is no preloaded executable copy.
2. The primary SYSTEM arms the existing receiver for the exact fixed payload.
3. The receiver receives and hashes actual RAM bytes.
4. The primary SecurityRegulator checks the exact evidence and localizes two
   C-list words for the frozen peer binding. It ends inspection **without
   publishing a primary target**.
5. The primary SYSTEM releases custody, checks release success, writes the
   handoff fields, and commits the mailbox marker last.
6. Native `SWITCHM` resumes the peer SYSTEM continuation.
7. The peer SecurityRegulator checks every handoff field, compares every
   localized payload word through its read-only alias, and checks the expected
   unprepared entries in its own Namespace. It publishes its own entry using
   the existing seal-last publication helper.
8. The peer calls the received LUMP. Native retirement evidence places all
   four body instructions in the peer Namespace. The result is **DR2=78** and
   **DR1=0**.
9. Native `SWITCHM` resumes the suspended primary continuation.

The valid native progress markers are `31, 41, 32`: primary handoff committed,
peer execution checked, primary resumed. These are observed RAM writes by the
native program, not host-generated output messages.

## Authority and ownership

- Receiver authority remains bound to the primary Namespace and its exact
  admitted SYSTEM/SecurityRegulator code views.
- The primary SYSTEM has a mailbox **W** capability; the peer SecurityRegulator
  has a mailbox **R** capability.
- The primary SecurityRegulator's ordinary Namespace-data capability is
  reduced to **R**. It does not publish either Namespace target.
- The peer SecurityRegulator retains **RW** for its own Namespace data and
  only **R** for the exact payload reservation.
- Neither SYSTEM gets an M-control capability. M-control stays SR-private.
- The primary receives no general data-write grant to the peer Namespace
  table. Only the peer SecurityRegulator changes its target descriptor.
- The reservation is dedicated and never reused in this one-shot fixture.
  This is not an allocator or a proof of safe subsequent reuse.
- No application actor, worker or saved Thread is given mailbox authority.

These statements describe the explicitly constructed fixture and tested
ordinary accesses. The qualified SecurityRegulators remain trusted code;
this is not a proof against a malicious M-authorized regulator.

## Verification

Nine focused checks passed:

```sh
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_dual_namespace_loader_handoff.py -q
```

The four native scenarios are:

| Scenario | Required result |
| --- | --- |
| Valid payload and handoff | Verify, release, peer-local publication, execute with result 78/status 0, resume primary |
| Corrupted payload | Primary takes the authored hard-fault path; no verification, release, mailbox or peer publication |
| Mismatched-session receipt | Peer takes the authored hard-fault path before publication or execution |
| Peer SR attempts mailbox write | Ordinary R-only access faults with `PERM_W`; mailbox remains primary-written |

The native model reports the compiler's explicit `HARDFAULT` marker as
`INVALID_OP`; the tests also check the actual marker instruction and Namespace,
rather than accepting any unrelated fault as a successful negative test.

The observer checks:

- Verification precedes inspection completion and custody release.
- Release precedes every mailbox write and every peer descriptor change.
- The mailbox commit marker is written last.
- Peer publication occurs under the peer SR and before target retirement.
- The primary target entry never becomes a resident binding.
- The target retires only in the peer, with checked result/status.
- There is one configured receiver context and no peer receiver access.

## Reproduce and inspect

Choose a fresh output directory; evidence is never overwritten:

```sh
python3 scripts/prepare_dual_namespace_handoff.py \
  --output generated-artifacts/dual-handoff-new-review
```

Use `--case corrupt_payload`, `--case stale_receipt`, or
`--case peer_mailbox_write` for the corresponding negative fixture. A negative
native run exits 2 and retains its denial evidence. The test suite asserts
those denials as expected outcomes.

The reviewed evidence is in:

`generated-artifacts/dual-namespace-loader-handoff-reviewed-2026-12-04/`

Each case contains:

- `image.bin`: exact little-endian RAM image, **not approved for installation**.
- `payload.le.bin`: exact little-endian transfer payload, not a canonical
  saved-library `.lump` file.
- `delivery.drx1` and `framed-input.bin`: exact model byte inputs.
- Native source companions and `candidate.json`.
- `native-result.json`: observed ordering, writes, retirement and result.

The combined review includes `verification-summary.json` and
`model-source-hashes.json`. These identify working-tree model evidence, not
the provenance of an installed bitstream.

## Deliberate limits

The epoch, session, ticket, mailbox layout and peer binding are fixed for this
private fixture. The mismatched-session test is not comprehensive replay or
restart qualification.

No automatic library fetch, dynamic allocation, repeated handoff, reclamation,
worker initialization, full saved-design adoption, physical observation or
physical installation is included. Saved designs and previous physical trial
evidence are untouched.

The next physical-trial preparation needs native observable output and full
framed image-admission checking for its exact bytes. It remains software-only;
actual RAM reload and START still require separate approval.
