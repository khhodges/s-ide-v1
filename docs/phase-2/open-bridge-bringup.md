# Temporary open bridge connection mode

The owner approved removing bridge connection security for the two-board test
on 2026-11-24, including an unknown second PC and an unidentified board.

**Internet exposure:** anyone who can reach this IDE can submit bridge/control
requests. Do not describe the temporary routing labels as authenticated board
identities. Pairing, saved grants, bearer tokens and HTTPS-only enforcement are
not required in this mode. HTTPS certificate verification remains the default
when an HTTPS URL is used; HTTP is also accepted.

## Connect

Open **Wukong → Connect bridge**, choose the port and the protocol matching the
bitstream already installed, and copy the generated PowerShell command.
Leave Board UID blank for an unidentified board. There is no pairing step or
five-minute expiry. The command downloads the current standalone bridge first.
No new command can change the bridge script already saved on another PC.

For a manually downloaded **v30 or newer** bridge:

```powershell
py -3.13 "$bridge" --port COM4 --protocol ucv4 --ide "https://lab.cloomc.org"
```

Use the address of the IDE running the updated server. A published IDE still
running older code can continue rejecting connections until it is republished.
Never assume editing the development server updates the published site.

**UCV4 remains a passive PowerShell console monitor**, not the Genesis remote
control transport. Genesis requires its matching installed bitstream and an
explicit `--protocol genesis`; choosing a protocol never installs a bitstream.
This connection change does not qualify either board or add per-board runtime
state to the IDE's existing single-active-target implementation.

## What stays in place

- FPGA capability checks and memory protection.
- Correct serial framing and protocol selection.
- Command/session routing, acknowledgments and stale-response checks. These
  prevent accidental cross-delivery; they are not authentication.
- Image integrity, format and installation-state checks.
- Authentication for unrelated IDE, compiler and bitstream-build operations.

## Restore security after the physical test

**Status (2026-12-09): Restored.** `BRIDGE_SECURITY_DISABLED` in
`shared/bridge_connection_policy.py` has been set back to `False`. Pairing,
bearer token authorization, HTTPS-only enforcement, and verified board UID
binding are active again.

To pick up the restored policy on physical hosts, restart/re-publish the IDE
and download the standalone bridge again on **both** PCs. The standalone
download embeds the same policy source. Existing open-bridge downloads keep
their embedded policy until replaced; saved credentials have not been deleted
or silently renewed. The UI reads the server policy and returns to its paired
flow automatically.

Restoration is an explicit step after physical testing, not something software
can infer from two bridge heartbeats.
