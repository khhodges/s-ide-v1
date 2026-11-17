# Native SecurityRegulator candidate

## Current MakeOutformM contract clarification

The owner clarified that MakeOutformM must create an Outform from a valid
Inform, not return “unsupported.” This supersedes the reduced MakeOutformM
contract and its acceptance-matrix entries retained below as historical
discussion. Do not remove the candidate's Inform-to-Outform branch merely to
implement that superseded interpretation.

Native execution, preservation of non-representation attributes, failure
behavior and CALL/RETURN still require qualification. This clarification is
not evidence of a passing implementation or permission to change ISA/RTL,
fetch an object, install live artifacts or program hardware.

## Current implementation checkpoint after the method review

The source now compiles ten public methods, including MakeInformM and
MakeOutformM, plus a private seal-last publication primitive. This is an
**offline, incomplete candidate**, not an installation-ready SR release.

MakeInformM checks the protected descriptor's integrity, generation, local
state and a repeated descriptor snapshot. In the isolated admitted-writer
fixture, absent/unfinished publication returns status 8 with the original
Outform untouched; stale generation returns 7; valid Inform returns unchanged.
The publisher chooses a seal invalid for all three field pairs (old, mixed and
new), writes fields, then seals last. It is private and does not perform
receiver authentication or ownership admission on behalf of an installer.

Result materialization now uses the reserved `SR.GTWork` word at CR5[0], clears
it before normal RETURN, and no longer spills CR10. This is a candidate Thread
layout requirement, not an automatic reservation in existing saved Threads.
Input inspection also uses SR.GTWork through the explicitly authorized
CR5.M SAVE extension. SRWork S/RW imports have been removed. The normal
capability-home-zero prohibition remains in force for other destinations.
Namespace reads now use target ascending descriptors and derive the span from
slot 1's authority word. The import must itself name the canonical self slot,
not a separate alias. SRConfig is removed. The candidate deliberately does
not support the legacy descending simulator profile.

Six reset-admitted full-core executions run the candidate instruction bytes
through real CALL/RETURN: completed binding, already Inform, NULL, stale,
absent and unfinished. They verify exact output token/cache attributes,
unchanged target descriptors and cleared SR.GTWork. Only destination-local
c-list words are bound; no instruction translation or debug CR injection
is used. The simulator suite uses an explicit isolated ascending geometry
adapter and disables its legacy UART alias for target Thread slot 2; that is
not a production simulator migration or an identity resolver.

The subsequently approved [fixed-profile installation proof](../phase-2/fixed-profile-installation-proof.md)
now exercises native receive, C-list localization, seal-last publication,
MakeInformM, execution and custody release for one exact compiled artifact.
It does not qualify general InstallLumpM, live bindings or all-writer/reuse safety.

MakeOutformM's already-Outform branch currently requires a valid descriptor;
nonresident already-valid Outform acceptance is not yet qualified. Do not call
the ten exports a complete implementation of every reviewed outcome.

Publication approval requires coverage of bootstrap, installer, Mint and
retirement writers. That coverage is not established for a complete image.
The build report explicitly records the missing coverage and
`--require-qualified` rejects installation qualification. No new runtime
boolean supplied by callers is accepted as binding evidence.

See [isolated LOAD evidence](../phase-2/sr-load-conformance-evidence.md).
The older scratch layout and conversion-feasibility discussion below are
historical baseline context where they conflict with this checkpoint.

**Current release decision:** PassKeys are removed. Do not add a caller PassKey
gate or a Mint service credential to this candidate. Ordinary capability checks
and exclusive SR custody of raw M-control remain. This does not resolve the
independent local-binding proof required for MakeInformM.

**Identity decision:** The Namespace-qualified slot uniquely references the
designed LUMP; the IDE already owns that assignment to its canonical dot.name.
Lazy Load therefore does not need a separate LUMP-ID lookup. Equal slot
numbers in different Namespaces do not identify the same object, and slot
assignment alone does not prove that a resident binding is complete/current.
The name must come from trusted metadata associated with the already-held
Outform, not an unchecked name supplied alongside it by the caller.

The proposed local path is: designed Namespace/slot → completed binding in the
active Namespace → current generation. Preserve any exact revision
constraints of the original reference; matching a name is not permission to
substitute a newer revision. Conversion must recheck that the binding is
current and preserve the input's entry attributes. Missing or unfinished
bindings return nonzero with the original Outform unchanged, without fetching.

