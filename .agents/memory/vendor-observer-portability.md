---
name: Vendor observer declaration portability
description: Icarus success does not establish Vivado testbench declaration compatibility.
---

Declare observer counters and arrays before any procedural use in generated Verilog.

**Why:** Icarus accepted a forward counter reference that Vivado xvlog rejected, stopping validation after costly synthesis.

**How to apply:** Check declaration order independently of behavioral simulation. If only the observer fails, preserve the frozen inputs and synthesis hashes, create a separately hashed corrected observer, and resume simulation without rebuilding the design. Never label a local stub test as vendor validation.

Do not infer the generated HDL language solely from its file extension.
Amaranth/Yosys can retain immediate SystemVerilog assertions in a `.v` file.

**Why:** Vivado 2026.1 treated that extension as plain Verilog and failed RTL
elaboration with an undeclared `assert`, despite successful generic export.

**How to apply:** Explicitly select the actual HDL language in the vendor
fileset and test that selection before launching synthesis. Preserve the RTL
bytes and assertions rather than stripping checks to satisfy the parser;
record a distinct build-input receipt for the corrected mode.

Validate model-package imports outside the repository, without inherited project paths or secrets, before transferring a package.

**Why:** Repository-local imports masked omitted server approval helpers until the model was launched on the droplet. Even explicit-image hardware imports require the real approval helper and its deferred validator.

**How to apply:** Use only the extracted package, separately recorded supplemental modules, and installed third-party dependencies. Preserve admission checks; never substitute stubs or weaken evidence validation to make imports succeed.
