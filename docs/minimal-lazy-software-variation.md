# Changed Lazy software on the unchanged FPGA

This is a second **disposable, fixed software profile**, not a general loader.
The first profile and its saved physical evidence are retained. No saved LUMP
library, application design, permissions, Namespace membership or FPGA source
is changed by preparing this candidate.

## What changes

- The original target returns result **77**, success status **0**.
- The second target computes **70 + 8** and returns result **78**, status **0**.
- The second target has different compiled bytes and a different SHA-256.
  Both targets happen to occupy the same bounded **256-byte** allocation.
- The new controller requires result 78 before recording completion 99.
- Controller setup and native SecurityRegulator checks are generated from the
  exact second target's word count and digest. They do not accept the first
  target's compilation under the second fixed profile.
- UART milestones contain the selected second target's exact digest. The
  observer must be initialized with that independently reviewed digest; the
  stream does not get to choose a new expected digest.

The target remains initially absent at the same fixed assignment. Its native
publication, custody release, ordinary CALL and RETURN use unchanged production
mechanisms. There is no new permission or M-control grant.

## Reproduce the offline candidate

```sh
python3 scripts/prepare_minimal_lazy_uart.py \
  --run-tag 04119a7b2c3d4e5f \
  --payload-revision changed \
  --output generated-artifacts/minimal-lazy-changed-payload-fixture
```

Choose a new directory: existing candidates are immutable. The default
`--payload-revision original` preserves the original bytes. The non-UART
builder also accepts `--payload-revision changed`.

### Retained non-UART candidate

The separate base-builder bundle is retained in
[`diagnostics/minimal-lazy-changed`](../diagnostics/minimal-lazy-changed/README.md),
including its complete image, payload, DRX1 packet, manifest and source
companions. Its complete-image SHA-256 is
`070efe40ff6d59de8e479732a7646c3cc75bff744006d7aecbff9ddbb2ff86e5`;
the target and packet match the changed UART fixture below. It is not the
earlier UART image, and has not been physically installed or started.

`tests/hardware/test_minimal_lazy_image.py` now exercises **both** base profiles,
not just the original, through preloaded and full framed production-top paths.
It also checks exact reconstruction of the retained changed bundle and the
original image identity. The builder reports the selected fixed-assignment
length/digest and labels the software revision on its review page. Writing a
bundle preserves the caller's in-memory source evidence.

Run this focused base-profile proof with:

```sh
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_minimal_lazy_image.py -q -s
```

The retained base candidate's local verification passed **56 fast checks**
and **all four native cases** (both revisions × both admission paths;
363.41 seconds). A focused review-page rerun passed 12 checks, overlapping
the fast suite. Exact commands and observations are retained alongside the
bundle in `verification.json`. No physical operation was performed for this
verification.

### Exact deterministic fixture

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Changed complete UART image | 131072 | `bf71313e7ae69a38c28a427d1d683c727b91b504e396c6d2ca5ed644d57a0e17` |
| Changed target | 256 | `f897332f275cb022d4bf0d4b01976709889687eb8cc0b13e67a148bd1feb13ca` |
| Changed DRX1 packet | 304 | `5cdf7bb4e5f9ef5287050812c53087cbb957cbc736e43efe83de2da86bbcbbf1` |

The image's live allocations remain **32128 bytes**, with a separate empty
256-byte target reservation, inside the same 128 KiB full-reload envelope.
The peer Namespace remains idle.

The original default non-UART image remains
`89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0`.
The original UART fixture for the same tag remains
`4ffdd2cf3c111ae3ae99e77c35342cf7ae1f0532d1f3a8bd5a54728805a9266e`.
Original target and packet identities remain in the
[first UART diagnostic guide](minimal-lazy-uart-image.md).

## Verification

```sh
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_minimal_lazy_variation.py \
  tests/hardware/test_minimal_lazy_uart.py \
  tests/hardware/test_minimal_lazy_image.py -k 'not native and not wire' -q

python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_minimal_lazy_variation.py -k native -q -s
```

The native variation cases use both a preloaded diagnostic precondition and
full framed upload, verified READY, separate START, direct Lazy reception,
native SecurityRegulator publication and actual target RETURN through the
unchanged production-top model. They check the receiver's frozen word count
and expected digest, withhold the final packet byte to exclude early
publication, and retain result 78, status 0 and completion 99 after all DONE
output. The production-top byte interface accelerates serial timing; it is
not a physical-board test.

### Recorded local verification

- **46 fast checks passed**, including exact reconstruction of the first
  physically successful image and unchanged original fixture identities.
- **41 handoff and acknowledgement checks passed**.
- **Both changed-payload native cases passed**, including full framed
  production-top upload and actual target RETURN (221.23 seconds).
- **Both original-profile preloaded native regressions passed**
  (82.37 seconds). The original wire-mode cases were not rerun.
- `git diff --check` passed.

These are local results only. Physical evidence for the second payload comes
from the separately authorized fresh trial below, not the earlier result 77.

## Physical boundary

The deterministic fixture above was not installed. A separately generated
fresh candidate was physically tested on 2026-12-04 after separate approvals
for RAM replacement, START and one direct delivery:

- Fresh complete-image SHA-256:
  `f40dc723614008c0f4d349dd35452c3aa5fc7d12b03829bdc5a30b0cc40faa29`.
- Target and DRX1 packet digests match the changed fixture above.
- Matching, host-accepted READY, RUNNING and RAM-verification receipts
  confirmed the same board/session and image epoch **6**.
- Exact native **ARMED → RECEIPT → RELEASED → DONE** records completed.
- The native program reported successful target CALL/RETURN after requiring
  result **78** and return status **0**. No independent physical register
  sample or retirement trace was captured.
- One RAM replacement, one START and one Lazy delivery; **no retries and no
  FPGA rebuild or flash**. The first image and its evidence were preserved.

The self-contained physical review and receipts are retained under
`generated-artifacts/minimal-lazy-changed-trial-37ad6c9f9ad4c1e8/`.
Preparation and local tests themselves send no commands and do not import the
live server.

For a later authorized physical attempt, generate a **fresh run tag** and
review the resulting new image digest, sources and packet. A different tag
changes the image digest, not the selected target digest. RAM replacement,
START and direct delivery require their separate approvals and exact correlated
receipts. Do not reuse the prior successful running admission or pretend that
the second target is compatible with the first profile's fixed digest checks.

This demonstrates the bounded software variation without rebuilding the FPGA.
It does not establish automatic library fetching, fault-driven CALL resumption,
worker scheduling, cross-Namespace execution or arbitrary payload admission.
