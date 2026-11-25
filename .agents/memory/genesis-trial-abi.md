---
name: Genesis trial ABI
description: Approved explicit pre-call relay ABI and consent boundary, including mailboxes, RelayWork, requester validation and register contracts.
---

The user approved this consolidated design on 2026-11-25. It supersedes earlier
unapproved numeric ABI drafts. It does not authorize implementation, compilation,
GT issuance, saved-design edits, image generation, publication or hardware work.

**Why:** The user selected a bounded explicit pre-call demonstration rather than
transparent resumption of a faulted Outform CALL, then approved the consolidated
interfaces and additional pending-operation record.

**How to apply:** Preserve original saved callers and tuple-store Amoeba. New
trial callers, service exports, startup continuations, C-list bindings, private
work/configuration geometry and fresh reservations require explicit selection.
Do not equate this design with executable qualification.

## Execution

**Startup qualification boundary:** The approved slot-2 flow describes service
dispatch, not a certified Genesis V2 initial-bootstrap mapping. Distinguish the
saved ascending entry convention, V2 initial admission, and SWITCH destination;
do not assume all three name the same Thread. Additional starter/service
contexts or physical remappings require separate approval.

**Why:** The consolidated review initially conflated saved-layout entry
numbering with the V2 bootstrap path. ABI approval explicitly left startup
selection unbound; it cannot certify that assumption or authorize a workaround.

**How to apply:** Show initial activation and later resume destinations
separately in the startup map. Do not silently add a duplicate Thread, revise
the ISA/RTL, or treat ascending fixture tests as V2 startup qualification.

### Approved starter/service refinement

The user approved separate V2 starter/service contexts on 2026-11-25, as startup
architecture only:

| Context | Initial role | Resume role |
|---|---|---|
| Boot Thread 1 | Starter validates Boot's initial state and SWITCHes to Application once | Remains suspended; no normal callback |
| Boot Thread 2 | Fresh loader receive-service continuation | After reply SWITCH, continues the next service iteration |
| Application Thread 1 | Separate valid V2 bootstrap continuation | Not activated in this Boot-rooted trial |
| Application Thread 2 | Dispatcher validates initial operation state and CHANGEs to the selected initial requester | Validates reply against RelayWork, then CHANGEs to its requester |
| Application requester Threads | Explicit trial caller continuations | Resume inside their original relay CALL after outbound SWITCH |

**Why:** Initial V2 admission and later SWITCH dispatch select different Thread
roles. Boot must yield before waiting for Application's first request, without
introducing a reciprocal CALL cycle or changing RTL.

**How to apply:** Map the saved Boot entry role to trial starter 1 and saved
SYSTEM role to trial service 2 explicitly, without modifying the originals or
reusing GTs silently. Application gains a separate context relative to its saved
three-Thread design; retaining a 256-word body would cost another 1,024 bytes,
but geometry and budget were not selected. Never alias two Thread contexts to
the same body. Declare all contexts before freezing/admitting the trial, and
recheck closed-trial requester uniqueness against the final map; this is not
permission for runtime Thread creation. Exact E-GTs, NIAs, generations,
remapped imports, binary adoption and allocation remain unapproved. Completion
and yielding between requester tests were not selected; do not invent a
scheduler, new Thread grant or automatic activation.

The user clarified that a standalone CLOOMC target with matched special
CALL/RETURN may execute indefinitely, with no external side-effect guard needed
to prevent endless execution. This permits an authored endless target loop; it
does not define a repeated loader-request policy, session rollover, or multi-
requester scheduling.

**Why:** The target's valid execution lifetime is independent of loader
request-ID sequencing and of whether another requester is scheduled.

**How to apply:** Do not impose a target return, success HALT or scheduler solely
to prevent infinite execution. Keep the trial's target contract explicit; if it
returns, follow its authored continuation, and if it loops, treat that as valid
target execution. Do not infer repeated load requests or requester switching.

Requester CALLs Relay.Request in its own Thread. Relay SWITCHes to Boot,
saving that Thread's actual continuation. Boot entry Thread 2 runs loader/SR,
publishes, completes inspection and acknowledges custody release, then commits
reply and SWITCHes to Application entry Thread 2. Its dispatcher validates the
reply against RelayWork and CHANGEs to the requester. Requester resumes inside
the same relay call, resolves its Application-local target, and returns CR1
with RETURNAL #2. Caller checks DR1 before its original target CALL.

No forged frames, PC rewriting, cross-Thread register copying or automatic
selection of Boot Thread 13. A returned rejection reaches caller error handling,
not the target CALL. Post-arm failure with custody held is not resumable
completion; no rollback, automatic retry or cleanup authority is implied.

## Closed-trial requester check

Freeze exactly two Namespace configurations; create no additional Namespace or
Thread contexts during the trial. Each allowed requester identity must identify
a valid Application Thread and no valid Thread in the other Namespace. Duplicate
non-requester entry identities are allowed.

LOAD identity-only references and EXACT-compare against protected CR12. These
references are separate from S grants and must match CR12's architectural form.
Derive selector 0 for configured Thread.2, 1 for configured Thread.3. Ignore
caller DR3 as identity proof. Unmatched/invalid identities fault before mailbox
writes or SWITCH. This is not general Namespace authentication.

## Mailboxes

Each is eight words. Application writes request; Boot writes reply.

