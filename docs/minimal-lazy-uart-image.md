# Compact Lazy Load replacement UART diagnostic

## Historical candidate boundary

This guide describes the current MLU2 replacement, not the earlier MLU1
preparation. The MLU1 image installed in the earlier physical-test task reached
READY at epoch 3; it must not be confused with later MLU2 epoch-6 records.
See `minimal-lazy-image-physical-test.md` for the chronological evidence and
the owner's accepted assessment scope.

SHA values identify artifacts automatically, not an additional operator
confirmation. Install and START derive image identity internally; callers may
omit their duplicate `artifact_sha256` field. An explicitly supplied conflicting
value is rejected. Image/packet correlation and transfer integrity remain in
force, and LOAD/START approval remains separate.

This is a separate disposable **software-only replacement**, authorized after
the previously prepared source became unavailable. It is not that earlier
implementation and must never be identified by the earlier image checksum.
No FPGA change, deployment, live-host request or board command is part of
preparing or testing it.

The original compact image, target program and delivery packet remain intact.
The peer Namespace is idle; this is not an Alice/Mallory or cross-Namespace test.

## Build offline

Choose a fresh lowercase 16-character hexadecimal run tag and a new output
directory. For the deterministic test fixture:

```sh
python3 scripts/prepare_minimal_lazy_uart.py \
  --run-tag 04119a7b2c3d4e5f \
  --output generated-artifacts/minimal-lazy-uart-replacement-fixture
```

This writes the full image, fixed target payload, DRX1 packet, exact controller,
SR, target and peer sources, source hashes, and candidate metadata. Existing
output directories (including symlinks) are refused. Generated bundles stay out
of Git and out of saved LUMP storage. The committed source regenerates them.

Use a new tag for a physical attempt rather than copying the fixture tag. A
different tag changes the controller source and image digest. The payload and
delivery packet do not change. The image digest cannot be embedded in its own
source without creating a circular dependency; bind that digest externally.

### Deterministic fixture identities

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Original default image | 131072 | `89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0` |
| Replacement image | 131072 | `4ffdd2cf3c111ae3ae99e77c35342cf7ae1f0532d1f3a8bd5a54728805a9266e` |
| Unchanged target | 256 | `dd65ee553e2a648a1c09a313f28e7e421827b76d76b67f1e772e6c7d3c3c696b` |
| Unchanged DRX1 packet | 304 | `56c1758e65e6321bb9dce5a366adbfa08f45ef02d7c8adcc64f3a35743e9389c` |

The replacement reserves 32128 bytes for live allocations within the same
128 KiB full-reload envelope. Its target reservation is 256 bytes and remains
empty before Lazy reception. The original image remains 17792 live bytes.

## Native milestones

The controller emits exact ASCII records through the existing application UART
TX/STATUS registers. Existing Genesis serial framing wraps each application
byte; decode that framing before feeding console text to the milestone parser.
Do not interpret installer replies as application text.

Each record has exactly this shape, with no extra spaces or carriage return:

```text
MLU2|<run-tag>|<24-lowercase-hex-Namespace>|5:9:4:1|<target-sha256>|<stage>\n
```

Here `\n` means one actual newline. The assignment fields are target slot 5,
receiver session 9, request 4 and ticket 1. The Namespace identity is
`00e000ff0000000002070000` for this fixed diagnostic. These fields describe the
native fixed assignment; they are not an authorization mechanism.

The four stages must appear once, in this order:

1. **ARMED** — native controller received successful setup acknowledgement.
   Only a complete matching record permits the observer to report arming.
2. **RECEIPT** — native controller observed verified reception without the
   receiver's error bit. This is before SR publication, not execution proof.
3. **RELEASED** — SR publication and inspection completion succeeded, and the
   controller's explicit custody-release self-call returned success.
4. **DONE** — target CALL returned DR1=0 and DR2=77; the controller set DR15=99.
   Logging does not modify those values. Native tests additionally check
   retained values after all DONE output.

Each byte polls STATUS first. Logging uses only DR13/DR14 as data scratch and
CR10 loaded from the controller's existing RW MMIO capability, C-list row 4.
It adds no permissions or M-control grant. No logging code uses DR15 as scratch.
The STATUS comparison uses `MCMP DR13, DR0`: immediate `MCMP` lowering uses
DR15 implicitly even when the source does not name it.

## Parse captured events offline

`shared.minimal_lazy_uart.MilestoneParser` requires:

- the exact reviewed run tag and Namespace;
- an immutable `StreamContext` with independently selected device UID,
  bridge session, image SHA-256 and actual admitted epoch;
- the existing increasing server event sequence number on each fragment.

For example, with values taken from retained, independently checked evidence:

```python
from shared.minimal_lazy_uart import MilestoneParser, StreamContext

context = StreamContext(
    device_uid=selected_device,
    bridge_session=selected_session,
    image_sha256=reviewed_image_digest,
    epoch=actual_admitted_epoch,
)
parser = MilestoneParser(reviewed_run_tag, reviewed_namespace, context)
for event in captured_console_events:
    parser.feed(event["console"], context=event_context, sequence=event["seq"])
parser.finish()  # Raises unless all four records ended completely.
```

