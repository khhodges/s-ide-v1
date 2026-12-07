# Pocket — historical keyboard/private-stack design

> The replacement [v1 native execution contract](pocket-v1-execution-contract.md)
> specifies the owner-approved named-value implementation direction, including
> all six review clarifications.
> Do not inherit the historical public stack API, lifecycle or status assignments.

> **Superseded public API.** The current direction is
> [Pocket v1 API and possible v2 extensions](pocket-api-v1-v2.md): named Set/Get,
> value-returning arithmetic and Display. The keyboard/stack methods and the
> prohibition on Set/Get below are historical, not current requirements.
> Reusable Decimal10 algorithm analysis does not make the old state layout,
> statuses or key transitions the new implementation contract.

**Design only; not executable, compiled, saved, bound or initialized.**
This is the consolidated Pocket contract. The
[source outline](../../simulator/cloomc/Pocket.cloomc) retains fourteen explicit
unimplemented bodies. The [R1 specification](r1-typed-values.md) defines stored
values; the [native boundary](pocket-native-value-boundary.md) defines validation
and register transfers. This document resolves the remaining calculator choices.
These are proposed implementation decisions for owner review, not execution evidence.

## 1. Ownership and lifetime

One explicitly prepared Pocket reservation belongs to one Thread session.
Preparation initializes X/Y/Z/T to canonical checked Decimal10 zero, Entry empty,
Entering=false, LiftOnEntry=true and Count=0, exactly once. No public Init method
is added. Opening source, inspecting state, Display, CALL, resume and ClearAll
must not repeat preparation. Reuse requires an explicit fresh-session lifecycle,
not detection of zeroed RAM or a hidden current-instance registry.

CR5 remains the active Thread Heap. CALL/RETURN never selects another CR5.
Private names restrict source access, not hostile same-Thread memory access.
Calls must be serialized; no independent recursive or concurrent instance use is
specified. Different trust domains need separately qualified Threads.
No independent resident application DATA GTs, per-register RW GTs or new
capabilities are introduced.

### Symbolic storage, not an allocated layout

The compiler must reserve and bounds-check these nonoverlapping regions inside
the explicit Thread reservation; this design assigns no concrete offsets:

| Region | Logical capacity |
|---|---|
| X/Y/Z/T | Four checked two-word Decimal10 values: eight words |
| Entry | At most 18 digit characters, optional point and optional minus |
| Flags | Entering and LiftOnEntry, each canonical Bool |
| Count | One raw U32, not a rounded Decimal10 |
| Work A/B/R | Three arrays of 209 unpacked decimal digits, each digit one U32 |
| Control scratch | 32 U32 cells for indices, exponents, carry, lengths, CRC and candidate flags |
| Candidate state | Eight numeric words, 20 ASCII character cells, two flags and Count |

Entry has a length and 20 character cells in a fixed internal DigitBuffer.
Its length is bounded 0–20; unused cells are zero. Entering=false requires an
empty Entry; Entering=true requires the grammar below. Work arrays and candidate
state are transient scratch, not extra calculator registers or trusted caches.
The deliberately simple scratch ceiling is 691 U32 words (2,764 bytes):
627 digit words + 32 control + 32 candidate words (including Entry length). It excludes persistent state
and any compiler spills; final emitted liveness/layout must prove the bound or
report that preparation cannot fit. No actual reservation is made here.
Constants, character codes, CRC polynomial and masks remain immutable artifact
material or encoded immediates, never mutable constant tables in the Heap.

## 2. Entry and display

### Entry contract

Digit accepts raw U32 0–9. Any other value returns status 1 without state change.
Starting entry first builds a candidate Entry and applies stack lift only if
LiftOnEntry=true. X remains the previous numeric value while Entry is active.
An initial decimal point creates `0.`; an initial digit creates that digit.
Thereafter digits append literally, including leading/trailing zeros.
At most 18 digit characters are accepted, including any inserted leading zero;
the nineteenth returns status 2. One optional point and one optional leading
minus give a maximum of 20 characters. A repeated point succeeds as a no-op.
There is no exponent entry, deletion, locale punctuation, whitespace or plus key.

ChangeSign toggles the leading minus while entering. Textual `-0` and `-0.`
are valid transient Entry text; conversion produces canonical positive numeric
zero. Entry never contains only a sign or only a point. The compiler must check
buffer length, digits, point count, sign placement and flag canonicality before
using it. Structurally malformed internal state Hard Faults, not status 1.
These raw control cells have no continuous ECC monitoring or all-corruption
detection claim.

