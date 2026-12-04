# Separate changed-software Lazy diagnostic

This retained **non-UART** candidate is a complete disposable software image,
not a saved-library replacement. It uses the existing bounded `changed`
profile: the target computes 70 + 8 and returns result **78**, status **0**;
the original profile still returns **77**. Native controller completion is
**99** only after checking the target's return.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `image.bin` | 131072 | `070efe40ff6d59de8e479732a7646c3cc75bff744006d7aecbff9ddbb2ff86e5` |
| `test.Installed.le.bin` | 256 | `f897332f275cb022d4bf0d4b01976709889687eb8cc0b13e67a148bd1feb13ca` |
| `test.Installed.drx1` | 304 | `5cdf7bb4e5f9ef5287050812c53087cbb957cbc736e43efe83de2da86bbcbbf1` |

`candidate.json` identifies the revision, exact compiled source companions,
image metadata, native fixed assignment, allocation map and exclusions. The
target is initially absent in the image. Both revisions occupy 64 words;
this demonstrates changed bytes/digest/result, **not a changed allocation size**.
Native SYSTEM setup and SecurityRegulator checks contain the selected payload's
length and digest. No per-target FPGA elaboration input is introduced.

Reproduce into a **new** directory (existing candidates are immutable):

```sh
python3 scripts/prepare_minimal_lazy_image.py \
  --payload-revision changed \
  --output generated-artifacts/minimal-lazy-changed-reproduction
```

The default revision remains `original`. The test
`test_retained_changed_bundle_rebuilds_exactly` compares the complete regenerated
image, payload, packet, sources and manifest with this retained bundle.

## Evidence boundary

The base-image tests run **both** profiles through preloaded diagnostic startup
and full framed production-top installation, verified READY, separate START,
direct delivery, native publication, custody release, CALL and actual RETURN.
They require the frozen expected length/digest, exclude publication before the
last packet byte, and check result 77/78, status 0 and controller completion 99.
See `verification.json` for this candidate's local run record.

No physical commands, server import, saved-library writes, RTL changes,
synthesis, FPGA rebuild or flashing were performed to prepare or verify this
bundle. It has **not** been physically installed or started. The older physical
UART trials described elsewhere are separate evidence, not operations performed
for this bundle.

This is **software-variation evidence** on the unchanged production-top model.
It is not automatic library fetching, generic loading, fault-driven unresolved
CALL resumption, worker scheduling or cross-Namespace execution. Physical RAM
replacement and START remain separately authorized operations.
