# Free-running missing-CALL diagnostic

## Scope and current boundary

This is a separate disposable **software image** for the existing Genesis FPGA.
It does not replace the successful dual-Namespace diagnostic, saved designs,
RTL, bitstream or configuration flash. Preparing or checking it sends no board
commands.

The target is fixed and reviewed in advance. A successful run would qualify a
native missing CALL, delayed external delivery, continued work by another USER,
and repeated calls after installation. It would **not** establish generic library
lookup, multiple outstanding loads, retirement/GC, independent peer receivers,
or an unlimited-duration reliability claim.

## Native sequence

1. Boot changes into SYSTEM. SYSTEM activates the requester USER.
2. USER executes an ordinary CALL through its retained E-GT. The absent target
   retains a structurally valid allocation header with `cw=0`; an all-zero
   malformed header is not an unavailable-body test.
3. The existing internal LLR handoff suspends that uncommitted CALL and restores
   SYSTEM. SYSTEM checks the incoming target slot and requester Thread GT before
   emitting `FR1|<run>|REQUEST|slot=5`.
4. SYSTEM arms its fixed native receiver and emits `ARMED`. While reception is
   pending, it alternates receiver inspection with a second USER. That worker
   increments its counter and emits `WORKER` on every turn. SYSTEM does not
   reactivate the suspended requester to poll for availability.
5. After at least three observed waiting-worker turns, an explicitly authorized
   observer submits the retained packet once through the existing IDE delivery
   endpoint. The native service—not the observer—validates, publishes and
   releases reception custody.
6. SYSTEM emits `RELEASED` and reactivates the original requester. Its CALL must
   execute the target and return result 78/status 0. USER increments its counter
   and emits `CALL_RETURNED`. SYSTEM then continues alternating both USERs.

The native wait has no elapsed-time resume/fault rule. Bounds belong to the
observer, not the suspended USER.

## Offline preparation

Use a new output directory and unique 16-digit lowercase hexadecimal run tag:

```sh
python3 scripts/prepare_free_running_lazy.py \
  --output generated-artifacts/free-running-lazy-candidate \
  --run-tag 0102030405060708
```

The output contains native source, exact image/payload/packet bytes, an identity
receipt, and `free-running-lazy-image.json` for the existing IDE Install Image
control. No target/session identity or approval is embedded in the portable
bundle.

Cheap preparation and observer checks:

```sh
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_free_running_lazy_candidate.py \
  tests/hardware/test_free_running_lazy_observer.py -q
```

The native compatibility probe is:

```sh
python3 scripts/free_running_lazy_probe.py \
  --output generated-artifacts/free-running-lazy-probe.json
```

This probe explicitly preloads a private RTL model. It is **not** a physical
board result or a fresh full-image serial-upload proof. It observes real native
instruction execution and memory writes; it never patches live model memory to
perform publication, allocation, resumption or progress.

## Physical test boundary

Do not run the physical observer or install the candidate without operator
approval for the corresponding operations. RAM replacement ends the previous
runtime. Install must reach matching READY before a separately approved START.
The FPGA bitstream remains unchanged.

Start the observer **after READY and before START**, with the exact candidate
and portable bundle. It captures the event cursor and admitted image, epoch and
board/session automatically. Default operation is observe-only.

Only after approval of one payload delivery may `--deliver-once` be used:

```sh
python3 scripts/watch_free_running_lazy.py \
  --ide https://lab.cloomc.org \
  --device-uid 058ad4112e1085c \
  --candidate generated-artifacts/free-running-lazy-candidate/candidate.json \
  --bundle generated-artifacts/free-running-lazy-candidate/free-running-lazy-image.json \
  --evidence generated-artifacts/free-running-lazy-physical-observation.json \
  --deliver-once
```

The observer has no install, START, reset, flash or retry operation. It persists
the delivery attempt before POSTing and refuses to reuse an existing evidence
file. A timeout, lost event history or changed board/session stops observation;
it never retries an uncertain delivery.

Physical acceptance requires:

- A fresh matching request followed by ARMED.
- At least three worker turns before delivery, with no premature requester return.
- One matching RAM-verified delivery acknowledgement for the selected image,
  packet, board/session and epoch.
- RELEASED, then at least three checked requester returns and three subsequent
  worker turns.

Keep native UART-reported physical evidence distinct from the richer internal
instruction/counter observations available only in the offline model.