`event_context` must come from the independently retained context of that
capture, not be inferred from its application text or blindly relabeled after
a reconnect. This parser does not fetch events, authenticate a device, validate
host receipts or issue commands. A caller is responsible for those independent
checks before presenting parsed text as evidence.

Partial lines are buffered within a 160-character bound and confer no new
milestone until their exact newline. Each input fragment is bounded at 400
characters, matching the existing host limit. Malformed, stale, duplicate,
out-of-order, context-changing or post-DONE data latches failure. No automatic
resynchronization or retry is performed. End-of-stream before complete DONE
fails. Event sequences must increase; trace events may occupy gaps.

The console handler ignores only empty text. Space-only, tab-only, and
newline-only fragments remain byte-for-byte unchanged in its ordered event
queue. Existing authorization, 400-character per-event limit, shared sequence
and retention limit are unchanged.

The historical live failure is reproduced by a focused regression that submits
labelled BEGIN text, one standalone space, one standalone newline and labelled
END text. All four events must retain exact text, timestamps and sequence order.
No fragment trimming or artificial newline reconstruction is used.

## Offline verification

```sh
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_minimal_lazy_uart.py \
  tests/server/test_genesis_uart_console_fragments.py \
  hardware/test_genesis_uart.py hardware/test_genesis_uart_native.py -q -s
git diff --check
```

The replacement tests include a preloaded native run and full framed image
upload, actual-RAM verification, READY, separate START, Lazy reception,
publication, target execution and return through the unchanged production-top
model. They withhold the target until complete ARMED, withhold the final Lazy
frame byte to check no early publication, and require complete ordered output
plus retained DR15=99 after DONE. Production-top byte acceleration replaces UART
bit timing only; existing modeled UART wire tests separately cover timing,
serialization, contention and capability denials.

The console regression tests execute the actual handler extracted via AST into
an isolated Flask application. They do not import the live server or initialize
its database, scheduler, bridge, or network services.

### Local results recorded on 2026-12-04

- All **51 focused checks passed**.
- **3 original-image regression checks passed**, including its preloaded native
  execution path; its separate full-wire case was not rerun in that command.
- After strengthening the observer to require RETURN retirement specifically
  inside the target, both replacement native cases passed again, including
  full framed production-top upload.
- `git diff --check` passed.

These are local model and isolated-handler results, not a physical run.

## Later physical handoff — not performed here

Keep the historical physical report and receipts. This new candidate has not
been installed, started, delivered to or tested on the physical board.

1. Merge the source and console preservation fix. Publishing the host is a
   separate action, not implied by passing local tests.
2. Independently verify the selected host preserves UART fragments.
3. Generate a fresh-tag candidate, review its exact bytes and hashes, and
   select the intended device and live bridge session.
4. Obtain fresh explicit approval to replace volatile RAM, then require the
   exact correlated READY receipt.
5. Obtain separate START approval for that image and actual epoch.
6. Observe complete matching ARMED in that exact capture context before any
   separately authorized Lazy delivery.
7. Require matching transport receipts and complete RECEIPT, RELEASED and DONE,
   plus independent native execution/return evidence. A RAM receipt alone is
   not success.

Follow the existing [physical handoff guide](minimal-lazy-image-physical-test.md)
for host correlation boundaries; it is retained as earlier evidence and does
not become a new physical result by reference.

## Bridge acknowledgement reporting

Bridge version 31 checks the HTTP status, explicit `ok: true` and
`accepted: true`, and the exact command ID in the host acknowledgement response.
A successful HTTP connection alone is not acceptance.

Rejected, malformed or indeterminate responses produce a
`HOST ACK UNCONFIRMED` message in the bridge terminal. Its bounded diagnostic
contains the command ID, action, epoch, artifact digests, HTTP status when
available, and presence/match checks for the submitted Genesis proof fields.
Only fixed known host rejection reasons are included. Raw response text,
credentials, URLs and binary payloads are not printed.

The bridge does not retry the physical operation or the acknowledgement, and
does not replace a rejected or indeterminate receipt with a fabricated board
failure. The host's strict evidence checks and pending state remain unchanged.
The downloadable standalone bridge embeds the same acknowledgement module.

This reporting correction does not recover a previously rejected receipt or
identify a historical mismatching field whose value was not retained. Updating
or restarting a physical bridge, publishing the host, clearing pending state
and repeating a physical trial remain separate operations, not part of these
code-only checks.

Focused offline verification (real bridge handler and isolated host routes):

```sh
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_genesis_ack_reporting.py \
  tests/server/test_genesis_lazy_handoff.py \
  tests/hardware/test_wukong_bridge_command_ack.py \
  tests/hardware/test_open_bridge_connections.py \
  hardware/test_genesis_image_commands.py -q
```
