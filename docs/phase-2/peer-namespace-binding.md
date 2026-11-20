# Peer Namespace binding and preparation

The Namespace designer can Bind a selected saved pair and Prepare the exact
result. This is a private preparation, not an installed or qualified application.
The existing single-Namespace UART profile cannot load this format.

## Contract

- Bind resolves explicit profile/design IDs, not names or the active Namespace.
  It freezes both documents, selected artifact hashes and authenticated binding
  evidence, the naming context, and the physical allocation plan.
- Prepare carries the named selection key alongside the revision hash. Two
  identically duplicated documents remain distinct designs; matching content
  alone is not a substitute for the root identity.
- The current design schema declares 16,384 words per Namespace. A pair therefore
  occupies 32,768 words (128 KiB): root first, peer second. This preserves the
  saved header extents; it does not silently replace them with known-used totals
  from the planning glass or claim final lazy-pool fit.
- Each table is emitted once. One-way and reciprocal references are supported;
  self references and a third Namespace are rejected. Each local C-list is bound
  using only its own Namespace's destinations. A structural peer import can
  receive its declared zero-permission Inform GT, not fabricated access rights.
- Resident descriptors store absolute word locations. The maintained hardware's
  resident-word mLoad profile converts RAM locations to cached byte addresses.
  Slot-0 metadata W1 is a byte address, as required by SWITCH. A peer descriptor
  has the target table's location and `4 * slotCount - 1` inclusive limit, with
  the referring row's authored generation. Namespace self generations and local
  entry-Thread generation zero remain distinct.
- The existing single-Namespace codec validates each local body layout. Pair
  validation independently checks descriptors, generations, seals, bounds,
  metadata bases and peer targets, then de-relocates each region for that codec.
- Bind commits one private receipt only after assembly and input revalidation.
  Prepare re-authenticates the selected inputs and consumes the committed bytes;
  it does not compile newer sources or rebind. Either design or artifact changing
  requires Bind again. Ordinary saves and binding share the directory lock.
- Unfinished Lazy rows stay visible and absent. Missing required resident bodies
  and boot selections fail explicitly. The actual candidate may still fail on
  these unrelated software requirements; the successful fixture is not evidence
  of full application readiness.

## User flow

Save design only retains editable references without constructing a composition.
Bind Namespace Design freezes the pair and shows both revision fingerprints.
Prepare application image displays the pair in two vertically separated tables,
preserving local slot numbers. It reports preparation-only status and blocks
transfer before any board request. Inspection and preparation do not activate
the simulator, rewrite the peer design, or replace a live image.

Both UART preparation and installation also reject preparation-only or
incompatible image results on the server, before checking the target or
reserving an upload. This restriction does not depend on the disabled UI.

Single-Namespace latest-compilation preparation is unchanged. Pair preparation
uses the explicitly approved exact-bound-pair contract instead.

## Focused verification

- `python3 -m pytest tests/server/test_peer_namespace_switch_replay.py -q`
- `python3 -m pytest tests/server/test_peer_namespace_composition.py tests/server/test_peer_namespace_design.py tests/server/test_development_image_prepare.py -q`
- `node simulator/test_peer_namespace_design.js`
- `node artifacts/development-image/src/memory-map.test.mjs`
- `python3 -m pytest tests/server/test_peer_namespace_browser.py -q`

The browser test uses real compiler-admitted artifacts and real Flask routes
inside disposable storage. It does not use the live candidate or any hardware
endpoint. No synthesis, physical handoff, installer qualification or native
two-Namespace application acceptance is claimed here.

## Exact-byte native replay boundary

The disposable replay in `hardware/peer_composition_replay.py` connects the
maintained `ChurchDecoder`, `ChurchSwitch` and `ChurchChange` RTL, using the
32,768-word resident-word-location profile. The server test compiles and admits
two test LUMPs, binds each topology, and loads the composer's exact receipt
bytes into private simulation memory. It does not relocate, reseal, repair or
substitute any instruction or table words.

**Current result: blocked before the first handoff.** The assembly compilation
path emits `0x2F7B0001` for `SWITCH CR15, CR6, #1`. Its destination field is 15,
whereas the maintained SWITCH unit requires zero. Native decoding and execution
therefore report `INVALID_OP` (11), with no memory reads, context writes, NIA
restore or M consumption. Both one-way and reciprocal fixtures assert that the
entire memory image and architectural capability registers remain unchanged.
This is a regression for an observed incompatibility, not successful SWITCH
qualification. If the compiler changes, these explicit blocker assertions must
be replaced with positive handoff assertions, not relaxed to accept any result.

The fixtures retain peer base 16,384 words (65,536 bytes), peer-reference
generations 11/12, and equal local executable slot 6 with generations 4/9.
The reciprocal topology stops at the same first rejection; no return handoff
is claimed. A replay that supplies decoded operands directly can pass table
admission, but cannot establish that these compiler-produced instructions work.

This is a unit-level replay with an explicit already-running context and M
authorization. It does not execute boot, method dispatch, the full processor
instruction-fetch path or SecurityRegulator. Compiler correction and subsequent
handoff/continuation qualification are separate work; no ISA/RTL redesign,
activation, synthesis, transfer or hardware programming is authorized.
