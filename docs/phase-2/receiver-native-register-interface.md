# Receiver native register interface — isolated candidate

## What now works

Native test LUMPs use ordinary **DREAD/DWRITE** instructions to read receiver
evidence and request SR Begin/End inspection. The core executes reset, CALL,
the register operations and RETURN; denied accesses take existing permission
faults. No new ISA instruction or fault code was introduced.

The [fixed-profile installation proof](fixed-profile-installation-proof.md)
now connects a restricted native installer and native SYSTEM setup/release.
This is not a general exported InstallLumpM implementation. The production SR
source/imports, saved Namespace bindings and live hardware are unchanged.
Earlier evidence tests still use trusted fixture setup; the fixed-profile loop
uses native SYSTEM register writes instead.

## Address assignment

There are **no production address defaults**. The target image must explicitly
assign non-overlapping apertures within the existing MMIO region
`0x40000000–0x7fffffff`.

| Aperture | Decode span | Requirements |
|---|---|---|
| Evidence | 256 bytes | 256-byte aligned; only words 0–33 readable |
| Inspection control | 64 bytes | 64-byte aligned; fields below |
| SYSTEM setup | 128 bytes | 128-byte aligned; fixed-profile document defines fields |

The pair validator rejects overlapping, unaligned or out-of-region mappings.
The image builder must also check conflicts with other hardware devices.
The test-only bases `0x40010000` and `0x40010100` are **not selected live addresses**.

The evidence still contains 34 words / 136 bytes; reserved decode space is
not additional evidence or application RAM.

## Evidence access

The [34-word layout](receiver-registers-review.md) is unchanged.

- Reads require qualified SYSTEM/SR execution in the owning Namespace/Thread.
- All writes fault, even if the caller has a broader W-capable view.
- Reads of reserved words or unaligned addresses fault.
- Read data and authorization are captured for the accepted request, not
  recomputed using a later execution context.

`Verified` remains Boolean: 1 means a valid received-byte verification result.
A status-read method may return DR1=0 while the Verified bit is zero. The
native test suite explicitly exercises this distinction.

## Inspection-control layout

Offsets below are 32-bit words relative to the control aperture.

| Word | Read | Write |
|---|---|---|
| 0 | Current-transfer command result | 1: Begin; 2: End; 3: localization write |
| 1 | Forbidden | Expected session low word |
| 2 | Forbidden | Expected session high word |
| 3 | Forbidden | Expected request identifier |
| 4 | Forbidden | Expected ticket low word |
| 5 | Forbidden | Expected ticket high word |
| 6 | Inspection-held Boolean | Forbidden |
| 7 | Forbidden | Payload word offset for localization |
| 8 | Forbidden | Full-word localization data |
| 9–15 | Reserved; forbidden | Reserved; forbidden |

Only the qualified **SR owner** can write these controls/arguments. SYSTEM
and SR may read the permitted status fields for their owned transfer.
This does not give SR SYSTEM's setup, cancel or release authority.

### Command sequence

1. Write **all five argument words** for the intended transfer.
2. Write Begin or End to word 0.
3. Read word 0 for the command result; handle Pending if observed.
4. Check the relevant held state and continue the installer protocol.

Every issued command consumes the prepared-argument mask. **End requires a
fresh complete argument set too:** it must not silently reuse Begin's inputs
and thereby accept a stale End for a later transfer.

Argument writes are allowed while held so SR can explicitly identify the End
operation. Localization commands additionally require fresh offset and data.
They modify command inputs, **not frozen receiver evidence**.
Mismatched or incomplete arguments cannot end the hold.

Arguments and results are associated with the active session/request/ticket.
A changed transfer cannot inherit the old prepared arguments or success result.
This is one command channel, not a reentrant queue: the native SR implementation
must serialize its argument-write/command/result sequence within the owning
Thread. The production installer has not yet been written or qualified.

### Result values

| Value | Meaning |
|---|---|
| 0 | Requested inspection operation accepted |
| 1 | Rejected, including wrong/incomplete identity or ineligible state |
| 2 | Pending controller acknowledgment |
| 3 | No valid result for this transfer/preparation |

These are device-command results. Native wrappers may return the corresponding
operation result in DR1, retaining **0 success / nonzero failure**. They are
not replacements for the Verified bit and do not mean a LUMP was installed.

DWRITE completion means the register access was accepted, not that the
inspection operation succeeded. The wrapper must read the result. Argument
writes invalidate the previous result; success is reported only after the
receiver's registered acceptance.

### Access faults versus ordinary rejection

- An unauthorized access, write to evidence, read of a write-only argument,
  reserved register access or unsupported command takes an existing
  `PERM_R`/`PERM_W` fault. No forbidden register/memory effect is committed.
- An authorized Begin before verification, or with the wrong ticket, returns
  result 1 rather than claiming success.
- Rejected End retains the hold and reservation.
- A permission fault while inspecting does not automatically drop the hold.
  Overall reset/recovery qualification remains deferred.

## Native core wiring

DREAD/DWRITE now expose MMIO admission probes and accept combinational device
rejection before issuing the access. Rejected reads do not write their data
register, and rejected writes do not issue a write or normal completion.
RAM accesses and the existing dedicated M-control path retain their behavior
when the new device-fault inputs are inactive.

Decoders use **pre-fault-routing probes**, not the shared memory address after
fault recovery takes over. This avoids a feedback loop in which reporting a
fault changes the request being checked.

Admission and commitment are separate:

- Authorization uses the protected code/Namespace/Thread context and the
  actual CPU request, not a caller-provided provenance flag.
- Device side effects and read responses require the actual routed CPU
  acceptance signals. A probe shadowed by fault recovery is not a committed
  device access.

The current DREAD interface uses next-cycle data, not an arbitrary-latency
ready/valid transaction. These apertures capture the authorized response on
acceptance and supply it at that existing timing. No general bus-stall protocol
has been added. Localization commands use the asynchronous result register:
result 0 is withheld until the accepted physical write completes.

## Verification and limits

The original interface regression covered 123 receiver, instruction and native-core cases, including:

- Successful native evidence reads and separate API/Verified semantics.
- Begin/End after actual receipt and RAM hashing.
- Wrong ticket, missing End arguments, wrong End ticket and early Begin.
- Denied writes despite a W-capable test view; denied reserved/write-only reads.
- Identical owner GT bits with a different physical Thread view.
- Permission fault while held, with custody retained.
- Private test hardware grants not returned to the caller.
- Address-map validation and existing DWRITE/SR regressions.

The fixtures deliberately use broad test grants for negative tests. They do
not install trusted leaf definitions or grant those rights to saved objects.

Still unfinished:

1. Production capability definitions, Namespace slots and register addresses.
2. General SYSTEM pending-operation and cancel/cleanup integration; setup/release
   now work in the fixed-profile native loop.
3. Production SR native API wrappers and InstallLumpM.
4. Generalization of the bounded SR localization/publication path beyond the
   one-artifact fixed-profile proof.
5. The deferred overall fabric, reset, old-reference and memory-reuse review.

No live path was enabled, no image was synthesized or flashed, and no saved
LUMP/Namespace was replaced.

## Implementation

- `hardware/receiver_register_ports.py`: map validation and combined responses.
- `hardware/receiver_evidence_port.py`: CPU-only read-only evidence.
- `hardware/receiver_inspection_port.py`: staged arguments and acknowledged controls.
- `hardware/dread.py`, `hardware/dwrite.py`, `hardware/core.py`: device admission.
- `hardware/test_receiver_evidence_core.py`: native test-LUMP evidence.
