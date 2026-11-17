# Fixed-profile native installation proof

## Approved scope

The owner approved one build-frozen profile before a general native binding-plan
parser. This is an isolated synthetic image, not Boot.Services, a saved LUMP
replacement, or a production installer.

The profile pins the exact compilation of `test.Installed`, its incoming-byte
SHA-256, destination Namespace identity, slot, allocation, version, transfer
identity, and the two declared C-list rows. The generator refuses other payload
words. The compiler remains unchanged.

This deliberately avoids a runtime host identity map or caller-provided GT plan.
The profile checks and GT constants execute as native CLOOMC instructions.
It is **not** evidence that arbitrary portable declarations or revision locks
can now be parsed and linked natively.

## Executed sequence

1. Reset and boot an admitted synthetic Namespace/Thread image.
2. CALL the configured SYSTEM abstraction through its E capability.
3. SYSTEM constructs and holds the target Outform in CR1, using the existing
   approved M-controlled Thread tuple path; it clears the scratch word afterward.
4. SYSTEM writes the receiver setup registers from its compiled pending profile.
   The hardware derives the Namespace and full Thread owner from protected CPU
   context. Neither ownership nor the destination comes from incoming bytes.
5. Feed a DRX1 byte stream through the real byte-stream receiver. Its payload is
   the unmodified compiled LUMP words serialized little-endian. The expected
   digest covers those payload bytes, not the transport header or a differently
   encoded saved file.
6. The receiver writes the final reservation and hashes actual RAM.
7. CALL SR's trial `InstallFixedProfile` method. It checks receiver evidence
   against native constants, including both expected/measured digests, and checks
   the two pre-provisioned Namespace name entries.
8. Begin inspection and write exactly two C-list words through the dedicated
   bounded SR localization path:
   - SELF: Inform E, slot 5, version 7.
   - `test.LazyPeer`: Outform E, slot 6, version 0.
9. Wait for each physical write's completion. Publish the destination descriptor
   through the existing seal-last publisher while inspection remains held.
10. End inspection, preserving the caller's original Outform in CR1.
11. CALL native `MakeInformM`, then CALL the resulting Inform. The installed
    method returns DR1=0 and DR2=77.
12. CALL SYSTEM's release entry and relinquish receiver custody. This does not
    free the installed physical allocation.

The peer is never loaded. Its identity-bearing Namespace entry stays unchanged
and the linked C-list contains the exact Outform. This proves linking is not an
eager recursive load.

## Important ABI findings

RETURN's keep mask must explicitly preserve CR1 across the installer. The
trial uses CR3 for evidence, not CR1, and returns with the CR1 keep bit set.
There is no second output GT or hidden host restoration of the original.

RETURN restores an XR execution view. The receiver origin gate intentionally
does not equate that view with the admitted E-call-derived X view. SYSTEM
therefore uses a normal E CALL into its release entry after returning from the
installed method. No gate was weakened and no RETURN/ISA semantics were changed.

Normal native binding/execute paths may populate W3's non-authoritative cache
and rewrite an unchanged W1. The tests distinguish those from changes to the
published location/authority/seal.

## Candidate interfaces added

- Inspection aperture: 64 bytes, with word 7 = localization word offset and
  word 8 = data. Opcode 3 requests one full-word write.
- Every write command requires fresh session/request/ticket plus offset/data.
- The controller requires matching transfer, verified receipt, held inspection,
  drained memory and an offset inside the **payload**, not allocation padding.
- The arbiter latches address/data and reports success only after memory
  completion. Competing writers remain excluded.
- SYSTEM setup aperture: 128 bytes. Words 1–17 stage slot, session low/high,
  request, ticket low/high, base, allocation words, payload words, and eight
  SHA-256 words, most-significant first. Word 0 accepts opcode 1 (arm) or
  2 (release), and reads the same 0/1/2/3 result convention.
- Setup captures Namespace/owner from the qualified CPU context. All fields
  must be prepared under that same context. Reserved accesses fault.
- No production addresses or saved capability definitions were assigned.

Receipt verification remains evidence about **incoming** bytes. Localization
does not silently recompute or reinterpret that digest as a post-link hash.

## Tests and evidence boundary

`hardware/test_fixed_install_loop.py` covers successful installation, a changed
payload, a changed destination assignment, stalled localization writes and an
unauthorized setup caller. The RAM adapter only follows actual bus requests:
it does not patch C-lists, publish descriptors, convert GTs or emulate CALL.

Additional receiver checks cover missing hold, wrong session/request/ticket,
padding/overflow offsets, stable accepted address/data, delayed physical
completion, and End/release refusal while writes remain outstanding.

The test's initially free physical pool and quiescent fabric are explicit
fixture assumptions. This does **not** prove production allocation, all-master
exclusion, reset/epoch safety, retirement/reuse, or two-Namespace activation.
Rejected receipts retain custody; automatic failure cleanup is not implemented.

## Remaining work

- General native binding plans and production `InstallLumpM` ABI integration.
- Production SYSTEM pending-operation, allocator and cancellation/cleanup paths.
- Actual target-image addresses, grants and Namespace bindings.
- The deferred overall fabric/reset/reuse proof and release qualification.

`hardware/fixed_install_trial.py` generates the native trial source from the
tracked SR candidate. It adds trial selector 10 and an end-inspection tail to
the private publisher. This does not assign production InstallLumpM selector 16,
modify the tracked SR source, or claim a general installer export.
