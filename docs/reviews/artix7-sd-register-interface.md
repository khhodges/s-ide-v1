# Artix7 SD register interface — review draft

**Status: DRAFT — register ABI and RTL implementation not yet approved.**

The owner selected SPI-mode SDHC, 512-byte single-block reads/writes, no DMA,
bounded timeouts and explicit errors. That direction and the shared Artix7
window are approved; the numerical interface below is proposed for review.
No controller is implemented by this document.

## 1. Scope and authority

- Use the onboard SD socket in SPI mode, not native four-bit SD.
- Use the existing Artix7 GT. SD occupies byte addresses
  `0x40000300–0x4000033F`, word offsets `0xC0–0xCF` from Artix7.
  No new Namespace entry, enlarged Artix7 extent or application-RAM allocation.
- Capability checks remain the ordinary machine checks. The controller takes
  no application-memory address, GT, Namespace slot or software identity.
  Only software granted appropriate MMIO authority can operate it.
- One outstanding command and one private 512-byte sector buffer. This is
  within, not additional to, the earlier two-sector planning allowance.
  There is no DMA, command queue, filesystem, automatic retry or interrupt.
- The existing `ide.SD#` method responsibilities are unchanged. Its authorized
  software driver copies data and loops over blocks; those methods and saved
  applications are not implemented or changed here.

## 2. Exact register proposal

All accesses are aligned, full 32-bit words. R/W below describe bus direction,
not new GT permission encodings. Misaligned, reserved, wrong-direction and
state-invalid accesses receive a machine bus error, without side effects.
They do not overwrite an outstanding command's result.

| Absolute address | Artix7 word offset | Register | Access | Meaning |
|---|---|---|---|---|
| `0x40000300` | `0xC0` | COMMAND | W | One exact command value from section 3 |
| `0x40000304` | `0xC1` | STATUS | R | Flags below; other bits zero |
| `0x40000308` | `0xC2` | ERROR | R | Terminal error code; zero on success/no result |
| `0x4000030C` | `0xC3` | BLOCK | R/W | Unsigned 32-bit logical block number; no byte addressing |
| `0x40000310` | `0xC4` | DATA | R/W | Indexed sector word, with bounded auto-increment |
| `0x40000314` | `0xC5` | INDEX | R | Next DATA word index, 0–128; 128 means exhausted/full |
| `0x40000318` | `0xC6` | BLOCK_COUNT | R | Number of 512-byte sectors, zero until initialized |
| `0x4000031C` | `0xC7` | BLOCK_BYTES | R | Constant 512, including before initialization |
| `0x40000320–0x4000033F` | `0xC8–0xCF` | Reserved | — | Every access faults |

STATUS bit assignments:

| Bit | Name | Meaning |
|---|---|---|
| 0 | PRESENT | Synchronized socket card-detect input, normalized to 1 = present |
| 1 | READY | Initialization succeeded for the currently inserted card |
| 2 | BUSY | One accepted asynchronous command owns the controller |
| 3 | DONE | Sticky terminal result; successful or failed |
| 4 | ERROR | DONE is set and ERROR register is nonzero |
| 5 | READ_VALID | Entire read sector passed checks and is available through DATA |
| 6 | WRITE_FULL | All 128 words were supplied after CLEAR_BUFFER |
| 7 | WRITE_PROTECTED | Initialized card's CSD permanent/temporary protection bits |

WRITE_PROTECTED is zero before initialization, when READY is zero. It is not
evidence of a mechanical write-protect switch or a guarantee that a card will
accept writes. A card's write/status response remains authoritative.
BLOCK_COUNT and WRITE_PROTECTED are coherent while READY is set; the driver
must check READY before relying on them.

## 3. Commands and state

COMMAND accepts only these complete values; high/reserved bits are not ignored:

