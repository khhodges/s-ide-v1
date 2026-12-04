# First compact Lazy Load diagnostic image

## Scope

The owner selected **Minimal Lazy test**, rather than making the full
Alice/Mallory worker startup a prerequisite. This candidate is newly compiled
disposable test software. It does not replace or claim to execute the saved
Boot.Services/AliceMallory application pair reviewed in
[the saved-input review](first-compact-image-input-review.md).

The FPGA is unchanged. No board query, serial connection, physical reload,
START, saved-design write, saved-LUMP publication, RTL change, synthesis or
bitstream programming is performed by preparation.

## Candidate design

- Complete 128 KiB, little-endian Namespace Header V2 image for the existing
  `genesis-framed-v1` reload operation. The full transfer size is fixed by that
  existing contract; “compact” describes resident software placement, not a
  different wire length.
- Two disjoint 64 KiB Namespace allocations, chosen as **software image values**,
  not hardware-fixed partitions. Each has its own header, 64-slot tail table,
  starter Thread and reciprocal peer reference.
- One active primary Namespace. Its test controller (`test.System`) and native
  SecurityRegulator are the only active resident executable components.
- The peer has a separate small idle `test.System` body and starter; it is not
  entered during this test. There is no cross-Namespace scheduling claim.
- SYSTEM.Thread from the saved design is not activated or modified.
- The primary controller's former M-control GT is NULL. Only SecurityRegulator
  receives the M-control capability; the controller loads ordinary target E
  authority only after publication and explicit custody release.
- One fixed initially absent target, `test.Installed`, with a 256-byte reserved
  allocation. Its exact separately supplied payload returns result 77 and
  success status 0. Original controller execution then records completion 99.

Both Namespace and executable identity conventions here follow the existing
V2 Genesis runtime, not the separate ascending designer serialization. The
minimal candidate is not a byte conversion or silent rebinding of the saved
pair.

## Memory

| Category | Bytes |
| --- | ---: |
| Live allocations, both Namespaces | 17,792 |
| Initially absent target reservation | 256 |
| Unallocated physical bytes | 113,024 |
| Complete reload envelope | 131,072 |

The live total includes headers, tables, both Threads and the idle peer body,
not only instruction words. Device windows consume no RAM allocation.

The builder packs primary resident bodies consecutively after its header and
Thread. Every allocation and the absent target reservation is checked for
overlap before image output. The exact map accompanies the candidate.

## Native sequence and limits

1. Install the complete image; execution remains held during verification.
2. Observe READY and the root/entry/SYSTEM/SR metadata binding; START remains a
   separate command.
3. Native controller software arms the direct receiver using its fixed target
   identity, length, digest and reservation.
4. The host sends the exact DRX1 payload through framed Lazy delivery. The host
   chooses **when to deliver bytes**, not the destination authority or admission.
5. Native SecurityRegulator checks the fixed assignment and actual receipt,
   localizes the target C-list and publishes its descriptor while inspection
   custody is held.
6. Native controller software releases custody, LOADs ordinary target E
   authority and CALLs the target.
7. The target executes and RETURNs. The original controller verifies status
   and result, then reaches the completion marker.

This is **direct-delivery Lazy installation and subsequent native CALL/RETURN**.
It is not automatic library fetching or resumption of an original faulting
unresolved CALL. Those must not be inferred from a transport ACK or this test's
completion marker. The SR software is the existing bounded fixed-profile trial
adapted at source level, not a general SecurityRegulator release.

## Preparation

From the workspace root:

```sh
python3 scripts/prepare_minimal_lazy_image.py \
  --output generated-artifacts/minimal-lazy-image-new
```

Outputs:

- `image.bin`: exact complete little-endian reload image.
- `test.Installed.le.bin`: exact pre-localization payload, **not a big-endian
  library `.lump` file**.
- `test.Installed.drx1`: fixed-assignment delivery packet. This is not an outer
  serial command; framing must use the current installed image epoch.
- `candidate.json`: hashes, Genesis metadata, target identity, regions,
  allocation totals, source hashes and scope exclusions.
- Exact newly authored source companions for the diagnostic.

