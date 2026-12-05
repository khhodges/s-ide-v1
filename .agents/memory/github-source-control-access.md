---
name: GitHub source-control access
description: Distinguish connector lookup failures from the working secure GitHub proxy.
---
An active GitHub Source Control connection can work through `git` and `gh`
even when connector discovery reports connect or returns no connection.
Do not repeatedly ask the user to reconnect based only on that lookup.

**Why:** Repository pushes and release metadata creation succeeded through the
documented secure Git provider proxy while the connector lookup was unusable.

**How to apply:** Use the documented `gh` interface without extracting credentials.
Test release asset upload separately from metadata creation: binary upload
requests returned HTTP 400 even though release creation worked. Keep incomplete
releases in draft and report asset-upload failures rather than claiming completion.

If a direct GitHub remote fails through askpass, prefer an already-configured
secure Git-provider proxy remote for the same verified repository; do not
extract credentials or rewrite credential-bearing URLs.

**Why:** The direct remote failed authentication while the existing proxy
successfully pushed the scoped branch and annotated tag. Both CLI and direct
release-upload API requests still failed, including a plain checksum file.
Source-control success does not imply release-upload access.

The secure proxy's binary-upload failure is not necessarily a GitHub permission
failure. When an existing authorized GitHub credential is available, an explicit
direct `github.com` CLI route may upload release assets successfully even though
the proxy returns HTTP 400.

**Why:** Direct uploads succeeded after the proxy rejected the same release's
assets, and downloaded copies matched the original files.

**How to apply:** Keep credentials inside the subprocess environment, never
display or embed them in URLs, and select the repository explicitly. Verify all
assets by downloading and hashing them before publishing a draft release.

Always explicitly select the intended GitHub repository for backup checks.

**Why:** The default `gh` repository selection can differ from Git `origin`
when multiple historical GitHub remotes are configured. An empty release list
from the default repository is not evidence that the origin has no releases.

**How to apply:** Check the sanitized origin identity and pass `--repo` or an
explicit repository API path. Check repository visibility before exporting
live user data; an existing code repository is not necessarily private.

An API artifact export is not automatically a restorable production backup.

**Why:** Bulk LUMP export can reject IDX1 artifacts, and boot downloads can
reject a stale committed image. Exact word/hash capture can preserve individual
binaries while still omitting approval stores, raw manifests and hidden drafts.

**How to apply:** Never regenerate or Prepare production merely to make backup
downloads succeed. Preserve the existing state; report missing filesystem
inputs and require complete recovery evidence before a release.

Do not confuse workspace SSH access with access to published runtime files.

**Why:** A generic documentation lookup initially suggested SSH as a recovery
path; the deployment-specific lookup distinguished development SSH from the
separate production filesystem. Using workspace files would not capture live
saved state.

**How to apply:** Establish a production-specific export route before calling
a backup complete. Publishing a new export endpoint first does not preserve
the old runtime's state and must not be presented as a safe recovery shortcut.

An isolated task's prepared commit is not automatically available in the main
workspace or its GitHub remotes. Require a source handoff before importing an
exact reviewed diagnostic.

**Why:** Neither the configured GitHub remote nor its secure provider proxy
could retrieve prepared task source; the shared-workspace SSH remote also
required independently verified host trust. A task description alone did not
make that source available.

**How to apply:** Check local availability and existing trusted source
transports, then request an exported patch from the source workspace. Do not
accept an unknown SSH host automatically, treat this as repository corruption,
or silently replace exact reviewed software with a reconstruction.
