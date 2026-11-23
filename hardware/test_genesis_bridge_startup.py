"""Offline Genesis launch and port-open checks; no board or HTTP connection."""
from types import SimpleNamespace
from unittest.mock import Mock

from hardware import wukong_bridge as bridge
from hardware.genesis_link import get_link


def test_genesis_attach_never_probes_flushes_or_imports_a_boot_image(monkeypatch):
    port = Mock()
    port._genesis_link = None
    monkeypatch.setattr(bridge, "_compute_expected_n_init",
                        Mock(side_effect=AssertionError("legacy Boot import")))
    assert bridge.select_bridge_protocol(port, "genesis") == ("genesis", b"")
    assert bridge.initialize_serial_protocol(port, "genesis") is None
    # Mock attributes materialize on access: require a real link here.
    from hardware.genesis_link import GenesisLink
    assert isinstance(get_link(port), GenesisLink)
    port.read.assert_not_called()
    port.write.assert_not_called()
    port.reset_input_buffer.assert_not_called()
    port.send_break.assert_not_called()


def test_genesis_port_opens_with_reset_control_lines_deasserted(monkeypatch):
    events = []

    class Port:
        def __init__(self, *, port, baudrate, timeout):
            assert port is None and baudrate == 57600 and timeout == 0.05
            self.dtr = self.rts = True

        def open(self):
            events.append((self.port, self.dtr, self.rts))

    monkeypatch.setattr(bridge, "serial", SimpleNamespace(Serial=Port))
    bridge.open_bridge_serial("TEST_PORT", 57600, "genesis")
    assert events == [("TEST_PORT", False, False)]


def test_legacy_port_open_keeps_existing_explicit_behavior(monkeypatch):
    constructor = Mock()
    monkeypatch.setattr(bridge, "serial", SimpleNamespace(Serial=constructor))
    assert bridge.open_bridge_serial("TEST_PORT", 57600, "legacy") is constructor.return_value
    constructor.assert_called_once_with("TEST_PORT", 57600, timeout=0.05)