This settles the identity key, not the native metadata access/publishing
protocol. That protocol still needs specification and approval; no private
witness-table implementation or new Namespace slots are authorized by this
identity decision alone.

**Provisioning clarification:** The user specifies that dot.name is
pre-provisioned in the otherwise-empty four-word slot referenced by the
Outform GT. Use that slot as the native source of identity, not a new external
identity table or a caller-supplied name. “Empty” here means not yet holding
the resident object's descriptor; it does not mean four zero words.

**Earlier encoding discussion (not a separate request requirement):** A short dot.name may fit in the 16 bytes; the
user also permits the IDE to keep an ID referring to the required LUMP.
An ID is an allowed representation, avoiding variable name length and
truncation, but its discovery is not required for slot-based Lazy Load.
If used, the ID must identify the exact required artifact, not
mean “latest version of this name.” Its allocation and word layout are still
part of the mechanism proposal, not an existing implemented format.

The existing Namespace specification and simulator use opaque restore words
plus a cache token, with full identity outside the entry. Do not silently use
that cache token as the approved exact-LUMP ID. ID presence alone does not
establish that binding has completed.

The complete proposed control flow is in
[Outform tunnel loop](outform-tunnel-loop.md), including unavailable replies,
already-resident objects, publication, conversion and original-operation
resumption. It is a design, not evidence of implemented native execution.

**Current direction — slot-based IDE delivery:** The user prefers not to add
another binding-metadata mechanism in this iteration. Set aside the proposed
retained native binding records. The IDE is to provide the required
LUMP through the tunnel, rather than requiring a new native
identity table or a separate ID exchange. The user's subsequent clarification
settles the request key as Namespace plus slot. This revises the earlier
ID-before-fetch proposal; it is
not permission to substitute a simulator host lookup for native execution.

Artifact delivery is distinct from completed local binding.
The response must belong to the original request and Namespace context;
a stale or unrelated response cannot authorize conversion. Receiving bytes
alone does not prove that the matching object is installed. No implicit
Lazy Load, PassKeys, new Namespace slots, live provisioning, or ISA/RTL changes
are introduced by this direction.

The simplified REQUEST/DELIVER protocol and native consumer are not implemented. The current
editable Tunnel candidate exposes raw UART operations and explicitly lacks
host protocol, framing and acknowledgement guarantees; its existence is not
evidence of a working artifact-delivery service. Define the integration with the
actual tunnel transport before claiming conversion acceptance. Missing or
unfinished local binding must still return nonzero with the original Outform
unchanged. Handling absent delivery replies must not manufacture success.

The loop also includes explicit retirement of eligible unchanged read-only
bodies, release through the shared PhysicalMemoryManager, allocation of another
LUMP, and subsequent reload through the original Namespace/slot. Retirement
preserves the slot assignment; it is not DESTROY. Mutable/modified bodies and
required continuations remain protected. No upload/retirement exchange is
needed for an unchanged artifact the IDE already holds. Native invalidation
before physical reuse remains an implementation gate.

This is an **offline implementation candidate**, not a complete SR release,
live Namespace installation, or hardware qualification.

Source: `simulator/cloomc/security_regulator.cloomc`.
Tests: `node simulator/test_security_regulator.js`.
Build: `node scripts/build-security-regulator.js`.

## Implemented surface

Public method indices are candidate-local, in this order:

| Index | Method | Input | Result |
|---|---|---|---|
| 0 | LOADM | CR1 source, DR1 home | Exact loaded GT in CR1, including NULL; status DR1 |
| 1 | SAVEM | CR1 destination, CR2 value, DR1 home | Stored copy has B clear; status DR1 |
| 2 | SWITCHM | CR1 explicit-L source, DR1 row | Status after another SWITCH restores the matching SYSTEM context |
| 3 | MintM | DR1 Ctype, DR2 permissions, DR3 slot | Inform GT in CR1, with current live version |
| 4 | SetB | DR1 selected CR | B=1 in selected CR |
| 5 | IncrementVersion | DR1 selected CR | Namespace version and integrity updated; selected CR=NULL |
| 6 | SetNear | DR1 selected CR | Authoritative F=0, refreshed selected descriptor |
| 7 | SetFar | DR1 selected CR | Authoritative F=1, refreshed selected descriptor |

