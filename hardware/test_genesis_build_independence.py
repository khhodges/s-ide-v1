"""Compare the actual production RTL, not a substitute/minimal wrapper."""
import hashlib

import pytest
from amaranth.back import rtlil

from hardware.gen_rtlil import install_elaboration_caches
from hardware.guarded_build_profile import GENESIS_NAME, build_inputs
from hardware.wukong_top import ChurchWukongXC7A100T
from hardware.test_genesis_runtime_image import image


def test_production_export_is_independent_of_whole_image_and_legacy_payloads(monkeypatch):
    import hardware.wukong_top as legacy

    install_elaboration_caches()
    hashes = []
    for raw in (image(37, 7, 256), image(81, 19, 512)):
        words = list(__import__("struct").unpack("<32768I", raw))
        # Exercise the legacy module inputs that previously generated image
        # initialization ROMs, not just a changing test label.
        monkeypatch.setattr(legacy, "WUKONG_DEMO_NAMESPACE", words[:1024])
        monkeypatch.setattr(legacy, "WUKONG_SELFTEST_WORDS", tuple(words[4096:4352]))
        monkeypatch.setattr(legacy, "WUKONG_NUC_PROGRAM", tuple(words[4098:4100]))
        kwargs, record = build_inputs(GENESIS_NAME)
        assert not {"runtime_image_words", "expected_boot_guard",
                    "fault_boot_binding"} & kwargs.keys()
        assert not {"imageSha256", "expectedBootGuard", "image"} & record.keys()
        top = ChurchWukongXC7A100T(**kwargs)
        ports = [top.clk, top.rst_n, *top.led, top.uart_tx_pin, top.uart_rx_pin,
                 top.sd_cs_n, top.sd_clk, top.sd_mosi, top.sd_miso,
                 top.sd_card_detect_n]
        text = rtlil.convert(top, ports=ports, name="church_wukong_xc7a100t",
                             emit_src=False)
        hashes.append(hashlib.sha256(text.encode()).hexdigest())
    assert hashes[0] == hashes[1]


def test_genesis_profile_cannot_silently_accept_a_preloaded_image():
    kwargs, _ = build_inputs(GENESIS_NAME)
    with pytest.raises(ValueError, match="excludes"):
        ChurchWukongXC7A100T(**kwargs, expected_boot_guard=0)
