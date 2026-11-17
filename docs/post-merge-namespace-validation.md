# Post-merge Namespace validation

`python3 scripts/check_post_merge_namespace.py` is the read-only setup gate.
It does not replay selections, start the server, sync GitHub, record database
events, regenerate an image, or change hardware. The rest of post-merge setup
still has its existing side effects; do not run the whole setup as a read-only
diagnostic.

## Outcomes

- **Full image admission:** the ordinary Namespace/image audit passed.
- **Reviewed preparation only; existing image not certified or replaced:**
  the exact Alice/Mallory table-only review is preserved. The existing image
  validates against its recorded pre-preparation Namespace, not the current
  expanded Namespace. This outcome grants no serving, installation, release,
  or hardware authority.
- **No image or policy inputs changed:** no relevant committed dependency
  changed against any parent. This is not image certification.
- **Blocked:** normal admission failed and there is insufficient evidence for
  the narrow preparation exception. The report includes both reasons.

## Conservative preparation exception

The exception requires the existing receipt, image, provenance, configuration,
and every selected artifact to remain byte-identical against **every** merge
parent. It checks actual working bytes as well as Git objects, rejecting dirty,
missing, hidden-modified, or non-regular evidence. The only permitted Namespace
transition is the exact reviewed addition of Alice/Mallory to the pre-preparation
rows identified by the image provenance.

Catalog additions must preserve every existing manifest row and approval
record. Added rows cannot overlap selected object names, tokens, filenames or
selected variant evidence. Only new, unselected LUMP and variant files are
eligible; replacement or removal of an existing artifact is deliberately not
classified as unrelated. Selected bodies must match their Namespace hashes
and pass the ordinary compiler/bootstrap approval verifier.

Every tracked path is compared against every parent. There is no directory,
extension or executable-bit exclusion: Makefile, root build launchers,
toolchain inputs and relocated or extensionless inputs are protected equally.
Only the explicitly verified catalog additions and exact reviewed Namespace
transition described above may use the exception. All other changes require
normal admission, including documentation or test changes mixed with catalog
additions. This intentional conservative restriction avoids guessing which
files a launcher might execute or include. Uncommitted inputs are rejected.
This conservatism includes changes to the gate itself. A mixed policy/catalog
merge must not be relabeled as an unrelated catalog merge merely to clear setup.
Missing parents and unknown catalog changes also require normal admission.

The historical image is checked using a private temporary Namespace input.
No historical Namespace is restored into the project and no provenance is
created or rewritten.

## Verification

```sh
python3 -m pytest scripts/test_check_post_merge_namespace.py \
  tests/test_namespace_authority_publication.py \
  tests/boot/test_namespace_authority_gate.py -q
bash -n scripts/post-merge.sh
```

Tests use disposable repositories, explicit test-only signing evidence, real
image/binding validation, both merge parents, and before/after file hashes.
They execute the setup validation branch separately from selection replay,
external sync and database recording.