Allowed selected registers are CR0–CR4 and CR7–CR10. Numeric selectors outside
that set return an error without selecting or clearing any register.
IncrementVersion clears a validly selected register on success and returned
failure, including exhaustion. Architectural HardFault does not promise cleanup.
ResetB is intentionally absent.

MintM currently accepts only Ctype=1 (Inform). Permissions use the native
four-bit encoding `(perm3 << 1) | domain`: domain 0 selects R/W/X, domain 1
selects L/S/E. E cannot be combined with L or S. B is initially zero.
Outform/Abstract creation is explicitly rejected, not silently approximated.
The indexed setters and version operation currently accept Inform targets.

F is **Namespace Word 1 bit 31**, not an independent bit in each 32-bit GT.
SetNear/SetFar therefore update the shared authority for the selected object,
without rewriting other GT words or their cached descriptors. The selected
descriptor is refreshed by native LOAD; version, permissions and integrity
remain unchanged. This follows the current representation, not a new GT format.

## Calling and private bindings

The first three methods clobber DR6/CR11; LOADM keeps CR1 on RETURN and SAVEM
keeps CR1/CR2. SWITCHM returns with the default keep mask after restoration.
The other implemented methods use DR1–DR15 as work registers, clear CR11,
and retain CR0–CR4/CR7–CR10 except for the specified selected/result register.
CR5 and protected CALL/RETURN state follow the architecture.

Helpers are **private intra-LUMP branches**, not CALLs. Their dispatch words
are zero. There is no helper CALL that would clear a newly set B.

The private C-list requires:

| Row | Binding | Required layout |
|---|---|---|
| 0 | SELF E | Candidate's own executable |
| 1 | MControl W | Existing one-word M-bit device |
| 2 | SRWork S | Private 64-word LUMP with three capability homes |
| 3 | SRWork RW | Same object; no ordinary L alias |
| 4 | Namespace RW | Actual active Namespace's tail-descending table, lowest address first |
| 5 | SRConfig R | Word 0: Namespace-table extent in words, a positive multiple of four |

SRWork home 0 (word 61) is SELF, home 1 (word 62) is temporary token data,
home 2 (word 63) preserves CR10 while materializing a result. Both temporary
words are cleared on normal completion. M-authorized LOAD is the only path
that turns constructed DATA into a GT. No host callback constructs results.
Full M-device writes preserve CALL-established CR6/CR14 M and enable only
the required extra bit; native instructions consume the extra grant.

Bindings must be private to the execution context. **Do not share this scratch
between concurrently executing Threads.** This candidate does not establish
production binding/provisioning or scheduler-safe sharing. It must not be
installed with a generic, shared public scratch object.

The Namespace extent is checked for alignment and slot bounds; ordinary R/W
capability bounds still apply. IncrementVersion validates the current version
and integrity before writing the new Word 1 and Word 2. Its native integrity
calculation uses the same encoding as existing Mint. A HardFault between the
two writes is not represented as an atomic rollback or returned failure.

## Returned status codes

| DR1 | Meaning |
|---|---|
| 0 | Success |
| 1 | Version already 511; no wrap or descriptor mutation |
| 2 | Invalid register selector or unencodable home/row index |
| 3 | NULL identifying GT |
| 4 | Unsupported GT type for this candidate operation |
| 5 | Invalid permission encoding |
| 6 | Invalid/unoccupied slot |
| 7 | Stale identifying GT version |

Architectural permission, integrity and bounds faults remain HardFaults.
No reporting acknowledgment is required.

## Evidence and remaining limits

The native tests cover LOADM/SAVEM through real CALL/RETURN, NULL load,
stored-copy B behavior, private M denial, every allowed SetB target, rejected
selectors, Inform permission encodings, nonzero versions, version exhaustion,
old-GT invalidation, integrity recomputation, and F updates with selected
descriptor refresh. Tests build disposable memory fixtures; they never import
the live server or modify saved Namespace/LUMP state.

The indexed tests supply B=0 at entry, matching the approved CALL/RTL contract.
The current JS CALL path does not itself reproduce all RTL B clearing; these
tests are not evidence that this separate simulator discrepancy is fixed.

**MakeOutformM and MakeInformM are not exported as success-returning stubs.**
The current M-authorized LOAD path is not a raw token installation primitive:
`hardware/mload.py` rejects a fetched Outform with `OUTFORM_UNAUTH` before
materialization, and the simulator's LOAD Outform branch invokes resolution
or promotion. Thus manufacturing an Outform word and LOADing it does not
implement “return the same Outform without loading.” No bypass, host
manufacture, lazy fetch, or ISA/RTL alteration has been introduced.
The reduced MakeOutformM contract below avoids new Outform installation;
native validity checking still needs proof before export. MakeInformM still
requires a compatible native identity-to-local-binding mechanism.

