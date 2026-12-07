# Pocket — bounded source handling and isolated save results

**Later publication:** [approved library revisions](pocket-library-publication-results.md)
are now visible in the development IDE picker and reopen with exact source.
Both remain unassigned; no Namespace preparation or FPGA action is implied.

## Result

The approved source-handling changes are implemented. **Pocket and its caller
now pass the normal signed compile, review, save and reopen routes in private
test storage.** All three source profiles are retained. This clears the source
handling blockers, not the remaining owner review and image qualification.

No live library revision was published, Namespace assignment or residency
changed, hardware operated, or FPGA image certified.

## Changes

1. The compile endpoint accepts at most **128 KiB of UTF-8 source**. Its bound
   counts bytes, not characters. Requests beyond that bound still fail before
   compilation.
2. The synchronous source-frame builder uses existing raw-deflate flags
   **0x05/0x07 only if uncompressed source otherwise cannot fit**. Existing
   fitting output remains uncompressed and unchanged. API-only execution
   output is not source-compressed.
3. Canonical API serialization now applies the already-approved lossless
   tuple encoding before rejecting an oversized JSON frame. The direct offline
   builder already used it; the normal production compiler serialization
   path also needed this connection. The **65,535-byte API limit remains**.

No public calculator API, numeric representation, method implementation,
ISA/RTL behavior, GT permission, or executable/allocation ceiling changed.
The normal frozen-input compact-source rebuild check remains mandatory.

## Measured packaging

The inert build report now records:

| Artifact | Executable words | API-only allocation | Compact allocation | Full allocation |
| --- | ---: | ---: | ---: | ---: |
| calculator.Pocket | 3,833 | 8,192 words / 32 KiB | 16,384 words / 64 KiB | 16,384 words / 64 KiB |
| example.PocketV1 | 433 | 2,048 words / 8 KiB | 2,048 words / 8 KiB | 4,096 words / 16 KiB |

Pocket's 102,238-byte source is preserved. Its Full/Compact source companions
use the existing compressed frame; the smaller caller companions stay
uncompressed. The API-only calculator and caller forms are the intended
execution forms, not their larger source-bearing companions.

The offline framing report is not the authority for later image bytes:
image preparation must consume exact owner-reviewed saved selections and
their verified destination derivatives, without recompilation or substitution.

## Verification

**57 focused server tests passed**, including the new source/save coverage,
existing variant publication/rollback tests, symbolic binding, tuple validation
and decoding-cache tests. The Node source-compression, browser parity, API
contract, allocation-limit, tuple and example checks also passed.

The broader LUMP round-trip suite still reports **93 passed, two failed**,
the same two pre-existing method-table BRANCH expectations recorded at the
previous checkpoint. This is not a claim that every project test is green.

### Input bounds

The real compile route accepts Pocket in API, Compact and Full profiles.
Tests accept exactly 128 KiB in both ASCII and multibyte UTF-8 cases, and
reject one-byte-over and multibyte-over cases. The bound was not removed.

### Source-frame compatibility

- Full recovery is byte-exact, including a separate Unicode/CRLF case.
- Compact recovery matches the normal language-aware comment stripping.
- Executable words and C-list entries remain identical across profiles.
- API-only output is unchanged by the source compression fallback.
- Already-fitting source output retains its old uncompressed flags.
- Incompressible content still fails when the unchanged allocation cannot fit.
- API JSON that cannot fit the unchanged frame limit is still rejected.
- Browser and Node canonical API serializers agree on the lossless tuple form.

### Normal application routes, isolated

For both `calculator.Pocket` and `example.PocketV1`, the tests:

1. Compile with compiler evidence, then create a save plan.
2. Exercise approval intent and the normal explicit change confirmation.
3. Save the API-only primary and its linked Full/Compact companions.
4. Reopen all three profiles through the normal variant route.
5. Verify every tuple relocation, executable word and exact Full source.
6. Verify Full and Compact rebuild to the same API-only binary under the
   frozen compiler inputs.
7. Reopen through the ordinary latest-primary editor source route and obtain
   the exact verified Full source alongside the selected API-only words.

The fixture verifies the pre-existing Namespace assignments remain byte-for-byte
unchanged. Application startup and all writes are isolated in private storage.
These route tests are **not interactive browser qualification** and do not make
these private saved revisions visible in the live IDE's Open saved LUMP picker.

Commands:

```sh
node simulator/test_bounded_source_compression.js
node simulator/test_binding_metadata_codec.js
node simulator/test_lump_api_contract.js
node simulator/test_lump_api_codec.js
node simulator/test_lump_candidate_limits.js
python3 -m pytest -p no:cacheprovider \
  tests/server/test_pocket_compile_source_limit.py \
  tests/server/test_pocket_compact_save.py -q
node scripts/build_pocket_candidate.js
```

The build command now succeeds at framing all profiles, but deliberately reports
`imageReady: false`. It does not publish library revisions, bind a Namespace,
or produce a board-ready image.

## Next review boundary

Before publishing the selected new calculator and example revisions into the
live library, obtain owner approval as required by the saved-artifact review
plan. Publication should create **unassigned** library revisions only: no
replacement of live designs, binding, preparation, residency change or hardware
command is implied.

After that review, qualify the exact saved revisions through the IDE's normal
controls in a disposable Namespace, then prepare the FPGA candidate with an
explicitly selected existing output interface and exact-byte provenance.
Neither publication nor those downstream steps is claimed here.