The builder refuses an existing output directory. Source adaptations use
checked native source transformations before compilation, never patched ISA
words. All generated assets remain outside Git and deployment payloads.

## Verification

```sh
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_minimal_lazy_image.py -q -s
python3 -m pytest -p no:cacheprovider \
  tests/server/test_freeze_compact_image_inputs.py \
  tests/server/test_minimal_lazy_review.py -q
```

The native test has two distinct paths:

- **Preloaded diagnostic:** real role/metadata binding and native execution,
  with an explicitly declared preloaded-RAM verification precondition.
- **Full framed production-top path:** actual image bytes pass through the
  unchanged production receiver, RAM hashing, READY and separate START before
  the native Lazy sequence. UART byte timing is accelerated in simulation;
  physical serial timing and the installed board bitstream are not verified.

The tests withhold the final delivery byte and require no publication or target
execution; require native SR publication with drained inspection custody; forbid
target execution until custody is released; then require target retirement,
successful return and original controller completion.

The accelerated framed test waits for actual role-metadata validity and the
existing serial reply drain before START. It does not force those signals.

### Delivered candidate, 2026-12-04

Image SHA-256:
`89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0`

Payload SHA-256:
`dd65ee553e2a648a1c09a313f28e7e421827b76d76b67f1e772e6c7d3c3c696b`

Local results: **24 tests passed** across the focused checks above: 20 capture/
review checks, three structural/bundle/preloaded-native checks, and one complete
framed production-top test. The completed wire run observed READY with execution
held, separate START, native receiver arming, SR publication, custody release,
target execution, successful return and original controller completion.

The first accelerated wire-test attempt sent START before the independent role
metadata/reply handoff finished and was rejected. The test was corrected to wait
for actual metadata validity and drain the existing reply, matching the original
production-top test's sequencing; **no hardware or generated image bytes changed
to obtain the passing result**. Physical timing is still unverified.

The self-contained delivered HTML review embeds downloads of the exact image,
payload, DRX1 packet, candidate metadata and verification record. Builder output
is labelled unverified until its separate verification record is supplied;
installation/activation flags remain false because no physical action was
authorized.

### Project-wide completion checks

The first completion attempt was blocked despite passing focused image checks.
The configured project-wide checks reported:

- `tests/server/test_primary_publish_config.py`: the root deployment build
  omits the development-image production build required by the test (one failed,
  five passed).
- `scripts/test_method_dispatch_release.py` plus
  `scripts/test_wukong_build_provenance.py`: one check could not execute its
  generated Verilog because `iverilog` is absent (one failed, 29 passed).

These issues were verified to predate the image changes. The owner subsequently
authorized the bounded prerequisite repairs: add the missing development-image
production build to the existing VM publishing command and install `iverilog`
as a persistent system test dependency.

After repair, all six publishing-configuration tests and all 30 method-dispatch/
build-provenance tests passed. The added development-image production build also
completed successfully. No tests were weakened or skipped. The existing VM
target and run command were preserved; the publishing build change takes effect
only on a future publish. No publish, board operation or FPGA change occurred.
The exact diagnostic image and payload bytes remain unchanged.

## Physical reload checklist — separate authorization required

1. Review the candidate and authorize replacement of volatile RAM on the exact
   selected board. This discards its current software image and execution state;
   it does not reflash its FPGA.
2. Use the Genesis install operation with the exact image/hash, root base 0,
   SYSTEM slot 7 and SR slot 4. Do not use the older single-Namespace Load path.
   Require correlated READY for that board/session.
3. Separately authorize START of that exact READY image.
4. Once native reception is armed, deliver the provided DRX1 packet through the
   matching bridge's Genesis Lazy executor, using the current image epoch.
   Never assume the simulation's epoch 1 is the board's epoch.
5. Require actual native payload execution and successful controller completion,
   not merely the delivery acknowledgement. Preserve and report any first fault.

Relevant existing host operations are the Genesis install/start server routes
and the matching bridge's `hardware.genesis_upload.execute` Lazy action. The
new code-only handoff contract and its operator-attestation boundary are in
[the physical delivery guide](minimal-lazy-image-physical-test.md). The
candidate does not add a new browser control or claim that the old designer's
Load control selects this route. Physical use still requires separate
authorization and review.