### Conversion feasibility finding (unchanged ISA/RTL)

**The original full conversion pair cannot be implemented with the currently
exposed native mechanisms.** This is an architectural conflict report, not a
completed conversion implementation. No conversion methods were exported, no
live bindings were changed, and no ISA/RTL change is proposed here.

The decisive counterexample is a valid Inform in an allowed caller register.
The original MakeOutformM contract required producing an Outform while leaving its object, binding and other
holders intact. Native arithmetic can construct the desired *data word*, but
there is no exposed raw DATA-to-CR installation operation that accepts that
Outform:

| Candidate path | Why it does not satisfy the contract |
|---|---|
| SAVE / DREAD / BFINS / DWRITE / M-authorized LOAD | SAVE exposes token bits in scratch; arithmetic changes DATA only. `ChurchMLoad.FETCH_GT` rejects type 2 with `OUTFORM_UNAUTH`, even with M, before consulting the target Namespace. |
| Internal `sub_direct_gt` | A hardware subroutine input, not a programmer instruction. `hardware/load.py` exposes direct loading only for NULL and drives the direct GT to zero. CALL/RETURN use internal direct loading for their own protected execution state, not arbitrary selected caller CRs. |
| TPERM | Changes/checks permissions, not representation type; cannot create the missing Outform. |
| RETURN keep mask | Can retain an already-held selected GT, not construct a new representation. |
| Writing Thread homes followed by CHANGE/SWITCH | Changes execution context and invokes restore machinery; not a raw write of the current selected CR. This is not authority to forge protected frames or to change an object's binding. |
| Simulator Outform LOAD | `_execLoadAccepted` takes the resolver path or the legacy loader/promotion path, even when the legacy manifest says the object is already loaded. It does not install the requested Outform unchanged. |

This rejects the general pair; it does **not** prove that every individual
MakeInformM case is impossible. An already-held Outform can be left untouched,
and an independently validated local Inform can in principle be materialized.
However, changing type bits or treating the Outform slot as an Inform slot is
not proof of the same object's local binding. The current candidate has no
native, authenticated identity-to-local-binding conversion protocol. Neither
the simulator's host identity registry nor its resolver is an acceptable
substitute. Missing binding must remain a normal nonzero return with the exact
Outform retained, never an attempted LOAD of that Outform and ensuing HardFault.

#### Approved reduced MakeOutformM contract

The user approved the reduced conversion contract on 2026-11-16. This
**supersedes the Inform-to-Outform success requirement**, not the authentication
boundary. MakeOutformM now retains the selected caller GT on every normal
return: an already-valid Outform succeeds; an Inform returns unsupported
operation. It does not construct, install, resolve, promote or fetch an Outform.
Retaining an existing CR through RETURN is the result mechanism, not LOAD.

DR1 first selects caller CR[n], then carries status. Use the candidate's
existing codes: 0 for an already-valid Outform, 2 for an invalid selector,
3 for NULL, and 4 for an Inform (unsupported conversion). Other unsupported
types also return 4 unchanged. Type bits alone do not establish a **valid**
Outform; stale or unauthenticated inputs must not take the success branch.
Their native validation and failure classification must be established before
export, without turning architectural HardFaults into software returns.

Validate the full selector before any indexing: only 0–4 and 7–10 are allowed;
do not truncate or mask out-of-range selectors into that set. Invalid selectors
return 2 without changing any candidate input CR. For a valid selector, every
normal return preserves the exact entry GT, including permissions, semantic
type, representation, B, identity/version and all other token attributes.
F remains the same shared Namespace authority. No object, binding, version,
other holder, or cached descriptor is changed by this reduced operation.
“Entry” means after CALL's architectural B clearing; do not restore pre-CALL B
or reconstruct the result from SAVE's B-cleared scratch copy. Preserve the
selected CR with the RETURN keep mask instead.

NULL alone is a normal failure, not a HardFault. An Inform must take the
unsupported return without attempting Outform LOAD. Already-Outform success
requires proven native validity checks that do not fetch or re-materialize the
GT. The reduced method remains **unimplemented and unexported** until those
checks and real CALL/RETURN retention are qualified. This approval does not
authorize success-returning stubs or grant authority to pre-seed live Outforms.

