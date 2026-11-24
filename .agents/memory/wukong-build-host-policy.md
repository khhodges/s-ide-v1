---
name: Wukong build-host policy
description: Durable resource and release-evidence rules for vendor FPGA builds.
---

Run only one Wukong Vivado synthesis/implementation job at a time on the
resource-constrained build host, and constrain Vivado to two worker threads.

**Why:** Concurrent or orphaned synthesis workers can exhaust physical memory,
causing later builds to fail or stall during RTL optimization.

**How to apply:** Before a retry, verify no previous Wukong Vivado process tree
remains and that memory has recovered. Never kill a build you do not own.

Accept a hardware release only after the content-fingerprint readiness gate
passes, the build records an explicit successful exit, timing is non-negative,
and the fetched artifacts have fresh hashes and timestamps.

For operator-managed Windows transfers, try the existing authorized SSH identity
explicitly with `scp -o IdentitiesOnly=yes -i ...` before provisioning new access.

**Why:** The operator confirmed that an existing Wukong identity transferred the
package successfully after default-key authentication failed. Browser-console
access alone does not establish Windows SSH access.

**How to apply:** Select the operator's existing key locally; never request its
contents in chat or assume a default-key failure requires a new authorization.

The same rule applies to Linux vendor-host staging: a configured legacy
default identity may be unusable while the existing build-specific identity
still authenticates successfully.

**Why:** The default helper's identity could not be parsed, but the already
configured build-specific identity worked without provisioning new access.

**How to apply:** Validate identity framing privately and use the existing
authorized build identity before requesting replacement credentials. Never
print key material or import the live application merely to reuse its helper.

Temporary SSH identity references can disappear when the sandbox restarts.

**Why:** An earlier working identity-path cache was absent even though the
existing configured build credentials remained available.

**How to apply:** Reconstruct a temporary, owner-only identity privately from an
existing authorized credential; normalize/validate its framing without logging
key bytes. Keep private keys out of project files and staged build bundles, and
retain public host-key pins separately so changed host keys are rejected.

**Why:** Reused build directories and stale generated RTL can otherwise produce
a successful-looking artifact that does not correspond to the active sources.

**How to apply:** Build in a clean output directory from regenerated RTL. Bind
the resulting bitstream and flash image hashes, source fingerprint, sentinel
version, tool version, and timing result in the release provenance record.