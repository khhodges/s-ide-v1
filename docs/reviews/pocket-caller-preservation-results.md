# Pocket caller preservation — bounded implementation results

**Historical checkpoint:** the subsequent
[native implementation report](pocket-native-implementation-results.md) records
the authorized RETURN correction, actual calculator execution and new packaging
limit. The outstanding-blocker statements below describe this earlier pass.

## Scope

Built the caller-preservation portion of the reviewed
[specification](pocket-caller-preservation-spec.md). The newer Pocket frontend
already reserved CR5 homes for named values, collective assignments and nested
operands. This work makes its validation dependency explicit, adds native
active-workspace rejection and strengthens execution evidence. It does not
migrate the legacy PetName frontend or change ordinary RETURN.

The Pocket API, Set forms, R1 representation and register Text interface are
unchanged. Public compiler admission is still blocked by Pocket's canonical
dependency identity. This is not a saved or FPGA-ready calculator.

## Implementation

- Preserve logical values in symbolic caller CR5 reservations, not higher
  registers or host snapshots. Existing left-to-right lowering stages earlier
  operands and all collective Set values before destination writes.
- Immediately branch on the call's DR1 status before validation or another
  operand. Ordinary errors release the workspace without replacing that status.
- Check the exact native validator's clobber metadata. Decimal10 validation may
  omit extra result staging only while it preserves both DR2 and DR3.
  An incompatible validator stops lowering with an explicit diagnostic.
- Keep all seven Text words staged across the existing checks. Reload them at
  the epilogue, then clear the active marker using DR0 without touching outputs.
- Allocate one additional symbolic `pvstate.active` word per localized caller
  workspace, initialized only with fresh-context state. Every method checks and
  marks it before using named state or temporaries. Success and ordinary errors
  clear it. A callback into an active workspace executes a native Hard Fault.
  Faults leave it set: this work provides no automatic recovery or reset policy.
- Preserve the independent workspace-size and 512-executable-word rejection
  boundaries. The source example measures **433 executable/dispatch words**:
  432 body words and one dispatch word, leaving 79 of the approved 512.
  The header is one additional word; named storage is fourteen words, expression/
  Text workspace nine words, and active state one word. These are not a complete
  installed LUMP/Thread footprint.

All reservations remain portable symbolic tuple requirements. The destination
must localize the exact selected caller, service and Thread schemas without
overlap; no concrete layout or Namespace binding was installed here.

The marker is a same-Thread accidental-reentry check, **not** a security boundary,
host lock, general allocator, concurrent-use protocol or interruption-safe
transaction. Cooperating code shares CR5 authority. Reachable callee storage
must still be assigned disjoint reservations during destination preparation.
Named state and the marker belong to the explicit Thread/context lifetime;
temporary contents become dead after completion or error.

## Measured evidence

`node simulator/test_pocket_values_compiler.js`: **18 checks passed**.
The disposable fixture executes ordinary emitted instructions using explicit
private-RAM localization. Its fixed-vector Add service validates both input
pairs and returns predefined checked answers. It is **not** an implementation
or qualification of saved Pocket arithmetic.

The following cases ran with diagnostic shadows present and absent:

| Case | Observation |
|---|---|
| Named value across a scratch-clobbering call | 37 retained, result 5 |
| Earlier result across a later call | 5 retained, later result 18 |
| Nested `Add(Add(2,3),Add(7,11))` | 23, with unrelated 37 retained |

The absent-shadow fixture removes only the matching JavaScript record before
real RETURN. It does not restore outputs, modify protected Thread frames or
override the engine. All successful vector cases reach the outer caller.

Additional checks:

- Actual service callback re-enters the same driver. The second entry executes
  only the active check and rejection; no method body or return is reached.
  This is separate from workspace-size overflow.
- Insufficient temporary space rejects lowering; existing tuple binding tests
  separately reject missing, stale, overlapping and out-of-bounds reservations.
- Exact ordinary/unexpected status propagates; later operands, Set entries and
  final evaluation do not run after failure. Prior completed Sets remain intact.
- No DR11–DR15 scratch writes are observed at completion or native fault in
  these fixture cases. CR5's GT remains unchanged.
- Inline Text framing checks all accepted lengths and malformed cases before
  outward RETURN. A case combines staged Text with retained named values 37
  and 5. This deliberately does **not** claim Text service transport.
- A real Display CALL continues to reproduce the existing RETURN-path failure.
  Keeping this characterization passing means the blocker is still visible,
  not that the transport is fixed.

Other checks:

- `node simulator/test_pocket_v1_example.js`: source contract passed.
- `node simulator/test_named_tuple_compiler.js`: eight checks passed.
- `node simulator/test_r1_native.js`: passed. Its disclosed error-detection
  limitations remain unchanged; five check bits are not universal ECC.
- `git diff --check`: passed.

## Still blocked or outside this change

1. The simulator overwrites part of Text on real RETURN before caller code can
   stage it. Caller preservation cannot repair this. No RETURN correction,
   alternate Text transport or passing outward-Text qualification is claimed.
2. Canonical Pocket dependency admission, native calculator arithmetic, saved
   IDE workflows, destination preparation and physical FPGA execution remain
   separate work.
3. No saved LUMP, library manifest, Namespace selection/binding, boot image,
   residency, RTL, ISA or hardware was changed.

These results qualify the bounded caller-preservation cases, not global
simulator/RTL parity, arbitrary reentrancy, physical portability or the complete
virtualization-of-time-and-space goal.