MakeInformM's contract is unchanged; its native local-binding evidence is a
separate investigation. No ISA/RTL changes, ingress-authentication weakening,
host result manufacture, live artifact installation or hardware programming
are authorized by this decision.

#### Acceptance matrix after the revision

These are required acceptance cases, **not passing conversion tests**:

| Input / condition | Required result | Evidence / remaining gap |
|---|---|---|
| NULL | Same NULL, nonzero DR1 (3 for MakeOutformM) | Existing selector can detect NULL without loading it; conversion entry points are absent. |
| Valid Outform to MakeOutformM | Exact unchanged Outform, DR1=0 | Keep-mask retention is available; native validity protocol still needs definition/implementation. |
| Valid Inform to MakeInformM | Exact unchanged Inform, DR1=0 | Existing descriptor/version validation offers a building block, not an implemented conversion. |
| Inform to MakeOutformM | Exact unchanged Inform, DR1=4 | Revised contract: unsupported conversion; no Outform installation attempted. Native returned-status acceptance remains to be implemented. |
| Other unsupported types to MakeOutformM | Exact unchanged GT, DR1=4 | No reinterpretation as an Inform or Outform. |
| Invalid / unproven Outform | Never claim valid-Outform success | Native validity and failure classification remain an export gate; no resolver or authentication bypass. |
| Outform with valid local binding to MakeInformM | Inform of that exact object, identical attributes | Requires proven native identity/binding lookup; no implicit fetch or version refresh. |
| Missing / unfinished binding | Exact same Outform, nonzero DR1 | Must retain the original CR rather than re-materialize it; not implemented. |
| Permissions, type, B, F and other attributes | Reduced MakeOutformM preserves every SR-entry attribute including representation; MakeInformM may change only required representation fields | SAVE clears B in the stored copy; entry B is normally zero after CALL. F is shared Namespace authority, not a token bit. Neither method may mutate it or the binding. |
| Selectors 0–4, 7–10 | Operate only on the chosen caller CR | Existing native selector tests cover these helper paths, not conversion acceptance. |
| Selectors 5, 6, 11–15 or out of range | DR1=2 for MakeOutformM, all candidate inputs retained | Test full-width values as well as excluded registers; existing helper tests are not conversion acceptance. |
| Returned failure | Exact selected GT retained | Must avoid selected-CR writes before success; architectural HardFault has no rollback promise. |

`hardware/test_sr_conversion_boundary.py` exercises the actual mLoad FSM for
every allowed destination, multiple permission encodings, nonzero and maximum
versions, and B-clear/B-set raw inputs. It asserts `OUTFORM_UNAUTH`, no CR,
Thread-home, memory or version writes, no download start, and no success pulse.
Only the scratch address is read: presence, absence and F of a target binding
cannot affect this earlier gate. This proves containment of the attempted
materialization, **not** software-status rejection or exact-attribute conversion.
The test deliberately does not bypass ingress with a debug-port Outform result.

The contract conflict is resolved by the approved reduced operation, not by a
new installation mechanism. Remaining implementation gates are native Outform
validity evidence and exact CALL/RETURN retention/status acceptance.
MakeInformM separately needs native local-binding evidence. Any future proposal
to restore Inform-to-Outform success needs separate approval; this decision
does not weaken the existing Outform authentication gate.

SWITCHM's public indexed input compiles and its input/fault boundaries are
tested. The corrected exact candidate completes the two-Namespace round trip
in the maintained RTL model, as detailed below. The earlier fixed-binding
diagnostic is not used as evidence for this candidate.
Physical hardware parity, safe production provisioning, non-Inform MintM and
the two conversions are not claimed complete.

### Exact SWITCHM qualification

Reproduce with:

```sh
python -m pytest docs/phase-2/cooperative-retry/test_security_regulator_switch_candidate.py -q
```

This is a **successful RTL-model round-trip test**, not physical acceptance. It uses
the isolated `candidate_mediated_fixture` memory/boot patterns and maintained
RTL core, with two disposable roots at byte addresses `0` and `0x10000`,
SYSTEM Thread slot 2 in each, separate callers, replicated exact SR bodies,
and explicit per-root M-control recipients. Both callers load an explicit-L
GT into CR1 and issue actual `CALL CR11, #2`. Separate runs select public
DR1 row **1** and **3**; only the selected row names the opposite Namespace,
with other rows NULL. This is not the earlier SR-private fixed-row-2 diagnostic.

