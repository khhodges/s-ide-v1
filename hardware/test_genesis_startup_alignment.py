"""Bounded receive-only startup tests. No UART, HTTP or live backend."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from hardware import wukong_bridge as bridge
from hardware.genesis_link import (
    GenesisLink, STARTUP_PREFIX_LIMIT, STARTUP_FRAME_LIMIT, STARTUP_TIMEOUT,
    get_link, preserve_link_on_reopen,
)
from shared.genesis_framing import Decoder, Frame, FrameError, encode
from shared.genesis_image import frame as command


def link(*, align=True):
    now = [0.0]
    port = Mock()
    result = GenesisLink(port, startup_alignment=align, clock=lambda: now[0])
    return result, port, now


def no_transmission(port):
    for name in ("write", "flush", "reset_input_buffer", "reset_output_buffer", "send_break"):
        getattr(port, name).assert_not_called()


def test_defaults_stay_strict_and_valid_quiet_start_is_unchanged():
    strict, port, _ = link(align=False)
    assert strict.startup_aligned and not strict.startup_alignment
    strict.feed(encode(Frame.application(65)))
    assert strict.drain_application() == b"A"
    with pytest.raises(FrameError):
        strict.feed(b"\x7e\x7e")
    assert strict.decoder.failed
    no_transmission(port)


def test_default_rejects_the_actual_mid_frame_capture_prefix():
    strict, port, _ = link(align=False)
    with pytest.raises(FrameError, match="Unframed"):
        strict.feed(bytes.fromhex("01 01 31 7e 7e 01 01 30 7e"))
    assert strict.decoder.failed
    no_transmission(port)


def test_every_initial_offset_and_chunk_boundary_in_escaped_device_traffic():
    previous = encode(Frame.reply(0x7e7d0102, 0, 0, 4, 0x7d7e7d7e))
    following = encode(Frame.application(126)) + encode(Frame.application(125)) + encode(Frame.event(4, 9))
    assert len(previous) <= STARTUP_FRAME_LIMIT
    for start in range(len(previous)):
        raw = previous[start:] + following
        for split in range(len(raw) + 1):
            receiver, port, _ = link()
            receiver.feed(raw[:split])
            receiver.feed(raw[split:])
            assert receiver.startup_aligned and not receiver.decoder.failed
            assert receiver.startup_discarded == (len(previous) - start if start else 0)
            assert receiver.drain_application() == b"~}"
            assert receiver.latest_event == (4, 9)
            assert receiver.reply is None  # An old reply admits no command.
            no_transmission(port)


def test_live_capture_pattern_preserves_complete_suffix_byte_by_byte():
    # The physical capture began inside APP('1'), followed by this suffix.
    text = b"02030405060708|CALL_RETURNED\nFR1|0102030405060708|"
    raw = bytes.fromhex("01 01 31 7e") + b"".join(encode(Frame.application(b)) for b in text) + b"\x7e\x01"
    assert len(raw) == 256
    receiver, port, _ = link()
    for byte in raw:
        receiver.feed(bytes([byte]))
    assert receiver.startup_aligned and receiver.startup_discarded == 4
    assert receiver.drain_application() == text
    # The bounded capture ended in a header; subsequent live bytes finish it.
    receiver.feed(b"\x01Z\x7e")
    assert receiver.drain_application() == b"Z"
    no_transmission(port)


@pytest.mark.parametrize("prefix", [b"", b"\x01", b"\x01\x7e", b"\x01\x7e\x7e\x01\x01"])
def test_commands_and_break_are_blocked_until_complete_frame(prefix):
    receiver, port, _ = link()
    receiver.feed(prefix)
    for op in (0, 1, 2, 3, 4, 5):
        # The guard runs before command serialization/transport.
        with pytest.raises(FrameError, match="alignment pending"):
            receiver.exchange(bytes([0, 0, 0, 0, op]), epoch=0, timeout=1)
    with pytest.raises(FrameError, match="alignment pending"):
        receiver.recover_receive()
    assert receiver.pending is None and receiver.reply is None
    no_transmission(port)


def test_alignment_does_not_authorize_an_old_reply_or_application_lookalike():
    receiver, port, _ = link()
    receiver.feed(b"\x7e" + encode(Frame.reply(123, 3, 0, 4, 7)))
    assert receiver.startup_aligned
    assert receiver.reply is None and receiver.pending is None
    receiver.feed(b"".join(encode(Frame.application(b)) for b in b"CS\x04\0\0\0\x07"))
    assert receiver.drain_application() == b"CS\x04\0\0\0\x07"
    assert receiver.reply is None
    no_transmission(port)


@pytest.mark.parametrize("bad", [
    b"\x7e\x02",                      # Bad version, no scanning ahead.
    b"\x7e\x01\xff",                  # Bad kind.
    b"\x7e\x7e\x7e",                  # More than one ambiguous initial flag.
    b"\x01\x7ex",                     # Partial tail lacks separate next opening.
    b"\x01" * (STARTUP_PREFIX_LIMIT + 1),
    b"\x7e\x01\x01\x7d\x00",          # Invalid escape.
    encode(Frame.command(9, command(0, 0))),  # Host-only frame.
])
def test_bad_first_candidate_latches_failure_without_scanning_to_good_frame(bad):
    receiver, port, _ = link()
    with pytest.raises(FrameError):
        receiver.feed(bad + encode(Frame.application(65)))
    assert receiver.decoder.failed and not receiver.startup_aligned
    with pytest.raises(FrameError):
        receiver.feed(encode(Frame.application(66)))
    with pytest.raises(FrameError):
        receiver.exchange(command(0, 0), epoch=None, timeout=1)
    no_transmission(port)


def test_first_frame_wire_limit_is_fail_closed(monkeypatch):
    receiver, port, _ = link()
    # Keep the real production decoder strict; this white-box fake isolates
    # the independent raw acquisition budget if decoder sizing ever changes.
    monkeypatch.setattr(receiver.decoder, "feed", lambda _: [])
    with pytest.raises(FrameError, match="First receive frame"):
        receiver.feed(b"\x7e" + b"\x01" * STARTUP_FRAME_LIMIT)
    assert receiver.decoder.failed
    no_transmission(port)

def test_maximum_initial_tail_is_allowed_without_extending_the_bound():
    receiver, port, _ = link()
    receiver.feed(b"x" * (STARTUP_PREFIX_LIMIT - 1) + b"\x7e" + encode(Frame.application(65)))
    assert receiver.startup_aligned and receiver.startup_discarded == STARTUP_PREFIX_LIMIT
    assert receiver.drain_application() == b"A"
    no_transmission(port)


@pytest.mark.parametrize("method", ["exchange", "recover_receive"])
def test_command_attempt_after_idle_deadline_latches_without_writes(method):
    receiver, port, now = link()
    now[0] = STARTUP_TIMEOUT
    with pytest.raises(FrameError, match="timed out"):
        if method == "exchange":
            receiver.exchange(command(0, 0), epoch=None, timeout=1)
        else:
            receiver.recover_receive()
    assert receiver.decoder.failed
    no_transmission(port)


@pytest.mark.parametrize("prefix", [b"", b"\x01", b"\x7e", b"\x7e\x01\x01"])
def test_startup_deadline_on_idle_or_partial_input_never_transmits(prefix):
    receiver, port, now = link()
    receiver.feed(prefix)
    now[0] = STARTUP_TIMEOUT
    with pytest.raises(FrameError, match="timed out"):
        receiver.feed(b"")  # Main UART loop checks empty reads too.
    assert receiver.decoder.failed
    with pytest.raises(FrameError):
        receiver.feed(encode(Frame.application(65)))
    no_transmission(port)


def test_deadline_does_not_resume_or_fault_native_work_after_alignment():
    receiver, port, now = link()
    receiver.feed(encode(Frame.application(65)))
    now[0] = 100000
    receiver.feed(b"")
    receiver.feed(encode(Frame.application(66)))
    assert receiver.drain_application() == b"AB" and not receiver.decoder.failed
    no_transmission(port)


@pytest.mark.parametrize("bad", [b"x", b"\x7e\x7e", b"\x7e\x02"])
def test_runtime_corruption_is_never_resynchronized(bad):
    receiver, port, _ = link()
    receiver.feed(b"\x01\x7e" + encode(Frame.application(65)))
    assert receiver.startup_aligned
    with pytest.raises(FrameError):
        receiver.feed(bad)
    assert receiver.decoder.failed
    with pytest.raises(FrameError):
        receiver.feed(encode(Frame.application(66)))
    no_transmission(port)


def test_reopen_or_reinitialize_cannot_rearm_or_clear_a_failed_link():
    before, after = SimpleNamespace(), SimpleNamespace()
    receiver = get_link(before, startup_alignment=True)
    receiver.feed(b"\x7e\x01\x01A\x7e")
    with pytest.raises(FrameError):
        receiver.feed(b"x")
    assert preserve_link_on_reopen(before, after) is receiver
    assert get_link(after) is receiver and receiver.decoder.failed
    with pytest.raises(FrameError, match="new link"):
        get_link(after, startup_alignment=True)


def test_explicit_initializer_does_not_read_write_flush_or_reset(monkeypatch, capsys):
    port = Mock()
    port._genesis_link = None
    monkeypatch.setattr(bridge, "_compute_expected_n_init",
                        Mock(side_effect=AssertionError("legacy Boot import")))
    bridge.initialize_serial_protocol(port, "genesis", startup_alignment=True)
    receiver = get_link(port)
    assert receiver.startup_alignment and not receiver.startup_aligned
    assert "commands blocked" in capsys.readouterr().out
    port.read.assert_not_called()
    no_transmission(port)


@pytest.mark.parametrize("protocol", ["auto", "ucv4", "legacy"])
def test_option_requires_explicit_genesis_before_opening_a_port(monkeypatch, capsys, protocol):
    monkeypatch.setattr(bridge, "serial", SimpleNamespace())
    monkeypatch.setattr(bridge, "requests", SimpleNamespace())
    monkeypatch.setattr("sys.argv", ["bridge", "--protocol", protocol, "--genesis-startup-align"])
    with pytest.raises(SystemExit) as exc:
        bridge.main()
    assert exc.value.code == 2
    assert "requires --protocol genesis" in capsys.readouterr().err
