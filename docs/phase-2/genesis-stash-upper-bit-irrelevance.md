# Offline proof for the nine remaining stash bits

## Result and limits

The nine previously unresolved startup obligations, `stash.words[13:21]`, are
**observationally irrelevant in the frozen emitted-source design**. A bounded
dependency certificate establishes this from the existing read-back model,
independently of whether a synthesized register name exists.

The resulting source-startup accounting is:

| Disposition | Bits |
| --- | ---: |
| Source-correspondent physical `FDRE` cells with explicit zero INIT | 54 |
| Source bits proved unable to affect any explicit observation | 9 |
| Remaining source-startup obligations | 0 |

**This does not claim 63 physical zero INIT values.** The nine irrelevant bits
need no physical startup-value assertion. It also does not establish whole
synthesized-design behavioral equivalence, timing closure, physical fit,
implementation or release acceptance. The final-form bitstream task stays open.

The prior task card was cancelled after its bounded work had ended. This next
step was performed directly in response to the owner's “Next”; no cancelled
task was reopened and no vendor session was repeated.

## Evidence chain

- Frozen corrected export:
  `705a042c1562082c4d2de2a6205196091c71a6eb2260364c44a56a164235a6be`
- Existing emitted-source read-back model:
  `8e85da6af91fa9530315f7fd51143477cd8ab05562c5c429eaf56f810324a4ef`
- Previously inspected checkpoint:
  `da18134e33de9d053c4f46df82b64a62885074460a87c3ddcf08a4962330f89f`
- Unmodified vendor inspection receipt:
  `db97153cd4649175ec0264d67d719ca24bcf71e0cfa9ea523a72b32fc93be837`

The local checker verifies the source and model hashes against the earlier
successful read-back comparison and hash-pinned inspection obligations. Each
target bit is cross-checked against the model's actual backing-register Q bit.
The previous 54-cell source-origin report is retained and hash-referenced.

The original automatic vendor receipt still reports 26 direct mappings and 37
unresolved under its original matcher. The separate source-origin review still
records 54 verified and nine unresolved at that stage. Neither historical
report was overwritten to present a later interpretation as a vendor result.

## The finite dependency proof

The entire affected source cone contains **three arithmetic cells**:

| Cell | Operation | Potentially affected result bits |
| --- | --- | --- |
| `$sub$verifier.v:61031$12451` | subtract | 13–32 |
| `$add$verifier.v:61032$12452` | add | 13–33 |
| `$add$verifier.v:61033$12453` | add | 13–33 |

The source stash register has 22 bits. Its nine upper bits have only the
subtraction as a consumer. The subtraction result feeds the two additions.
Downstream selection consumes only the additions' **low 13 bits**.

For signed or unsigned binary addition/subtraction, changing an operand bit
at position `k` changes its integer value by a multiple of `2**k`. The result's
bits below `k` therefore cannot change. This includes the actual sign extension
between the subtraction and additions.

The certificate conservatively propagates all possible influence at and above
each affected index; it does not assume a particular runtime value or carry.
Starting from the nine bits, it reaches **71 bits** across the three cells,
ending at **42 unconsumed result bits**. There are no other affected consumers.

The checker indexes **every cell input/inout connection** in the frozen module
and checks all top output/inout ports and preserved/debug-marked nets.
It rejects missing port directions and inconsistent arithmetic port widths.
Any affected non-add/subtract cell, observable port or preservation/debug marker
blocks the proof. Thus it cannot silently ignore memory operations, state
controls, assertions or unsupported logic.

The exploration is limited to at most **16 arithmetic cells and 256 bits**.
Exceeding either limit fails instead of widening the work automatically.

## Validation

Ten focused tests passed:

- Each of the nine real upper bits independently, and all nine together.
- The adjacent real **bit 12** as a negative control: the restricted proof
  correctly rejects it because its influence reaches the live selector.
- Added consumer, top-output alias, preserved/debug observation, unknown
  operation, malformed widths/directions and finite-bound failures.
- Exhaustive small-operand checks of the arithmetic property for signed and
  unsigned operands with unequal operand widths and wider/narrower results.

The certificate and executable checker are retained under
`generated-artifacts/genesis-init-qpin-inspection-2026-11-24/`:

- `stash-irrelevance-proof.json`
- `prove_stash_irrelevance.py`
- `test_stash_irrelevance.py`

No new source, RTL, constraints or read-back model was generated. No source or
checkpoint was changed. No remote connection, vendor run, implementation,
bitstream generation or board operation was performed.

## Interpretation

The absence of the nine candidate cells is **consistent with** this independently
demonstrated source irrelevance; absence was not the proof. The certificate
does not reconstruct the vendor's exact optimization history or waive separate
source-to-synthesized-design equivalence requirements.

This closes the narrow source-startup question for those bits. It does not
authorize implementation, physical optimization, placement/routing,
bitstream/MCS generation, installation, activation or hardware programming.