The first exact-byte attempt rejected `0x2f788001` with `INVALID_OP`: the
old source supplied destination 15, while RTL requires target zero. The user
then approved correcting the candidate/compiler encoding and requalifying.
The source now says `SWITCH CR1, DR1`; the ordinary assembler emits target zero
for this indexed source/row form, preserving the legacy destination forms.
No experimental handoff compiler profile or instruction translation is used.
Only declared C-list binding words are localized. Unused private
bindings are NULL; SWITCHM needs only SELF and MControl. The binary is pinned:

| Evidence | Value |
|---|---|
| Source SHA-256 | `ac9f3c46bf80425cf0be25a00d7c303b45c24283b82b95b8fb8ba9312ba88196` |
| Unbound binary SHA-256, little endian | `f2d72bb5997c970c5d170103f82a21620e289839f920605eb76f9ee6437dffd1` |
| Size | 512 words / 2,048 bytes |
| SWITCHM dispatch word | word 3 = 43 (`0x2b`) |
| SWITCH word | word 51 = `0x2f008001` (LE bytes `01 80 00 2f`) |
| First-root physical SWITCH address | `0xa0cc` |

Complete SWITCHM instruction words, offsets 43–55 inclusive:

```text
97308156 b77b4000 b8800009 075b0010 af304301 c7330006
8f358000 07584000 2f008001 af084000 1f000000 af084002
1f000000
```

The full-core replay reaches that exact SWITCH after the actual CALL and
M-control DWRITE, with CR1=`0x1a00000b` (explicit L) and DR1=1 or 3. It observes
native writes into the first SYSTEM home (`0x1000`–`0x13ff`), the root
transition to `0x10000`, the second caller's actual CALL into its local SR,
and the second SWITCH's writes into its SYSTEM home (`0x11000`–`0x113ff`).
CR15 then returns to root zero. Execution resumes at `0xa0d0`, immediately
after the first SWITCH, inside the suspended SR call. Native RETURN runs,
and the first caller executes its post-CALL marker with DR1=0, CR12 still
SYSTEM slot 2, and the original caller's version, code location and extent.
No fault occurs. No callback supplies a successful return.

The restored SR code view is RX (`0x52000017`), whereas CALL initially
installs X (`0x42000017`); RETURN likewise reconstructs the caller RX view
rather than reset's X-only view. Tests compare the matching object identity,
location and extent with that explicit view change, not raw equality of
every transient descriptor. Context construction occurs only before execution;
runtime context saves and restores are entirely native.

Remaining implementation differences:

- Legacy destination-form SWITCH remains available for historical simulator
  sources; it is not an RTL Namespace handoff. This candidate uses the new
  public indexed source/row form and its required-zero target.
- `simulator/simulator.js` `_execSwitch` accepts isolated destination
  registers 12–15 and delegates to `_execLoad`; it does not perform the
  maintained RTL's outgoing Thread save, Namespace midpoint publication,
  and fixed-slot-2 incoming Thread restoration. A JS return after that reload
  would not establish the requested two-context round trip.
- The existing JS CALL B-clearing discrepancy noted above also remains.

Only the approved software candidate/assembler encoding boundary changed.
No ISA or RTL semantics, JS execution engine, live Namespace, saved image,
or physical operation changed. The success claim is specifically the
maintained RTL-model replay, not JS parity or production provisioning.

#### Historical contract disposition before conversion implementation

