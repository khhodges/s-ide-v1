# Native `ide.threads.runNext` candidate

## Contract and authority

This is isolated source/test work, not a saved revision or installed service.
The sole public method is `runNext()` (selector 0), with no arguments.
DR1=0 means an empty list or one completed cooperative turn. Invalid state or
authority HardFaults. There is no idle conversion, retry, preemption or recovery.

Each locally bound copy has five private C-list entries:

| Row | Binding | Authority |
| --- | --- | --- |
| 0 | SELF | E |
| 1 | `ide.Controller.Thread` | permission-free local Thread GT |
| 2 | `ide.TurnState` | RW, distinct private instance state LUMP |
| 3 | `ide.TurnList` | L, immutable build-provisioned configuration LUMP |
| 4 | `ide.TurnListData` | R, the same configuration LUMP |

Separate R and L views respect native Church/Turing domain purity; an RL GT is
not legal. Both views must bind the exact same object and generation.

Before accessing state, the service compares row 1 exactly with current CR12.
Only that controller Thread may call this instance. The controller's normal
E binding to this service is its compile-time local instance-name resolution.
Two controllers may use the same source-level name but bind different local
copies/state/configurations. No caller-supplied instance GT or scratch CR5
reservation is used. These private bindings must not be exported to workers.
This is a bounded provisioned profile of the approved named-instance design,
not an implementation of general Amoeba Retrieve/Save or instance allocation.

State is a private ordinary 64-word LUMP: word 0 header, word 1 next cursor,
remaining data zero, row 0 SELF. Its allocator reserves the whole object;
it never aliases a caller heap. Initial cursor is zero. Configuration is an
ordinary LUMP with no executable methods, row 0 SELF, followed by N local
permission-free participant Thread GTs in order. Its header's 8-bit C-list
count is N+1, hence 0 <= N <= 254. The header is the sole count, not a second
mutable length. Provisioning must allocate enough words for header plus C-list
and keep it immutable while in use. Nonempty state requires cursor < N;
empty state requires cursor = 0. Invalid header/type/count/cursor faults.

The service loads participant row cursor+1 through ordinary capability LOAD,
stores the wrapped next cursor, and executes canonical `CHANGE CR1`. Native
LOAD/CHANGE supply authority, bounds, generation, type, permission and incoming
protected-frame checks; there is no alternative Thread-context representation.
A fault after cursor publication leaves that publication in place, never retries.
The whole configuration is trusted build input; unselected participant authority
is checked when selected, not silently skipped or eagerly activated.

Every worker has an explicitly provisioned permission-free controller GT in its
own executable C-list (`ide.Controller.Thread`). It loads this row and executes
ordinary CHANGE to yield. All GTs are local to the same Namespace; ordinary
CHANGE leaves CR15 unchanged. No cross-Namespace Thread reference is supported.
The controller's saved continuation resumes after the service CHANGE and its
RETURN resumes the Amoeba-style CALL. Worker RETURN only returns within that
worker; it never yields. A worker that does not CHANGE back does not complete
the turn. The next cursor has already advanced even during such a suspension.

CR1/CR7/CR8/CR9 and DR2..DR5 are service scratch under the existing CALL/RETURN ABI.
The method returns with a zero capability return mask and DR1=0. There is no
change to the existing register preservation rules.

## Evidence boundary

Tests provision disposable initialized Thread bodies, root sentinels, entry
frames and local GT bindings directly in memory before execution. This is not
an operational Mint/Amoeba initialization service. No saved LUMP, Namespace
design, prepared image, live binding, ISA/RTL or physical board is changed.
Hardware admission, deployment and operational initialization remain separate.

## Reproducible evidence and measured size

Run `node simulator/test_threads_run_next.js`. It compiles each executable
independently and steps the exact emitted words on the existing simulator:

- Empty, singleton, 2-, 3- and 7-participant rings, including cursor wrap.
- Two interleaved local instances with different controller/worker slots,
  lists, state objects and cursor progress. Even their inter-controller
  handoff uses compiled ordinary CHANGE, not host Thread selection.
- The 255-row configuration limit (254 entries repeating a local worker GT).
  This checks maximum indexing geometry, not a claim that 254 distinct Threads
  plus all service objects fit a particular Namespace's slot budget.
- Nested worker CALL/RETURN, protected controller CALL/CHANGE frames, private
  heap markers and persistent DR10 turn counters.
- A bounded observation of a never-yielding worker: the worker keeps executing,
  while no controller CALL completes. This is non-return evidence, not proof
  of eventual termination or a watchdog.
- Worker root RETURN faults instead of yielding; even an explicitly E-granted
  worker cannot call the controller's private instance.
- NULL, stale, wrong-type and permission-bearing participants; corrupt cursors,
  configuration headers, stale state, missing rights and invalid entry frames.
  Tests assert actual native fault types and diagnostic reasons, with no
  implicit retry or successful idle result. Authored HARDFAULT is encoded as
  INVALID_OP with an EXPLICIT_FAULT diagnostic, not a fabricated new fault code.
- The existing `ide.ForwardCaller` unresolved named CALL shape binds using the
  API extracted from the candidate's actual embedded bytes. Fresh compilation
  against that API emits the same `0x17040021` instruction. The localized
  binder output also executes a cooperative turn in a disposable controller.

Measured candidate: **40 code words** including method table and compiler
epilogue, **5 C-list words**, **64 words (256 bytes)** code-only allocation,
**1024 words (4096 bytes)** with full embedded API and source. These are not
interchangeable size claims. The private state reserves **64 words**; the
configuration reserves the smallest power-of-two LUMP that fits its header and
N+1 C-list entries (64 words for N <= 62, 128 for N <= 126, 256 otherwise).
Source-free API-only allocation measures **512 words (2048 bytes)** using
`Builder.embedSelfDefinition(candidate.lump.words, candidate.api, '', 0)`.
No source-free derivative is installed by these tests.

Operational initialization must provision the controller's local instance
binding, private state/configuration views, participant entries and each worker's
explicit controller-return authority. It must enforce same-Namespace placement,
geometry, configuration immutability and same-object R/L views. The fixture
does these once before execution, not through a live Mint or Amoeba service.
Saved-design integration and exact-RTL/physical qualification remain review
gates, not evidence supplied by this simulator test.

The aggregate runner registers the focused evidence as `threads-run-next-tests`,
but its global sync preflight currently reports pre-existing suites without
matching workflows. The new suite has both registrations. Use the dedicated
`threads-run-next-tests` workflow to run all the focused checks independently
of that unrelated preflight, or `npm run test:threads-run-next` for the native
service tests alone. The pre-existing
`test_change_one_gt.js` does not reach its CHANGE checks in this checkout: its
boot setup faults with `PRIVATE_METHOD: CALL dispatch entry is private/zero`.
The new disposable tests do not depend on that boot fixture. A whole-tree
capability-source scan also reports unrelated archived/generated sources;
the targeted candidate capability-source check passes. Neither legacy cleanup
nor a live UI/boot-image qualification is part of this isolated change.
