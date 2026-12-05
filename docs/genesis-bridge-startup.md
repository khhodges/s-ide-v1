# Connecting the Genesis bridge to an already transmitting board

Bridge v34 adds the explicit `--genesis-startup-align` option. It requires
`--protocol genesis`. Without it, the strict fresh-stream behavior is unchanged.

Use the option only when deliberately attaching to a board that is already
transmitting framed output. It does not install, start, reset or query the board.
It does not authorize an image or establish a current epoch.

## Receive-only startup acquisition

The host may receive the tail of an application, event or reply frame when it
opens a serial handle. The largest legal device-to-host frame is a REPLY:
13 unescaped bytes including version/kind, conservatively at most 28 wire bytes
including escaping and boundaries.

The option permits at most one initial partial tail, limited to 27 wire bytes
including its closing delimiter. That delimiter must be followed immediately by
the separate opening delimiter used by this protocol. An initial boundary is
held for one byte to distinguish a complete frame's opening from an old frame's
closing followed by the next opening. Repeated empty frames are not accepted.

The first candidate frame goes through the existing strict decoder. Its raw
wire length is also bounded to 28 bytes; a host-only COMMAND is rejected. There
is no search for a second candidate after an invalid first candidate.
Acquisition must complete within five seconds of link creation. Idle reads and
command attempts check this observer deadline. Expiry latches a host receive
failure; it is not a native execution timeout and sends nothing to the board.

No serial command, including QUERY, can be written before a complete device
frame validates. Explicit receive recovery cannot send BREAK or QUERY while
startup acquisition is pending. The validated frame is retained and handled
normally; any unmatched old reply remains unable to confirm a new command.

When acquisition succeeds, the bridge prints the number of initial bytes
discarded. This prefix is incomplete evidence, not a validated frame or an
authentication proof. Application records cut by attachment must not count as
complete test evidence.

## After acquisition

The same decoder remains in use with all existing version, kind, escaping,
length, command attribution and epoch checks. Later corruption latches failure.
The bridge does not automatically resynchronize, retry, flush, reset, install,
START or deliver a Lazy payload.

Reopening a serial handle preserves the same link, deadline and failed state.
Calling the initializer again cannot rearm acquisition on that link.
Read-only alignment does not make an old image READY or authorize START.

## Operator sequence

1. Stop any existing bridge process owning the serial port.
2. Obtain and verify the v34 standalone bridge before launching it.
3. Keep the existing FPGA configuration and RAM program unchanged.
4. Launch with the existing explicit board label, baud and IDE URL, adding
   `--genesis-startup-align`.
5. Wait for `startup alignment acquired` and its discarded-byte count.
6. If acquisition fails, stop. Do not retry board commands through that link.

The ordinary strict mode is still appropriate for a known fresh, quiet stream.
The new option does not require or perform a power cycle.

## Offline regression scope

The startup suite covers every starting offset and chunk split in escaped
device traffic, the physical capture pattern, retained application bytes,
pre-acquisition write/BREAK guards, malformed first candidates, byte and idle
time limits, unmatched replies, runtime corruption, and state preservation on
reopen. The download suite exercises the bundled standalone script without
repository imports, live HTTP or a serial device.

These tests qualify host behavior only. A physical free-running Lazy trial
still requires exact image/packet/session/epoch evidence and native return and
worker-progress records.