**Native inspection status:** the user authorized isolated SAVE conformance
fixes after the [pre-fix boundary findings](../phase-2/sr-held-gt-inspection-boundary.md).
Native SAVE now copies the source as a value under validated destination
authority; source absence/staleness does not cause Namespace admission.
The [SAVE evidence](../phase-2/save-conformance-review.md#implemented-and-checked)
includes wrapper and guarded full-core SR scratch-pattern execution.
This does not qualify the complete compiled SR API or prove local installation.
Other ISA/RTL changes and live provisioning remain outside this authorization.

These are required acceptance cases, **not passing conversion tests**:

| Input / condition | Required result | Evidence / remaining gap |
|---|---|---|
| NULL | Same NULL, nonzero DR1 | Existing selector can detect NULL without loading it; conversion entry points are absent. |
| Valid Outform to MakeOutformM | Exact unchanged Outform, DR1=0 | Keep-mask retention is available; native validity protocol still needs definition/implementation. |
| Valid Inform to MakeInformM | Exact unchanged Inform, DR1=0 | Existing descriptor/version validation offers a building block, not an implemented conversion. |
| Inform to MakeOutformM | Outform, identical non-representation attributes | Blocked at raw Outform installation. |
| Outform with valid local binding to MakeInformM | Inform of that exact object, identical attributes | Requires proven native identity/binding lookup; no implicit fetch or version refresh. |
| Missing / unfinished binding | Exact same Outform, nonzero DR1 | Must retain the original CR rather than re-materialize it; not implemented. |
| Permissions, type, B, F and other attributes | Preserve SR-entry attributes except representation fields | SAVE clears B in the stored copy; entry B is normally zero after CALL. F is shared Namespace authority, not a token bit. A conversion must not mutate it or the binding. |
| Selectors 0–4, 7–10 | Operate only on the chosen caller CR | Existing native selector tests cover these helper paths, not conversion acceptance. |
| Selectors 5, 6, 11–15 or out of range | Nonzero DR1, all candidate inputs retained | Existing helper rejection tests apply; conversions remain unexported. |
| Returned failure | Exact selected GT retained | Must avoid selected-CR writes before success; architectural HardFault has no rollback promise. |

`hardware/test_sr_conversion_boundary.py` exercises the actual mLoad FSM for
every allowed destination, multiple permission encodings, nonzero and maximum
versions, and B-clear/B-set raw inputs. It asserts `OUTFORM_UNAUTH`, no CR,
Thread-home, memory or version writes, no download start, and no success pulse.
Only the scratch address is read: presence, absence and F of a target binding
cannot affect this earlier gate. This proves containment of the attempted
materialization, **not** software-status rejection or exact-attribute conversion.
The test deliberately does not bypass ingress with a debug-port Outform result.

Next decision: reconcile the approved conversion contract with the absence of
an exposed Outform installation mechanism and specify native local-binding
evidence. Any architecture proposal needs separate review; this report neither
authorizes changes nor weakens the existing Outform authentication gate.

SWITCHM's public indexed input compiles and its input/fault boundaries are
tested. Its complete two-Namespace round trip still needs exact-candidate
qualification; the earlier fixed-binding diagnostic is not that evidence.
Physical hardware parity, safe production provisioning, non-Inform MintM and
the two conversions are not claimed complete.

## Verification run

- Reduced-contract review: the unchanged `hardware/test_sr_conversion_boundary.py`
  passed all 45 cases. This verifies containment only; no conversion runtime
  implementation was added or qualified by the contract revision.
- Conversion-boundary investigation: `python3 -m pytest
  hardware/test_sr_conversion_boundary.py -q` passed all 45 cases;
  `node simulator/test_security_regulator.js` and `git diff --check` also passed.
  These are boundary/helper checks, not acceptance of unimplemented conversions.

SWITCHM qualification and candidate-build evidence:
- `python -m pytest docs/phase-2/cooperative-retry/test_security_regulator_switch_candidate.py docs/phase-2/cooperative-retry/test_candidate_switch_compile.py -q`:
  11 passed: both exact-candidate row selections and historical compiler-profile isolation.
- `node simulator/test_sr_switch_encoding.js`: passed, covering public indexed
  encoding, signed offsets, invalid source/index rejection and legacy-form isolation.
- `node simulator/test_security_regulator.js`: passed, including rejection of
  public CALLs to private helpers and denial of host GT construction except
  architectural CALL/RETURN code views.
- `node scripts/build-security-regulator.js`: produced a 512-word / 2,048-byte
  offline candidate and build/API metadata under the ignored
  `generated-artifacts/security-regulator/` directory.
- `git diff --check`: passed.
- The broader `node simulator/assembler_test.js` run did not pass: several
  fixtures lack mandatory canonical names, and it terminates in the Lambda
  emitter with `CALL requires a nonzero dispatch-table selector`. This is not
  a clean whole-project regression result; those paths were not changed here.
- `python -m pytest hardware/test_outform_mode2.py -q`: three tests passed;
  the core-integration case failed because it observed fault 11 rather than
  expected fault 26. It did observe no network activity or Inform promotion.
  This is not proof of the candidate's full hardware behavior. The explicit
  Outform rejection in `hardware/mload.py` remains the materialization limit.