Conversion removes point/sign, interprets the exact digit integer N and number
of fractional digits f as sign × N × 10^(-f), then rounds once as below. No
host parser is used. Input capacity is intentionally narrower than Decimal10's
full exponent range: EEX is not part of v1.

### Display contract

Display returns Entry literally while entering, including zeros and trailing
point; otherwise it formats checked X:

- Zero is `0`.
- For scientific exponent -3 through 9 inclusive, use ordinary fixed notation,
  insert required zeros and remove trailing fractional zeros and an empty point.
- Outside that interval, use one leading digit, optional fractional digits with
  trailing zeros removed, uppercase `E`, explicit exponent sign and exactly two
  exponent digits. Example: `-9.999999999E+99`.
- Never add a positive mantissa sign, spaces, grouping, locale syntax or ellipsis.

Formatted X is at most 16 characters; Entry at most 20. Text is returned by
value as three checked R1 Strings plus raw length, as specified in the boundary
document. Never truncate to seven characters or return a Heap pointer. Display
does not parse/commit Entry, modify X, change flags or Count, or maintain duplicate
display state.

## 3. Complete state transitions

Let S=(X,Y,Z,T,Entry,Entering,LiftOnEntry,Count).
`v` means parsed/rounded Entry when active, otherwise checked X.
The tables describe successful transitions; normal failure preserves every
persistent component of S. Candidate scratch and architectural NZCV may change.

| Method | Successful numeric transition | Entry / lift after success |
|---|---|---|
| Digit, DecimalPoint | On first entry only, if lift=true: Y=old X, Z=old Y, T=old Z; X unchanged | Candidate text active; lift=false |
| Enter | X=v, Y=v, Z=old Y, T=old Z | Empty, inactive, lift=false |
| Add | X=old Y + v, Y=old Z, Z=old T, T unchanged | Empty, inactive, lift=true |
| Subtract | Same drop, X=old Y − v | Empty, inactive, lift=true |
| Multiply | Same drop, X=old Y × v | Empty, inactive, lift=true |
| Divide | Same drop, X=old Y ÷ v | Empty, inactive, lift=true |
| ChangeSign | Inactive: negate X, keeping zero canonical; active: text sign only | Preserve active/lift state |
| ClearEntry | X=checked zero; Y/Z/T unchanged | Empty, inactive, lift=false |
| ClearAll | X/Y/Z/T=checked zero | Empty, inactive, lift=true |
| Swap | X=old Y, Y=v; Z/T unchanged | Empty, inactive, lift=true |
| RollDown | X=old Y, Y=old Z, Z=old T, T=v | Empty, inactive, lift=true |
| Display | No persistent changes | No changes |
| Advance | Count=old Count+1, returned raw U32 | No calculator changes |

All methods except Advance preserve Count. ClearAll does not reset it.
Advance at 0xFFFFFFFF returns status 6 and preserves Count. Test maximum before
addition so modular wrap cannot occur. It increments exactly once, independent
of calculator keys, decimal rounding or displayed precision.

When entering, numeric operations first convert Entry in scratch, then perform
the operation on that Decimal10 operand. This is an explicit input-conversion
rounding followed by arithmetic rounding, not a claim of fused exact text
arithmetic. Enter/Swap/RollDown also convert before changing state. If parsing,
range checking or arithmetic fails, retain the original Entry text, Entering,
lift flag, X/Y/Z/T and Count; do not prematurely end entry or drop the stack.

## 4. Numeric algorithms using the existing ISA

This is an algorithm specification, not CLOOMC implementation or reliance on
overloaded Number operators. All arithmetic stays inside Pocket.

### Common representation and rounding

Unpack a validated Decimal10 into sign, ten decimal digits and signed scale
q=E−9, so value=sign × M × 10^q. Digit arrays contain integers 0–9, least
significant first, plus separate sign/scale/length. Strip high zeros; exact
zero always produces canonical checked positive zero.

For a nonzero exact coefficient, retain its ten most significant digits,
right-padding with zeros when shorter. The first discarded digit is guard;
sticky is whether any later digit/remainder is nonzero. Increment the retained
coefficient iff guard>5, or guard=5 and (sticky or retained low digit odd).
Propagate decimal carry; a carry past ten digits normalizes to 1000000000
and increments E. Check exponent **after rounding**. Rounded E>99 gives status 4;
rounded E<−99 gives status 5. No subnormals, saturation, infinity or silent
flush-to-zero. A value just below the minimum may round to 1E−99 and succeed;
an exact cancellation to zero is success, not underflow.
Generate canonical signs/BCD and a fresh CRC only for valid new results.

