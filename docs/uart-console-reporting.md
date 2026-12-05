# Bounded UART console reporting

This is a host/IDE reporting change, not FPGA firmware, image installation,
native completion evidence or authorization to operate a board.

## Data contract

- Console text is a stream. Preserve whitespace, line endings and every accepted
  character; do not silently truncate long messages.
- Each console POST accepts at most **16,384 characters**. Oversize messages
  receive HTTP 413 without changing event history; malformed text, context or
  timestamps receive HTTP 400.
- A successful response includes `ok: true` and `accepted_chars`, including zero
  for an empty message. Character counts are not UTF-8 byte counts.
- The server appends the entire accepted batch under one event-queue lock,
  splitting it into existing 400-character UI events. Sequence numbers remain
  ordered relative to other server events. Existing finite history retention
  still applies; consumers must continue checking cursor overflow.
- Optional board/session metadata is retained. This is attribution metadata,
  not a new authentication or hardware-identity proof.

## Bridge behavior

Host bridge version **33** splits oversized application drains into bounded
queued pieces. When HTTPS is available, it coalesces adjacent pending console
pieces up to the same limit. It does not wait for additional output or use a
timer to resume a native program.

Batching stops at any non-console job or changed metadata, including board or
session identity. It preserves the first source timestamp and records the last
as `source_end_ts`. Those timestamps describe host acquisition, not FPGA
instruction time or server arrival.

Queue capacity is unchanged. Fault delivery retains its reserved queue and
priority. The UART reader never waits for HTTPS. Merged queue jobs remain
unfinished until their batch completes, so shutdown/test accounting cannot
mistake removed queue entries for delivered output.

The bridge only confirms a console delivery when the matching IDE acknowledges
the complete character count. Missing, short, malformed or failed receipts are
reported as incomplete history. There is no automatic console retransmission
and no board retry. An uncertain HTTP outcome does not prove that the server
received nothing.

## Compatibility and rollout

These changes must be reviewed and published separately from offline tests.
Apply the matching IDE endpoint before using the updated Windows bridge.
An older IDE may respond successfully without a complete-character receipt;
the new bridge treats that as unconfirmed, not lossless delivery.

Updating files does not update an already running bridge or published IDE.
Do not restart either, install RAM images or repeat a physical trial without
the corresponding approval.

## Offline verification

The focused regression tests use the actual console handler in an isolated
Flask app and replace HTTPS with in-process calls. They do not import the live
backend, open serial ports, contact an IDE or operate a board:

```sh
python3 -m pytest -p no:cacheprovider \
  tests/server/test_genesis_uart_console_fragments.py \
  tests/hardware/test_genesis_console_batching.py -q
```

Coverage includes the previously truncated release/return suffix, long and
Unicode messages, tiny-fragment bursts, ordering/context barriers, bounded
queues, fault priority, complete receipt validation and uncertain HTTP
responses. Synthetic native records validate reporting only; the physical
Lazy CALL test remains unqualified until separately observed.
