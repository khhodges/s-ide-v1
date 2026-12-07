# RETURN caller-preservation qualification — results

## Outcome

**The proposed global correction is not qualified yet. Stop before changing
RETURN.** The tests confirmed both risks identified in the
[scope review](pocket-return-correction-scope.md):

1. Identical protected RAM and architectural register/control state can produce
   different RETURN results depending on an optional JavaScript diagnostic shadow.
2. The legacy PetName frontend emits callers whose live values depend on the old
   restoration when the target clobbers DR4–DR10.

Four characterization tests passed by reproducing these differences. This is
**not** four successful correctness or parity qualifications.

No simulator, compiler, RTL, existing test expectation, saved LUMP, Namespace,
binding or physical board was changed. Only a new isolated test and review
documentation were added.

## Check 1 — same machine state, different shadow

The test uses the caller and callee instruction words retained in
`tests/simulator/probe_pocket_return.js`, the existing protected-Thread fixture,
and real fetched CALL and RETURN instructions.

Both runs have exactly the same complete RAM digest, live CRs/DRs, flags, PC and
STO immediately before the target RETURN. The test also checks that they execute
the same instruction-word sequence.

The only intervention is removing the matching diagnostic CALL record from
the second run's JavaScript `callStack`. It does not edit protected Thread
words, code, live registers, flags or STO. The original root record remains.
There is no host call to `_execReturn`, forced continuation or output restoration.

| Result after target RETURN | Shadow present | Shadow absent |
|---|---|---|
| DR1–DR3 | 201, 202, 203 | 201, 202, 203 |
| DR4–DR10 | 104–110, caller values | 204–210, callee values |
| Caller CRs, PC, flags and STO | Same restored context | Same restored context |
| Fault | None | None |

Complete pre-RETURN RAM SHA-256:

```text
da224aa5f0132f19c9be8b527fe1cb4ee9c1851e94152179e31d0898b5b477f0
```

**Established:** ordinary data-register RETURN behavior in this valid fixture
depends on state outside the protected machine image.

**Not established:** a particular real save/reload, bridge reconnect, suspended
Thread or second-FPGA operation loses that shadow. Those lifecycles were not run.
This is not a physical time/space-portability qualification or failure claim.

## Checks 2–4 — compiled callers with live values

These use the real lower-level `compilePetName` frontend. The generated caller
body is installed unchanged in both copies of a disposable protected-Thread
fixture. Its `Abacus` capability row is explicitly bound **only inside the
fixture** to a native Add stand-in:

- compute DR1 = input DR1 + input DR2;
- deliberately clobber DR4–DR10 with 704–710;
- execute normal RETURN with mask 4095.

This is **not** the saved Abacus implementation, a production binding,
public compiler admission or Pocket service execution. No clobber metadata is
injected into the frontend. The purpose is to expose the preservation assumption
found in the source, not to accuse an untested saved callee of violating its ABI.

For each caller, the first pre-RETURN complete architectural snapshot is equal
between runs, as is the entire executed instruction-word sequence. Later data
divergence is allowed and measured; the test does not restore values on the host.

| Caller | Calls | Expected retained value | With shadow | Without shadow |
|---|---:|---:|---:|---:|
| `keep = 37; answer = 2 + 3` | 1 | `keep = 37` | 37 | **705** |
| `prior = 2 + 3; answer = 7 + 11` | 2 | `prior = 5` | 5 | **705** |
| `keep = 37; answer = (2 + 3) + (7 + 11)` | 3 | `keep = 37` | 37 | **705** |

| Expression answer | Expected | With shadow | Without shadow |
|---|---:|---:|---:|
| `2 + 3` | 5 | 5 | 5 |
| `7 + 11` after storing the prior result | 18 | 18 | 18 |
| `(2 + 3) + (7 + 11)` | 23 | 23 | **722** |

The nested case loses an intermediate value across the later call, not merely
an unused variable. Its final answer is wrong in the shadow-absent run.

Each run verifies matching CALL/RETURN counts, the original root shadow depth,
DR0 zero, successful caller continuation, restored CR5/CR6, flags and STO, and
absence of a fault.

### Exact generated caller identities

SHA-256 is over little-endian emitted body words, including the final HALT.
Observation stops before that HALT rather than treating a halted test as a fault.

| Caller | SHA-256 |
|---|---|
| One call | `b12887c49dd8d648e2d4ae85f78e123976fb4a5226a036bafd758340535d9458` |
| Earlier result | `5f69460a1ea8bf21f28e1d23630c76409f39440dbdac91f168b427ac4f6f230d` |
| Nested | `3934cba90753129f1f9c8b9bf7fd74087cb7376511519080a0a7e33a5d796ee9` |

## Consequence for the correction

The tiny size of the RETURN edit does not define its semantic impact. Removing
automatic restoration globally without resolving caller preservation could
expose silent wrong results in callers like these.

This does not require replacing `Display(name) → Text` with a heap-buffer API.
It requires an explicit machine/calling-convention decision and demonstrated
software preservation where a caller invokes a clobbering target.

The existing reviewed heap-first direction applies: any required spill storage
belongs in explicitly arranged Thread CR5 workspace, not resident DATA or new
per-value RW capabilities. That is a design constraint, not authorization to
allocate workspace or alter compiler output in this review.

A software callee-saved convention is also possible where the callee actually
implements it. These tests do not select a new universal ABI.

## Boundary and remaining evidence

The agreed stop condition was reached: caller preservation is a wider dependency
than deleting the RETURN replay block. No correction or compiler rewrite follows
automatically from this result.

Not run here:

- a production Abacus/SlideRule/Pocket binding or the public compiler pipeline;
- a hypothetical corrected engine: the second run uses the existing engine's
  shadow-absent path, not a patched implementation;
- DR11–DR15/M-window qualification;
- new Thread CHANGE, LAMBDA, IRQ, fault-denial or Lazy-resumption regressions;
- the full repository suites, a new RTL comparison or physical FPGA work;
- a rebuild or new size measurement of the Pocket driver.

Task #4160 and the calculator/FPGA milestones remain incomplete.

## Reproduce

```bash
node --test tests/simulator/test_pocket_return_qualification.js
```

Expected: four passing **characterization** tests, with JSON evidence containing
`qualified: false`. Passing means the documented dependencies were reproduced,
not that ordinary RETURN semantics or calculator portability are accepted.