### Add and subtract

For nonzero operands, choose q=min(qA,qB); place each ten-digit M into A/B at
index qOperand−q, filling other positions with zeros. Scale differences are at
most 198, so each exact aligned coefficient has at most 208 digits. For equal
signs add from low to high with explicit decimal carry; at most 209 result
digits. For opposite signs compare lengths then digits from high to low,
subtract smaller magnitude from larger with explicit borrow, and use the
larger sign. Subtract flips the effective right-operand sign before this
procedure. Equal opposite magnitudes give zero. Round only the exact result.
Do not discard a small operand before subtraction: that loses cancellation
information. Zero operands bypass alignment with canonical result handling.

### Multiply

Schoolbook ten-by-ten digit convolution yields at most 20 exact digits at scale
qA+qB; result sign is XOR of operand signs, except canonical zero. For each
digit product a×b use bounded repeated addition (at most nine additions);
accumulate and propagate base-ten carry. No machine multiply is required.
Normalize then round the exact 20-digit product once.

### Divide

Check v=0 first, including 0/0: status 3. Nonzero denominator and zero numerator
give canonical zero. Compare mantissas: let r=0 if MA≥MB, otherwise -1.
Normalized quotient exponent is EA−EB+r. Start numerator MA if r=0, otherwise
10×MA; divisor MB. Repeated subtraction produces the first quotient digit
1–9 and a remainder less than MB. Multiply remainder by ten and repeat for
ten retained digits plus one guard digit (11 quotient digits total).
Each digit takes at most nine subtractions. Sticky is final remainder≠0.
Use ties-to-even and final range checking as above. Arrays hold exact decimal
integers, so neither a >32-bit mantissa nor 10×remainder is forced into one DR.

### Machine mapping and limits

| Work | Existing instructions / technique |
|---|---|
| Heap digits, loops | DREAD/DWRITE CR5 indexed forms; bounded indices and BRANCH |
| Addition, decimal carry | IADD; compare with 10, subtract 10 and record carry as a U32 |
| Subtraction, decimal borrow | MCMP/ISUB; branch immediately and record borrow explicitly |
| BCD unpack/pack | BFEXT/BFINS and SHL/SHR with explicit cross-word movement |
| ×10, quotient digits | Digit-array shift, not overflowing binary-word multiplication |
| CRC polynomial recurrence | Shift/mask, bit comparison and conditional add/subtract of each known polynomial bit |
| Reject validation | Branch to existing HARDFAULT pseudo-instruction |

No ADC, machine divide, floating point, host Math or new ISA instruction is
required. Decimal carry/borrow are software variables: BFEXT/BFINS clear C/V,
so never rely on a carry flag surviving extraction. Signed exponents fit in
small signed integers; negative immediates use subtraction from DR0, not
unencodable negative IADD immediates. Unroll or branch as existing encodings
permit; emitted branch reach and scratch bounds still require verification.
This is ISA feasibility analysis, not timing, compiler or FPGA qualification.

## 5. Value calls, normal errors and faults

The [boundary document](pocket-native-value-boundary.md) fixes the proposed
Pocket-local register convention and DR1 statuses 0–6. Numeric stored values and
any explicitly declared Decimal10 transfers use word0/word1 in DR2/DR3;
type/check/canonical validation precedes consumption or caller storage.

The fourteen-method public key interface does **not** currently declare a
Decimal10 argument or a numeric-X accessor. Do not silently create Set/Get,
expose X/Y/Z/T, or claim a source facade can import/export arbitrary named
numbers through methods that do not exist. With this interface a caller may,
for example, resolve its own named U32 digit for Digit, store Advance's U32
return under its own name, or store Display's Text result. Supporting named
numeric expression input/output later needs an explicit reviewed method
contract, not by-reference access hidden in the compiler. The two-word numeric
convention governs internal lowering and declared typed fixtures meanwhile.

Normal error codes: 1 invalid Digit input, 2 Entry capacity, 3 division by zero,
4 rounded numeric overflow, 5 rounded numeric underflow, 6 Count overflow.
DR1=0 means success; no result registers are usable on nonzero DR1.
Validate all Decimal10 operands consumed or copied by a transition before
stores. A discarded old value need not be interpreted merely to overwrite it;
ClearAll is not a repair/recovery guarantee.
Check/type/canonical failures and malformed internal control state take native
Hard Fault, never a normal numeric status. Escape is opaque, not numeric.