| Value | Name | Behavior |
|---|---|---|
| 1 | INIT | Initialize inserted SDHC card, obtain checked CSD/OCR and capacity |
| 2 | READ | Read one block, latching BLOCK at acceptance |
| 3 | WRITE | Write one completely supplied sector, latching BLOCK at acceptance |
| 4 | SYNC | Check card is no longer busy and obtain successful card status |
| 5 | ACK | Clear DONE and ERROR without changing a valid buffer or READY |
| 6 | CLEAR_BUFFER | Invalidate old sector, enter write-fill mode, set INDEX = 0 |
| 7 | REWIND | With READ_VALID, set INDEX = 0 without changing the sector |
| 8 | RESET | Abort controller state as described below; not card power cycling |

INIT/READ/WRITE/SYNC are asynchronous: an accepted bus write returns promptly,
sets BUSY and clears the previous result. No bus transaction waits for SD I/O.
They require BUSY = 0 and DONE = 0. Completion clears BUSY and sets DONE;
success sets ERROR = 0, failure records exactly one error code.
Another asynchronous command requires ACK first, so polling cannot lose a
terminal result.

ACK, CLEAR_BUFFER and REWIND finish at their accepted bus write and do not
produce a DONE result. ACK requires BUSY = 0 and is idempotent when no result
is pending. CLEAR_BUFFER/REWIND require BUSY = 0 and DONE = 0; REWIND also
requires READ_VALID. Only RESET may be written while BUSY.

BLOCK may be read at any time and written only when BUSY = 0 and DONE = 0.
STATUS, ERROR, INDEX, BLOCK_COUNT and BLOCK_BYTES remain readable while BUSY.
DATA and buffer-control accesses during BUSY fault; no mutation of an active
write or observation of a partial read is possible.

Accepted INIT invalidates the buffer, clears READY and capacity, and identifies
the current card afresh. READ/WRITE/SYNC without an inserted/initialized card
finish with NO_CARD/NOT_READY without issuing a data transfer. READ/WRITE also
require `BLOCK < BLOCK_COUNT`; failure is BLOCK_RANGE, without issuing CMD17/24.
WRITE requires WRITE_FULL and no reported write protection.

## 4. Buffer and byte order

CLEAR_BUFFER begins a fresh fill, logically invalidating every old word.
Each DATA write stores exactly one word at INDEX and increments INDEX.
DATA writes require write-fill mode, BUSY = 0 and DONE = 0.
Only indices 0–127 are accepted; a 129th write faults and never wraps.
After word 127, WRITE_FULL is set. There is no direct INDEX write and no
partial-sector write. DATA reads in fill mode fault.

An accepted READ invalidates any prior buffer. Only after the entire sector
and its CRC pass does READ_VALID become 1 and INDEX become 0. Each DATA read
returns one word then increments INDEX. A read at INDEX = 128 faults;
REWIND permits rereading a valid sector after ACK. Reading DATA in a pending
DONE state is allowed for a successful READ, before or after ACK.

Byte 0 on the card occupies bits 7:0 of DATA word 0; byte 1 occupies bits
15:8, through byte 511 at bits 31:24 of word 127. SPI serializes each byte
most-significant bit first. The little-endian word presentation does not
reverse SPI bit order.

WRITE consumes its buffer on acceptance, regardless of eventual success.
Failed READ and RESET invalidate it. Successful SYNC preserves an idle valid buffer.
No stale sector can become WRITE_FULL without a new CLEAR_BUFFER and 128
accepted DATA writes. Physical RAM clearing is not required: invalid data is
unreadable, and an entire new write sector must be supplied.

## 5. Errors, timeouts and card handling

| ERROR value | Name | Meaning |
|---|---|---|
| 0 | NONE | Success or no pending result |
| 1 | NO_CARD | No card when command accepted |
| 2 | NOT_READY | READ/WRITE/SYNC before successful INIT |
| 3 | BLOCK_RANGE | Block number outside detected capacity |
| 4 | BUFFER_INCOMPLETE | WRITE without a fresh complete sector |
| 5 | WRITE_PROTECTED | WRITE refused from detected CSD protection |
| 6 | UNSUPPORTED_CARD | Not supported SDHC, invalid geometry or required feature absent |
| 7 | TIMEOUT | Command/response/data/busy/whole-operation bound exceeded |
| 8 | CARD_STATUS | Card returned a failing protocol/status response |
| 9 | CRC | Invalid command/response CRC where defined, CSD CRC or read data CRC |
| 10 | WRITE_REJECTED | Card rejected the transmitted data block |
| 11 | REMOVED | Card detect became absent during a command |
| 12 | RESET_ABORTED | Explicit RESET interrupted an active command |

