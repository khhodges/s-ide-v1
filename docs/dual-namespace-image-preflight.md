# Dual-Namespace software-image preflight

The later [bounded loader-handoff proof](dual-namespace-loader-handoff.md)
passed offline using one admitted primary receiver and peer-local publication.
The direct peer-MMIO denial below remains real; it is not a blanket blocker
for software-mediated loading. Neither result is physical-board qualification.

## Result

**The full saved application image is not prepared or approved for installation.**
The native mechanism checks found the first incompatible boundary before
changing saved designs, adopting replacement startup code, or sending board
commands.

Two checks used private 128 KiB V2 image fixtures on the existing
`PreloadedNative` model:

| Check | Result |
| --- | --- |
| Enter the primary SYSTEM continuation, enter the peer, resume the primary, resume the peer | Passed; native progress was `11, 21, 12, 22` |
| Invoke the peer SecurityRegulator and write the receiver setup selector | Rejected with `PERM_W`; the peer execution did not match the admitted receiver origin |

The receiver test observed the actual native write request, not merely an
arbitrary permission fault. At that request the peer Namespace was active,
the executing code was its SecurityRegulator, and the receiver reported both
an invalid origin and a rejected write.

The model reported **one configured receiver context**. The runtime reload
composition uses a single image-admitted Namespace/SYSTEM/SecurityRegulator
record. Reciprocal SWITCH support therefore does not establish receive
authority for both Namespaces. The separate multiple-context component in
the repository is not evidence that the reload composition provisions it.

This is a boundary found in the tested model, **not a physical-board result
or a general claim that two Namespaces are impossible**.

## Scope and safety

- No FPGA, RTL, bitstream, live Namespace, saved LUMP or bridge change.
- No RAM reload, START, Lazy delivery or other board command.
- These fixtures are not the selected `Boot.Services` and
  `AliceMallory.Application` application image.
- The private SYSTEM contexts exercise the machine's reciprocal SWITCH
  convention. No dormant Thread in a saved design was activated.
- Neither a framed install nor physical execution of these new fixtures was
  performed. Installation and activation remain explicitly disallowed.
- Worker initialization, the actual saved driver/actor composition, Lazy
  loading in both Namespaces, and repeated application progress are not
  established by these mechanism probes.
- No receiver identity check was widened or bypassed to make the test pass.

The fresh SYSTEM fixture uses a resumable entry frame. A Boot root-return
sentinel is valid for the special boot/handoff path but is not a valid ordinary
CHANGE resume target. The check covers the real Boot-to-SYSTEM CHANGE rather
than injecting an already-running context.

## Reproduce offline

From the workspace root, choose new output directories for each run:

```sh
python3 scripts/prepare_dual_namespace_preflight.py \
  --output generated-artifacts/dual-switch-review-unique

python3 scripts/prepare_dual_namespace_preflight.py \
  --peer-receiver-probe \
  --output generated-artifacts/dual-peer-receiver-review-unique

python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_dual_namespace_preflight.py -q
```

The first command exits successfully on reciprocal continuation restoration.
The second currently exits **2**, retaining the expected receiver denial as
evidence. The tests assert that specific denial; a passing test suite does not
mean the full application can run.

Each output contains the exact diagnostic image bytes, compiled-source
companions, candidate metadata and the native result. Output directories are
new, confined to `generated-artifacts`, and never overwritten.

The combined retained review is
`generated-artifacts/dual-namespace-preparation-2026-12-04/`.
Its `result.json` records seven passing focused tests and the blocked
application-image status. These generated files are intentionally excluded
from source control.

## Next decision

Retain the no-FPGA-change constraint. A switching-only physical trial could
test a narrower requirement, but needs an observable diagnostic and separate
installation/START approval. It must not be represented as Lazy loading in
both Namespaces or as the saved application.

Any alternative software loading arrangement must be explicitly reviewed for
authority, residency and preservation of the selected artifacts. Do not
silently make the peer workload resident, grant the primary service broad
peer-memory access, impersonate the admitted Namespace, or change hardware.
