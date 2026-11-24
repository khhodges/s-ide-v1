# Genesis experimental bitstream attempt

## Authorization and limits

On 24 November 2026 the owner asked, **“can we try to make a bitstream??”**
This authorizes an experimental BIT-generation attempt, superseding the earlier
implementation-only restriction for this fresh attempt. It does not authorize
programming the FPGA, changing the design, or calling the result a verified release.

The attempt reuses the existing synthesis checkpoint and preserves all original
files. Limits remain two worker threads, 5,400 seconds including cleanup, one
fresh isolated session, bounded report transfer and no automatic retry.

- Checkpoint SHA-256:
  `da18134e33de9d053c4f46df82b64a62885074460a87c3ddcf08a4962330f89f`
- Unchanged deferred implementation XDC SHA-256:
  `2264c530f0e877c352488dd7893f23568f71784513fba16f0701a4191da6763e`
- New profile SHA-256:
  `0e386dd89c9c2f38fde75151d4d4e18bad0399e53b88f3dc610db6704b3eee95`
- Local retained bundle:
  `generated-artifacts/genesis-bitstream-attempt-2026-11-24/`

## Complete original setup restoration

The fresh runner loads the exact retained physical XDC. It then restores only
settings explicitly present in the original project:

- `CFGBVS=VCCO`, `CONFIG_VOLTAGE=3.3`.
- `BITSTREAM.CONFIG.SPI_BUSWIDTH=4`, `BITSTREAM.CONFIG.CONFIGRATE=33`.
- Error severity for `NSTD-1` and `UCIO-1`.

It logs actual configuration and DRC values before and after restoration.
Disabled DRC rules remain a failure; the runner does not enable a disabled
rule, downgrade severity, edit pins, recreate clocks or add timing exceptions.
The existing full 25 MHz clock/MMCM/gate/connectivity guard is unchanged.
Clock and exception reports are retained before optimization.

## Generation and evidence

After optimization, placement and routing, the attempt retains a routed
checkpoint and utilization, route, setup/hold timing and DRC reports. BIT
generation is blocked on Error/Critical-Warning DRC findings, missing timing
evidence or negative worst setup/hold slack. `write_bitstream` runs without a
force or DRC-waiver option and retains Vivado's native generation checks.

Success requires vendor exit zero, the exact executed completion marker, a
routed checkpoint and a nonempty BIT. The first actual error remains primary
if any stage fails. The finite supervisor stops only its own workers and
compares the original run's full before/after inventory.

A successful BIT is transferred separately with a maximum size of 16 MiB;
its size and SHA-256 are verified. The routed checkpoint stays remote with its
hash recorded. The report transfer remains capped at 16 MiB independently.

## Local validation and startup

The exact new Tcl passed four focused tests with fourteen subtests. The harness
starts with missing physical bindings, unconfigured board properties and
non-Error DRC severities, then verifies complete restoration before
implementation. Failure cases cover bad pins/clocks, missing XDC, disabled
rules, failed restoration, failed implementation/generation stages, negative
or missing timing, DRC findings, source-echo false success and missing output.
The payload hashes, denylist and unchanged 111 frozen references were checked.

Before staging, the host had an available vendor lock, no vendor workers,
7,376 MiB available memory and 71 GiB free disk. The observer confirmed vendor
startup at **17:29:37 UTC / 12:29:37 p.m. Eastern** in:

`/root/church-implementation-20261124T172920Z-0e386dd89c9c`

The supervisor's deadline is approximately **18:59:36 UTC / 1:59:36 p.m.
Eastern**, including cleanup. Terminal results must be read from its receipt,
not inferred from startup.

## Terminal result: clock-context setup failed before optimization

The attempt ended at **17:30:46.864800 UTC / 12:30:46.864800 p.m.
Eastern**, after **70.367 seconds**, with vendor exit `1`, not timeout.
No optimization, placement, routing, routed checkpoint or BIT generation occurred.
The observer itself exited zero because it successfully collected the failed
vendor result; that observer exit is not build success.

The actual log confirms:

- All eleven pin and LVCMOS33 checks passed.
- Both DRC rules were enabled with **Critical Warning** severity before
  restoration and **Error** afterward. Their subsequent policy checks passed.
- All four board/configuration properties were empty before restoration and
  matched the original project values afterward.
- The next actual error was:
  `ERROR: IMPLEMENTATION_TCL: Board input: expected exactly one clock`.

The clock guard did not print the returned clock collection, so this result
alone does not distinguish zero clocks from multiple clocks.

### Remaining omission identified

A subsequent **file-only** inspection of the copied DCP found eleven archive
members. Its `dcp.xml` has no XDC member, nor does the archive list an XDC file.
The archive inventory and XML are retained locally as
`checkpoint-archive-inventory.txt`; no new vendor session was started.
Binary archive members were not interpreted as clock-state evidence.

The exact original baseline XDC contains the board clock declaration and two
asynchronous-input false paths. Neither those commands nor that baseline XDC
was loaded by this standalone runner. The physical-only deferred XDC contains
none of them. Assuming timing context was retained was another preparation
mistake; the earlier statement of complete context restoration was incorrect.

The next correction must restore the **complete unchanged original constraint
set**, not invent clock periods or extra timing exceptions. It must record the
actual clock collection before validation and exercise an initially absent
clock in its offline fixture. The successful local fixture had assumed existing
clock objects; it did not establish that real checkpoint timing was restored.

### Evidence and boundary

All six report hashes and byte counts were independently verified. The
original-run before/after inventory matched, and no owned residual workers
needed termination. No board operation or resynthesis occurred.

Terminal receipt SHA-256:
`c27c8aa4a3500f7b5d9fb3ba6d07f6592cca86239c3047601cbb7929d380d2e9`

**There is no bitstream. No further attempt has been launched.** The one-attempt
authorization ended with this result; a future vendor run needs fresh approval.

## Qualification boundary

This is an architecture-test artifact only. Whole-design equivalence, external
SD timing/polarity qualification and physical-board acceptance remain open.
The targeted startup accounting remains 54 physical zero-INIT mappings plus
nine source bits proved irrelevant—not 63 physical INIT observations.
The final-form bitstream task remains open.