Preflight checks use this order: card presence, READY (except INIT), block
range (READ/WRITE), WRITE protection, WRITE buffer completeness. Such failures
leave READY unchanged and do not touch the card. An INIT failure, protocol
failure, timeout, CRC failure, write rejection or removal clears READY,
capacity and buffer validity; successful INIT is required before further I/O.
On failure, no read sector or write success is published.

Proposed fixed bounds, measured by clock enables from the 25 MHz domain:
INIT total 1,000 ms; individual command-response wait 100 ms; read-data token
250 ms; write-busy release 1,000 ms; READ/WRITE total 1,500 ms; SYNC total
1,000 ms. Nested waits cannot extend their enclosing total. These are support
limits, not guarantees that every SDHC card will complete within them.

Initialize with at least 80 deselected clocks at divider 128 (195.3125 kHz),
checked CMD0/CMD8, bounded ACMD41 with HCS, CMD58 OCR/CCS and CSD validation.
Accept SDHC with 512-byte block addressing and capacity up to 32 GiB; reject
SDSC, SDXC and MMC explicitly. Derive capacity from checked CSD, never a
nominal card label. Require enabled SPI CRC via CMD59, generate command CRC7,
and generate/check sector CRC16. Transfer divider four gives 6.25 MHz.
There is no software clock-divider register in this proposal.

READ uses CMD17. WRITE uses CMD24, checked data-response acceptance, bounded
busy release and successful CMD13 status before reporting success. SYNC
requires initialized media, bounded busy release and successful CMD13.
It promises only protocol completion/status, not crash consistency or survival
of power loss. A failed or aborted write may already have changed the card;
the controller never promises rollback or retries automatically.

Presence removal invalidates READY, capacity and buffer validity immediately
after synchronization; active commands finish REMOVED. If idle, retain any
prior terminal result rather than overwrite it. Reinsertion never resumes an
old command and always requires INIT. RESET deasserts CS, stops CLK low,
invalidates the buffer and requires INIT. If it interrupted BUSY, retain
DONE/RESET_ABORTED; otherwise clear DONE/ERROR. Whole-image/controller reset
clears controller state and pending results; neither reset physically powers
the card off or proves an interrupted write was undone.

Power-on/whole-image reset sets BLOCK and INDEX to zero and clears all state
flags except independently sampled PRESENT. BLOCK_BYTES remains 512.
Explicit RESET also sets BLOCK/INDEX to zero. Priority is global controller
reset, then detected removal during an active command, then explicit RESET,
then normal command progress; removal wins over a simultaneous successful
completion. No coincident reset/removal can publish a successful transfer.

CS is high and CLK low when idle/reset; DAT1/DAT2 remain high impedance.
Use clock enables, not a generated internal clock. Exact socket pin/polarity
constraints must be reconciled against the board before synthesis.

## 6. Execution and acceptance boundary

The driver polls, yields and returns through existing scheduling rules.
An SD wait does not renew, disable or exempt SYSTEM from the watchdog.
No new completion interrupt or hidden authority is introduced.

After ABI approval, local tests must cover address/direction/GT bounds,
all command transitions, parameter latching, sticky results, byte order,
128-word limits, no partial read exposure, no stale write replay, CRC and
status failures, each timeout, reset/removal in each phase and no DMA writes.
Native core tests must prove actual device requests and buffer transfers, not
only capability construction. SPI card-model tests precede synthesis or
physical testing; model passes are not card/board qualification.

References: [approved MMIO map](boot-services-artix-device-approval.md),
[board/controller proposal](../phase-2/wukong-v3-sd-ethernet-plan.md),
[agreed storage methods](../phase-2/sd-storage-abstraction.md).
