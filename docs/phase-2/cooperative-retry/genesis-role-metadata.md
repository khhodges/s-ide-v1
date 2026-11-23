# Genesis runtime role metadata

This is a local implementation status, not synthesis or physical-board
qualification. No saved application is changed by preparing this metadata.

## One approved operation, exact image and configuration

The existing Genesis whole-image command remains the authorization boundary.
It carries the selected Namespace base and explicit SYSTEM/SR Namespace slots
along with the exact 128 KiB image. The slots are configuration, not names
inferred from binary contents. They do not require another approval.

The install API accepts `namespace_base`, `system_slot`, `sr_slot`,
`source_image_base64`, `artifact_sha256`, the existing board/session selection,
and `genesis_approved: true`. Both role slots are mandatory. START retains the
confirmed READY configuration; a request that changes its root or role
selection is rejected without queuing a command.

The bridge derives metadata again from those exact image bytes and selected
slots before any serial operation. The command identity includes the root
selection and both role slots as well as the image digest, so different
configurations of the same bytes remain distinguishable.

## Payload order

In framed Genesis BEGIN, the CSI3 header is followed by these six u32 words,
all little endian:

1. Root Namespace GT word 0.
2. Root Namespace byte base.
3. Root Namespace authority word.
4. Boot.Thread entry GT.
5. SYSTEM Namespace slot.
6. SR Namespace slot.

The 32-byte SHA-256 digest follows, then exactly 131,072 image bytes. The
framing codec and FPGA ingress both check this expanded length. The historical
four-word payload is not compatible with this candidate. No wire negotiation
or fallback is provided.

## RAM validation and runtime matching

After hashing received RAM, the V2 metadata validator retains the root, entry,
epoch and role selectors. It validates the selected tail-table descriptors and
resident executable headers against the same Namespace extent. Each role must
select a distinct entry at slot 3 or above, within the selected table, with a
local sealed descriptor, a valid sequence, an in-bounds resident body and
nonempty code within its declared limit. Namespace Word 3 is only a cache token
and is not authority; a nonzero value does not reject the role.

The runtime executable view uses the selected slot and descriptor sequence,
the code base immediately after the LUMP header, and the header's code-word
limit. Fixed-width words are concatenated explicitly into the 96-bit view.
Later sideband changes cannot replace the accepted selectors.

Once the admitted image reaches READY, while execution is held, these checked
views provision the protected runtime origin matcher. Its Namespace, code and
Thread inputs come from the core, not application MMIO arguments. M-object
reads use the qualified SYSTEM/SR result. Existing capability checks on writes
are unchanged. Image replacement, epoch loss and failed admission invalidate
runtime role authority.

Historical Boot-only, unframed fixtures may omit both roles through the
validator's explicit `require_roles=False` mode. Framed Genesis admission sets
`require_roles=True`; neither missing roles nor selectors with discarded upper
bits can silently acquire authority.

## Open integration boundary

The server and bridge command paths now carry explicit role selections.
There is still no identified production IDE caller of `genesis-install` that
supplies these values from the selected image configuration. Automatic role
sourcing is therefore **not complete**. Do not guess standard slot numbers,
scan for executable-looking entries, or call the API support a completed IDE
workflow.

There are two different preparation paths to keep separate:

- The Development Image workbench currently uses
  `server/development_image_prepare.py` and the legacy 64 KiB UART profile.
  Its `image-api.ts` caller does not invoke Genesis.
- The native boot-image generator in `server/boot_image.py` already emits
  Namespace V2 bytes. Its configuration and Namespace selection path is
  distinct from that legacy workbench.

Neither inspected path records explicit SYSTEM/SR role assignments for the
Genesis command. Connecting a caller therefore requires choosing which image
configuration owns those assignments, not guessing slots from executable
headers or replacing the legacy preparation format implicitly.

This path also does not establish the production native SYSTEM assignment and
Lazy Load service connection, safe reclamation/reuse, synthesis, timing or
physical-board acceptance. Those remain separate unfinished parts of the
final-form bitstream task.

## Focused checks

`hardware/test_genesis_role_metadata.py` compares host and RAM validation,
including relocated Namespace extents, malformed role descriptors/headers,
nonzero cache tokens, retained selectors, exact executable views, missing roles
and invalid high selector bits.

The existing production-image test checks real framed byte reception, RAM
hashing, READY provisioning, START, core execution and failed replacement.
Its disposable program now loads an R capability for the M object and retires
an actual DREAD. The first image assigns the executing slot to SYSTEM; the
second assigns that slot to SR. The read must replace a sentinel with the
actual core M-register word, including CR6.M set by CALL. Both roles completed
this check in the production top.

Native installer tests separately exercise receiver installation and
wrong-executable denial. These are distinct tests, not a claim of a fully
integrated production Lazy Load run.