| Word | Request | Reply |
|---|---|---|
| 0 | Operation 1: receive/install | Status |
| 1 | Nonzero request ID | Same request ID |
| 2 | Target selector | Same target selector |
| 3 | Derived requester selector | Same requester selector |
| 4–5 | Session low/high | Same session low/high |
| 6 | Reserved zero | Flags: bit 0 published, bit 1 custody released |
| 7 | Commit = request ID | Commit = request ID |

Targets: 0 Alice, 1 Mallory, 2 AliceDriver, 3 MalloryDriver, 4 ActorManager.
Selectors are configured bindings, not slots, GTs or grants.

Sole writer clears word 7, writes 0–6, then commits word 7. Reader copies a
snapshot between two equal nonzero commit reads matching word 1. One outstanding
request; increasing nonzero request IDs, no wrap within the configured session.
Success requires flags 3; returned pre-arm rejection has flags 0. Reject unknown
bits, malformed snapshots and correlation mismatches. Digests, addresses,
reservations and GTs come from trusted configured state, not mailbox data.

## RelayWork

One eight-word zero-initialized Application data object, private RW to trusted
relay/dispatcher code. Words: 0 state (0 idle, 1 pending), 1 request ID,
2 target selector, 3 derived requester, 4–5 session low/high, 6–7 reserved zero.

Publish pending state after filling fields. Dispatcher must match committed
reply against this record before CHANGE. Resumed relay clears pending only after
validating completion and preparing its success/error return.

This is operation metadata, not a second Thread-context store: no saved PC,
frames or register images. Placement/GT are not assigned. Raw storage is
16 mailbox words plus 8 RelayWork words = 24 words/96 bytes, excluding service
bodies and other work storage.

## Registers

| Method | Inputs | Outputs / return mask |
|---|---|---|
| Relay.Request | DR1 request ID, DR2 target, DR4/5 session; DR3 not trusted | DR1 status, CR1 local target E GT or NULL on returned failure; #2 |
| Loader Receive | DR1 request ID, DR2 target, DR3 derived requester, DR4/5 session from validated snapshot | DR1 status, DR2/3 ticket only on success; #0 |
| SR InstallLumpM | DR1 target, DR2/3 session, DR4 request ID, DR5/6 ticket | DR1 status, no capability output; #0 |
| Loader Release | DR1/2 session, DR3 request ID, DR4/5 ticket | DR1 status after acknowledged release; #0 |

Names describe logical methods; ordinals remain unassigned pending adopted
exports. DR1–DR15 are caller-saved except declared outputs. Private service
work holds transfer state needed across nested CALLs. This does not replace
automatic SWITCH/CHANGE preservation.

RETURN mask keeps current results, not caller snapshots. #2 keeps CR1; #0 clears
mask-controlled CRs. CR5/CR6 follow architecture; masks do not preserve M
authority. Local resolution uses configured Application references after
publication, never GT reconstruction from reply data.

## Status and installation

Returned codes: 0 success; 1 invalid request/ID; 2 invalid target; 3 wrong session;
4 no approved fresh reservation; 5 busy. These do not replace architectural
faults or turn post-arm failures into safe returns.

Boot derives exact artifact, digest and owned fresh reservation from trusted
configuration. SR checks frozen transfer identity, complete framing and verified
RAM, localizes under inspection and publishes through the selected four-word
descriptor view with seal last. Successful SR return completes inspection;
receiver custody remains held until Boot's separate Release succeeds.

### Iterative development goal

The user stated on 2026-11-25 that the objective is a working program-development
loop that improves with each code change: load the current image, test what
works, and report concrete results rather than waiting for a perfect build.

**Why:** The user prefers short feedback cycles over speculative completeness.

**How to apply:** Test the exact current artifact in the simulator first, report
the boundary between what loaded, what executed and what remains unbound, and
make the next smallest useful change. Keep physical loading distinct and require
explicit authorization for board operations.

### Later Amoeba target selection

On 2026-11-25 the user requested the latest compiled `ide.Amoeba` as the loop
target, superseding the earlier decision to leave the Genesis target unselected.
This conflicts with the approved target-selector table, which names Alice,
Mallory, their drivers and ActorManager only. The user then selected its `Start`
dispatcher method (selector 2 in the latest compiled API).

**Why:** The user explicitly changed the target choice to the latest compiled
Amoeba artifact. `Start` has non-returning dispatcher control flow, unlike a
target method that returns so the caller can repeat its CALL.

**How to apply:** Treat the current latest saved binary as the requested
reference; do not equate its similar current source file with those exact bytes.
`Start` itself loops through the configured Thread dispatcher and does not
normally return, so a caller would CALL it once rather than branch back after a
RETURN. Its entry/peer/Boot bindings and the change to the target-selector table
remain unselected. This does not authorize compilation, publication, GT
issuance or hardware work.

### Dual-Namespace software image build

The owner subsequently directed "make the image now" and clarified that "the
image is the dual namespace image we started with." This authorizes building a
separate software-image candidate from Boot.Services and
AliceMallory.Application, using the selected saved Amoeba and Start, rather
than further FPGA bitstream work or an unrelated standalone fixture.

**Why:** The owner explicitly rejected delaying the build and corrected the
meaning of "image." This supersedes the earlier no-image-generation boundary
for the separate candidate, not the no-install/no-board-operation boundary.

**How to apply:** Preserve the saved originals, build a private candidate and
report structural validation separately from executable readiness. A saved
front-table Namespace pair and a Genesis V2 image have different foundational
slot/table conventions; converting only the header cannot establish a valid
image. Preserve and document destination-local reference remapping, and never
substitute temporary fixture grants for the image's actual unresolved bindings.
