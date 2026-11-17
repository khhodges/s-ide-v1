# Saved SR inspection-view inventory

16 November 2026. Read-only audit of the explicitly named workspace copies.
This is not an audit of a published image or of the user's browser selection.
No saved design, binding, LUMP or hardware was changed.

## Finding

The available saved copies do **not** yet represent the agreed consolidated
Boot.Services design (now a 32-slot planning budget). They cannot be treated as the admitted input for
native cross-Namespace inspection.

| Saved copy | Table slots | Saved self-entry | Declared Threads | SR slot |
|---|---:|---|---|---:|
| Boot.Services | 64 | Boot.NS | Boot.Thread at 2, 256 words | 9 |
| AliceMallory.Application | 64 | Boot.NS | Boot.Thread at 2; Thread.2 at 11; Thread.3 at 12; each 256 words | 23 |

Boot.Services still contains the separate hardware device rows, ide.PkVerify
and ide.MintCleaner. Neither copy declares the reciprocal peer Namespace by
its agreed name. Both copy metadata records identify the design profile as
ascending; this is not certification of a compiled physical layout.

These observations do not rescind the user's earlier approvals. In particular,
the approved 32-slot Boot.Services planning budget, Artix7 grouping, consolidated Mint and removal
of PassKeys remain the target. Do not adopt these older rows as new requirements,
overwrite historical copies, or infer that the live app uses these exact files.

The selected saved files are Git-ignored by `/server/lumps/design-drafts/`.
Editing only those files would not produce a version-controlled candidate.
This observation does not establish how the discrepancy arose.

A separate [tracked binding-review candidate](sr-inspection-binding-review.json)
now records the approved target requirements, hashes of these observed inputs,
and unresolved bindings. It is deliberately **not importable** as a Namespace
design and is not a completed slot layout. No source copy was overwritten.

## Minimum table/Thread inspection inventory from those declarations

| Namespace | Required view | Declared object words | Native binding established by this audit? |
|---|---|---:|---|
| Boot.Services | Namespace table | 256 in saved copy; 128 for approved 32-slot planning budget | No |
| Boot.Services | Boot.Thread | 256 | No |
| AliceMallory.Application | Namespace table | 256 in saved copy | No |
| AliceMallory.Application | Boot.Thread | 256 | No |
| AliceMallory.Application | Thread.2 | 256 | No |
| AliceMallory.Application | Thread.3 | 256 | No |

These are six required views of existing objects, **not six additional LUMPs
or six approved new Namespace slots**. Two Boot.Thread names in different
Namespaces are distinct roots, not duplicate rows to remove.

For each declared 256-word Thread, the proposed inspection reads header word 0,
indicator word 17, and capability homes in words 244–255. These are requirements,
not verified runtime geometry. The actual frame range remains unknown until the
native header/indicator and chain are validated.

This is only a starting inventory. It does not establish completeness of
capability-bearing storage, maintenance-grant confinement, asynchronous-writer
exclusion or live cache coverage. Neither a metadata name nor a matching local
slot establishes native Namespace identity or an authorized R binding.

## Reproducible evidence

```
python3 scripts/audit_sr_root_views.py \
  --boot-copy server/lumps/design-drafts/copies/37c6f22c3540415885135de72f3a9ba1 \
  --application-copy server/lumps/design-drafts/copies/4f5a2e9f240c40908c902ca3ab79fbb7 \
  --output generated-artifacts/sr-root-inspection/inventory.json
```

Observed: `BLOCKED_NATIVE_BINDINGS`, six table/Thread view requirements,
eight findings, intentional exit status **2**. The report records SHA-256
digests of the exact design bytes. It never emits a native-ready verdict.

The tool does not import the live server, select a latest/default copy, write
saved inputs or use an identity map to implement native inspection. Its tests
cover Namespace-qualified duplicate names, invalid local slots, wrong copy
selection, unresolved extents, legacy slot counts and output/input alias safety.

## Required reconciliation before native binding

The user selected the tracked candidate as the working baseline. See
[native binding reconciliation](sr-native-binding-reconciliation.md) for the
active-root routing test, support-view accounting and the approved 32-slot budget.

1. Complete the tracked review candidate's slot/service/view inventory,
   preserving the historical copies and their evidence.
2. Resolve reciprocal Namespace references and the relevant Thread membership
   without using equal slot numbers as cross-Namespace identity.
3. Map SR's object-bounded R views to actual admitted objects in the candidate's
   execution context. Account for every view in the layout; do not create
   hidden aliases or automatically expand the slot count.
4. Establish the actual physical table order, extent and address units before
   using SR's current descending lookup.
5. Exercise native field guards and complete reference coverage on that exact
   candidate. Keep the existing alias diagnostic blocked until a native fix
   or a justified exact-image exclusion actually addresses it.

This audit does not complete Gate R, installation, or MakeInformM's completed
local-binding proof. It identifies a concrete saved-design reconciliation
dependency rather than inventing usable native bindings.