Expected errors are detected in candidate scratch before persistent stores.
Successful commits are ordinary multiword stores and can tear on interruption
or hardware faults. There is no atomicity, rollback, retry, repair or recovery
promise. CRC protects only consumed typed pairs: 64/64 single-bit and
1,981/2,016 double-bit patterns detected, 35 double patterns missed. Neither
control cells nor all torn mixtures are covered by that claim. This is not
authentication or adversarial same-Thread isolation.

## 6. Acceptance matrix — expected, not executed

Every mutable test snapshots all persistent state, not just Display.
Inspection uses a read-only test/debug view, not new public register access.

| Case | Required observation |
|---|---|
| Fresh session / reopen / resume | Initialize once; inspection and continuation preserve bytes |
| 1,2,Enter,3,Add,Display | Text `15`; X=15, Y/Z/T=0; Count unchanged |
| Repeated Enter | Duplicate v and lift old Y/Z correctly; next digit replaces X without lift |
| New digit after arithmetic | Lift old result exactly once; subsequent digits do not lift |
| Point twice, leading zeros, CHS twice | Literal bounded Entry; repeated point and double sign reversible |
| Eighteen / nineteenth digit | Eighteen accepted; nineteenth status 2, every persistent byte unchanged |
| Display sign/point capacity | Entry length 20 survives as 7+7+6; unused chunks checked empty |
| ClearEntry / ClearAll | Specified lift flags; Count preserved; next digit follows flag |
| Swap / four RollDown calls | Exact register movement; four rolls restore numeric stack |
| Active entry and Divide by zero | Status 3, active text and entire prior state retained |
| Arithmetic order | 10 Enter 3 Subtract → 7; 20 Enter 4 Divide → 5 |
| Carry / borrow / cancellation | 9999999999+1→1E+10; 1000000000−1→999999999; a−a→canonical zero |
| Half-even ties | 1+5E−10→1; 1.000000001+5E−10→1.000000002 |
| Full precision / cancellation | Different scales and near cancellation compared against exact decimal oracle |
| Division sticky | 1/3→0.3333333333; 2/3→0.6666666667; exact termination has sticky=false |
| Range and rounding boundary | Max×10 status 4; min÷10 status 5; post-round edge into minimum accepted |
| Active Entry numeric failure | Rounded input and operation failure do not commit Entry or drop stack |
| Display format | 0, -3/9 cutovers, -4/10 exponents, signs, ±99, trailing zeros |
| Text framing | Lengths 0/7/8/14/15/16/20/21 at ABI fixture; reject 22 and inconsistent padding |
| Advance | 0→1; FFFFFFFE→FFFFFFFF; next status 6 unchanged; keys never increment |
| Typed validation | All type/check/canonical fixtures, wrong type, reserved tags and opaque Escape |
| Fault injection | Actual rejected native branches never reach commit/return; disclose CRC misses |
| Register liveness | Real CALL/RETURN transfers result DRs with software caller preservation |
| Read-only inspection | No preparation, writes, reset, binding, execution or output effect |

Range/rounding fixtures can seed checked private state in an isolated test
reservation; they need not be enterable through the deliberately smaller key
buffer and do not authorize edits to a live instance. Native fixtures must
exercise native instructions, not call a host oracle as implementation.

## 7. Precise prerequisites and stop point

1. Compiler: recognize private tuples, Decimal10, bounded DigitBuffer and Text;
   reject ellipses as unimplemented. Assign symbolic reservation/spills explicitly,
   enforce source visibility and bounds without claiming machine isolation.
2. Lowering: emit native CRC/type/canonical checks, actual Hard Fault branches,
   local digit loops, pack/round logic, status-before-commit and staged stores.
   No existing Number operator or external service is presumed to supply these.
3. Calls: declare DR clobbers/results, preserve live caller values in software,
   validate returned typed/Text values and derive CR keep masks from actual use.
   DR11–13 remain excluded; no hidden DR snapshot or automatic CR5 switching.
4. Session preparation: explicit selected instance, sufficient CR5 extent,
   canonical zero initialization once and serialized ownership; actual preparation
   and compiler relocation remain separate approval/implementation work.
5. Evidence: isolated native validation first, then decimal algorithms and state
   transitions, then exact emitted artifact review. Codec evidence is only
   offline format evidence. No saved Pocket binary, portable deployment,
   Namespace binding, simulator calculator run or physical qualification exists.

**Stop for review here.** No implementation, saved-library change, standalone
heap.counter change, Namespace assignment or hardware action follows from this
design. This is not HP35 conformance or proof of virtualization of time/space.
