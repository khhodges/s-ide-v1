# Pocket — lossless portable metadata compaction

**Later result:** [bounded source handling and isolated saves](pocket-bounded-source-handling-results.md)
cleared the two source limits recorded below. Both source-retaining save flows
now pass in private storage; live library publication and image qualification
remain separate review steps.

## Result

The approved metadata compaction is implemented. **Both API-only portable
packages can now be generated.** Every requirement and relocation record
reconstructs exactly; no binding evidence was removed.

| Artifact | Expanded API | Stored API | API-only allocation |
| --- | ---: | ---: | ---: |
| calculator.Pocket | 79,678 bytes | 16,376 bytes | 8,192 words / 32 KiB |
| example.PocketV1 | 15,213 bytes | 4,020 bytes | 2,048 words / 8 KiB |

The source representation and executable code were not shortened or replaced.
Pocket retains 3,833 executable words, six methods, 78 private scratch words
and 656 tuple relocation sites. The caller retains 433 executable words,
24 heap words and 118 tuple relocation sites.

## Encoding and authority

The optional `church.tuple-rows/v1` representation replaces repeated property
names and repeated tuple symbols with ordered arrays and symbol indexes.
The specification is in the LUMP specification's portable tuple metadata section.
Reconstruction preserves types, signed and unsigned initial values, scalar
status, field order, names, source lines, operations, registers, conditions and
word offsets. Ordinary validators then check the reconstructed records and the
exact instruction placeholders as before.

The same shared decoder is used by the browser/Node paths and the server's
existing bounded, cached Node decoding adapter. The server does not introduce
a competing Python decoding dialect. Raw stored API inspection remains
available explicitly; normal binding readers receive the expanded view.

Unknown encodings and malformed rows are rejected. Original object records
with extensions are left verbatim instead of silently dropping extra fields.
Existing artifacts are readable without migration or rewriting history.
Stored-byte hashes and compiler evidence remain distinct from expanded views.

Nothing changes the ISA, RTL, GT permissions, code limits, memory limits or
destination-binding authority. CR5 remains Thread-owned storage; disjoint
reservations do not create independent security boundaries.

## Verification

- **41 focused server tests passed**, together with the named tuple, browser/
  Node codec, API contract, preparation and 18-check Pocket compiler suites.
- Exact deep-equality reconstruction of the complete Pocket API, all 656
  relocation sites, and a signed/unsigned/scalar boundary fixture.
- Browser/Node agreement for encoded bytes and embedded API decoding.
- Old object-form artifacts and new row-form artifacts decode to the same
  contract. Both expanded and compact method-table APIs remain supported.
- Malformed rows, invalid symbol indexes/types/registers/conditions/offsets,
  duplicate sites and unknown encoding versions are rejected.
- The normal Python reader validates all native Pocket records, and the
  normal destination reservation/localization functions patch exactly the
  656 intended code sites and plan 78 heap writes. Canonical bytes remain unchanged.
- Existing named tuple preparation still executes natively with initialization
  once, two instances, two Threads and stale/mismatched-plan rejection.
- The development IDE was restarted and its editor page rendered normally.
  The interactive saved-calculator flow has not passed: the source-input
  rejection below still prevents it.
- The broad LUMP round-trip test reports **93 passed, two failed**, identically
  with checked-in baseline modules. The two pre-existing failures expect a
  BRANCH opcode in method-table entries. This is not a wholly green suite.

Commands:

```sh
node simulator/test_binding_metadata_codec.js
node simulator/test_named_tuples.js
node simulator/test_lump_api_codec.js
node simulator/test_lump_api_contract.js
node simulator/test_tuple_preparation.js
python3 -m pytest -p no:cacheprovider \
  tests/server/test_binding_metadata_codec.py \
  tests/server/test_symbolic_binding.py tests/server/test_named_tuples.py \
  tests/server/test_lump_api_decode_cache.py \
  tests/server/test_pocket_compile_source_limit.py -q
node scripts/build_pocket_candidate.js
```

The last command deliberately returns exit 2 while source-companion packaging
remains blocked. It retains the two successful API-only portable packages,
their exact sources/APIs and an explicit build report under the ignored
`generated-artifacts/pocket-v1-review` directory. They are not published library
revisions, bound executables or an FPGA-ready image.
The portable `.lump` outputs use canonical big-endian library word order;
destination image/transport conversion is a separate, explicit operation.

## Next measured limits — unchanged

The isolated, real IDE compile route rejects the generated source:

> `source` exceeds the maximum allowed size of 64 KB

Pocket's source is **102,238 bytes**. This prevents the normal signed
compile/review/save path from starting. The test uses private application
storage and preserves the existing Namespace assignments.

Independently, the existing uncompressed builder cannot retain Pocket's
source companions within its largest supported LUMP allocation. Its Full
content frame requires **29,656 words**, before adding 3,833 code words,
the LUMP header and the C-list; the supported allocation ceiling is
32,768 words. Compact-source formatting also exceeds that allocation.
An API-only file alone does not satisfy the required source-retaining save.

No limit was raised and no source was dropped. The recommended next bounded
change is:

1. Raise the IDE's source-input limit to 128 KiB, retaining an explicit bound.
2. Use the already-supported lossless source-compression flags when the
   synchronous builder otherwise cannot fit a source companion, matching the
   existing browser format. Keep API-only execution bytes and allocation limits
   unchanged, and test exact full-source recovery and companion identity.

This recommendation is **not implemented** here. Saved-library publication,
interactive IDE qualification, image assembly, and physical FPGA execution
remain unproven. No live bindings, residency policies, Namespace contents,
hardware or saved revisions were changed.
