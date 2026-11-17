import pytest
from hardware.receiver_register_ports import validate_receiver_map


@pytest.mark.parametrize("evidence,inspection", [
    (0x40010000, 0x40010000), (0x40010000, 0x40010080),
    (0x40010001, 0x40010100), (0x40010000, 0x40010101),
    (0x1000, 0x40010100), (0x40010000, 0x80000000),
])
def test_invalid_map_is_not_silently_routed(evidence, inspection):
    with pytest.raises(ValueError):
        validate_receiver_map(evidence, inspection)


def test_explicit_nonoverlapping_map():
    validate_receiver_map(0x40010000, 0x40010100)
    validate_receiver_map(0x40010000, 0x40010100, 0x40010200)


@pytest.mark.parametrize("setup", [0x40010080, 0x40010100, 0x40010201, 0x80000000])
def test_setup_must_not_overlap_or_escape(setup):
    with pytest.raises(ValueError):
        validate_receiver_map(0x40010000, 0x40010100, setup)
