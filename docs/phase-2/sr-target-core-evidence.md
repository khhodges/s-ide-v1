# Target-only SR reader: full-core evidence

The target candidate uses ascending four-word Namespace entries. Its private
Namespace import must name slot 1; slot 0 is not an object. The sealed
self-entry's limit supplies the table bound. There is no SRConfig import,
legacy-layout selector, host identity lookup or separate SRWork object.

The admitted image must establish that self-entry 1 describes its current
Namespace, and restrict descriptor writers. Reading a self-entry does not
authenticate a malformed or unknown bootstrap image.

## Executed evidence

`python3 -m pytest hardware/test_sr_make_inform_core.py -q` passed six cases.
The test compiles the current source, binds only its three c-list words,
and executes its unchanged instruction region on ChurchCore from reset.
A separate caller constructs the input and invokes public MakeInformM through
CALL; the test waits for actual RETURN and continuation. It does not inject
register state, translate instructions or implement SR operations in Python.

| Case | DR1 | Selected CR |
|---|---:|---|
| Completed local binding | 0 | Inform, same slot/version/permissions; exact native location and authority cache |
| Already Inform | 0 | Exact original Inform |
| NULL | 3 | NULL retained |
| Stale generation | 7 | Exact Outform retained |
| Absent descriptor | 8 | Exact Outform retained |
| Unfinished seal | 8 | Exact Outform retained |

Every case checks unchanged target descriptor words, cleared SR.GTWork and
consumed CR5.M. The complete case uses nonzero generation 7 and checks byte
address conversion from the stored resident-word address.

`node simulator/test_security_regulator.js` also passes with an explicitly
isolated ascending-layout adapter, including metadata/out-of-range slot
rejection, rejection of a non-self import, and all intermediate publication
states. That adapter changes geometry and removes the legacy UART alias for
Thread slot 2; it is not a production simulator migration.

## Boundary

This demonstrates native reader execution given admitted bindings, not
the full runtime writer chain. The seal-last publisher still needs native
writer integration, protected receiver/pending checks and exclusion evidence.
The existing InstallLumpM draft reserves ordinal 16 and has a provisional
register interface; it must be reconciled with direct reception, not replaced
silently by a newly named raw publisher or renumbered saved callers.

The standalone candidate is 512 words (2,048 bytes). This is not the size of
an IDE tier-2 saved LUMP with embedded source/comments, or a complete image.
No saved design, Namespace binding, FPGA build or physical hardware changed.
