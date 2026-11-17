---
name: Python ABI dependencies
description: Mixed Python toolchains can make newly installed SDKs fail to import.
---
Check the actual serving Python version when adding packages with compiled
dependencies; do not assume it matches the package installer's interpreter.

**Why:** This workspace has both Python 3.11 and a Python 3.12 `python3`.
The App Storage SDK exposed a compiled CFFI backend installed for 3.11 that
could not load in the server's 3.12 interpreter.

**How to apply:** Verify imports using the workflow's interpreter as well as
the installer environment. Keep runtime-compatible system dependencies available;
do not silently change the entire application interpreter to fix one download.

Also check inherited Python search paths when explicitly selecting Python 3.11.

**Why:** A 3.11 test imported Nix's 3.12 CFFI Python module alongside a local
3.11 compiled backend, producing a CFFI version mismatch even with the right
interpreter selected.

**How to apply:** For isolated package checks, align PYTHONPATH with that
interpreter's installed site-packages. Do not change the serving workflow to
accommodate a test-only packaging tool.

Prepared RTL snapshots must run from their own directory with inherited Python
package paths preserved.

**Why:** Replacing PYTHONPATH hid installed pytest; running from the workspace
root then selected production `hardware` ahead of the prepared snapshot.

**How to apply:** Change into the isolated output and prepend it to the existing
PYTHONPATH before invoking tests by absolute path.

Do not infer the package installation interpreter from the package tool's
`installedModuleId` alone.

**Why:** In this mixed-runtime workspace it reported Python 3.11 while pip
installed CPython 3.12 wheels into the 3.12 package directory. After an
environment rebuild, populated 3.11 packages did not satisfy the running
3.12 server.

**How to apply:** Check actual interpreter version, import paths, and installer
output; verify imports with the workflow interpreter before declaring recovery.
