# Pocket CALL/RETURN — bounded simulator/RTL comparison

## Result: different register-return behavior

The same 24 authored instruction words executed in both engines through one
ordinary target CALL and one RETURN, without a reported fault.

| Registers | Caller before CALL | Callee before RETURN | Simulator after RETURN | RTL after RETURN |
|---|---|---|---|---|
| DR1–DR3 | 101–103 | 201–203 | 201–203 | 201–203 |
| **DR4–DR10** | **104–110** | **204–210** | **104–110** | **204–210** |

**The simulator restores DR4–DR10; this full-core RTL trial leaves the callee's
values in those registers.** This is a reproduced difference, not passing
simulator/RTL parity.

No engine, compiler, ISA, saved LUMP, Namespace assignment, live image, binding,
residency policy, transport or physical board was changed.

## Exact bounded program

Caller:

```text
IADD DR1, DR0, #101
...
IADD DR10, DR0, #110
MCMP DR0, DR0
LOAD CR1, CR6, #1
CALL CR1, #0
done:
BRANCH done
```

Callee:

```text
IADD DR1, DR0, #201
...
IADD DR10, DR0, #210
RETURNAL #4095
```

The omitted lines are the consecutive register/immediate pairs. The test
asserts every IADD encoding independently, and checks the RETURN word
`0x1F000FFF`. Both engines consume the **same caller and callee body arrays**.
There is no per-engine reassembly, instruction translation or alternate service.
The fixture also compares the actual observed target instruction streams.

SHA-256 of the complete caller body followed by the complete callee body,
including the unexecuted continuation branch, as little-endian words:

`ea6f27e14fce1b2c0a092a49e971e882cd0a5d35466bd71bed547f139e042192`

The mask keeps controlled capability registers; it does not select DR outputs.

## Observations and checks

- All ten pre-call and pre-return sentinels matched exactly in both engines.
- One target CALL and one target RETURN were observed in each.
- Simulator: the protected call frame was popped and its prior stack depth and
  STO restored. Execution reached the caller continuation.
- RTL: the caller continuation instruction became eligible for retirement
  after RETURN/cLoad's clocked effects, at observer cycle 403. No claim rests
  on RETURN telemetry alone.
- Caller CR5 and CR6 descriptors returned unchanged in each engine.
- Caller executable base/extent returned unchanged in each engine, using that
  engine's own address units and executable-view convention.
- Caller flags returned to N=0, Z=1, C=1, V=0 in each engine; callee flags had
  been N=0, Z=0, C=0, V=0.
- No Namespace-table or C-list write was observed in the RTL run.
- No IRQ or CHANGE instruction occurs in the compared target call interval.
  Trusted startup is separate.
- Finite limits belong only to test observers. Neither engine was modified,
  paused through a recovery hook, or given synthesized return results.

### Separate executable-view observation

The probe records, rather than hides, a capability-view difference:

- Simulator fixture activation begins with an RX executable view; ordinary
  RETURN reconstructs an X view from the protected caller E identity.
- RTL guarded startup begins with an X view; RETURN reconstructs an XR view.

The returned executable's identity and base/extent were checked within each
engine, but full permission-view parity is **not** established. This result
does not approve either view transition or grant additional authority.
Do not broaden the current register-return investigation into a general
capability/parity rewrite without separate review.

## Fixture and qualification boundaries

This is a same-instruction comparison, **not a same-complete-image comparison**.
Both fixtures use disposable memory and explicit local capability bindings.

- JavaScript uses the existing protected-Thread fixture, with a 512-word Thread
  and private minted caller/callee slots. Fixture activation is explicit.
- RTL uses an existing guarded startup fixture, a 256-word Thread, private
  64-word caller/callee LUMPs, an exact-image Boot binding and a 128 KiB local
  memory aperture. Target code is fetched normally. No debug CR/DR writes,
  forced NIA, retirement injection or host register restoration is used.
- Descriptor locations, GT versions, bootstrap and executable views are
  engine-local. They are not claimed bit-identical or interchangeable.
- The RTL fixture's initial complete private-image SHA-256 is
  `b76d9ad17bc8bb660a4870f90fb68f257a06796d4875dfb59772df75f6780278`.
- The RTL result is an Amaranth simulation of the current source, not a
  synthesized/installed bitstream or physical FPGA observation.

An initial RTL fixture attempt failed during bootstrap before target execution.
It lacked the explicit trusted-image/memory configuration used by the applicable
existing full-core reference test. The bounded comparison uses that reference
profile; the earlier setup failure is not classified as a target RETURN fault.

## What the documents establish

The maintained ISA RETURN description specifies protected continuation/flags,
capability clearing/keep rules and CR5/CR6 handling. No ordinary data-register
restore operation or configurable data-result mask was identified there.

The older general calling-convention tables in `docs/architecture.md` describe
DR1–DR3 as arguments/results and DR4–DR11 as callee-saved locals. A software
save responsibility is not by itself proof of an automatic machine restore.
Those general conventions also do not establish that Pocket's separately
reviewed caller-clobbered DR1–DR10 ABI is invalid.

The approved Pocket design explicitly assumes caller-clobbered DR1–DR10.
The observed RTL behavior can carry its proposed DR2–DR8 Text output; the
simulator's automatic restore prevents that output. That does **not** establish
which historical behavior the owner intends to retain, or prove the entire
Text formatter and caller are correct.

## Recommendation

**Retain the source API and the proposed register-based Text result for now.**
Do not introduce a heap result-slot ABI solely to accommodate the demonstrated
simulator behavior.

The next decision is whether to authorize a narrow simulator alignment review
and correction of ordinary CALL-return DR restoration against the intended
machine contract. Its scope must distinguish ordinary calls from Thread
suspension, IRQ restoration, capability masks and M-window registers, and must
identify callers relying on the older generic convention. It must not silently
change RTL or machine semantics.

No correction is implemented or approved by this report. The canonical Pocket
dependency and remaining compiler/arithmetic integration remain separate
blockers. The existing 426-word driver measurement is unchanged.

The follow-on [correction scope review](pocket-return-correction-scope.md)
identifies compiler preservation assumptions and an explicit old-behavior test.
It recommends qualification before deleting the restoration block, rather than
treating the small code edit as a low-impact change.

## Reproduce

```sh
node tests/simulator/probe_pocket_return.js
python3 -m pytest -p no:cacheprovider hardware/test_pocket_return_comparison.py -s -q
```

The Python test passes when the **documented difference is reproduced** and all
probe checks hold. It prints `RETURN COMPARISON: DIFFERENT, not parity acceptance`
and explicitly records `parity: false` and `physical_fpga_tested: false`.
Do not describe its successful completion as a passing parity or calculator test.
