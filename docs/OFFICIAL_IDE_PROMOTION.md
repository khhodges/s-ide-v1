# Saved work on the official IDE

The development workspace and the official IDE are separate environments.
Publishing code is not promotion of saved Namespace designs.

## Promote saved designs

1. In the development Namespace Designer, select a **saved named Namespace**.
2. Choose **Promote saved designs**, then **Export selected design and dependencies**.
   The export includes referenced peer Namespaces, exact selected LUMP binaries,
   matching catalog records, and retained source companions.
3. On the official IDE, open Namespace Designer and **Promote saved designs**.
4. Choose the exported JSON file. Review the Namespace names, file changes,
   replacements, and unfinished entries.
5. If replacing existing design records, explicitly confirm the listed replacements.
6. Choose **Confirm import to official IDE**. Wait for the durable-save confirmation.
7. Close the dialog and select the imported Namespace.

Export and review are read-only. Import does not recompile, bind, prepare an
executable image, install memory, start execution, or program an FPGA. An
unfinished selection stays unfinished.

Packages are authenticated by this project's configured IDE session-signing
key. Editing the downloaded JSON invalidates its signature. Both environments
must use the same configured project signing key; never send a key through chat.
Existing binary or catalog identity conflicts are rejected, not silently
replaced. Existing catalog history/classification is retained for identical
dependencies.

## Durable official saves

The official site's saved LUMP catalog, canonical binaries, source companions,
and Namespace design documents are backed by App Storage. Development uses its
own workspace files and does not automatically write the official library.

The server restores the official saved library before admitting library
requests. Changes are saved to a verified immutable snapshot before a successful
write is confirmed. The current-snapshot pointer uses a conditional storage
generation check, so an overlapping deployment cannot silently overwrite a
different server's changes.

If durable saving fails after a local change, the IDE reports that distinction
explicitly. **Do not repeat the edit or publish.** A later library read attempts
to finish the pending durable save; conflicting remote changes require operator
reconciliation rather than automatic overwriting.

This storage scope does not include hardware sessions, bridge credentials,
build-server working directories, FPGA toolchains, or a claim that prepared
images and historical build-review collections have been promoted.

## Publishing the feature

Publish the main IDE after testing. Do not remove the deployment exclusion for
all development drafts: the deliberate export/review/import flow replaces that
unsafe implicit promotion. Once the new code is live, promote the chosen pair
through the official-site dialog and verify the saved selections before
preparing an image.
