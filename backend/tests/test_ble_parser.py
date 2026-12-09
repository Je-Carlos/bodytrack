import pytest

from app.ble import decode_packet


def packet(flags, weight=16480, impedance=485, unit=2):
    return (
        bytes([unit, flags])
        + bytes(7)
        + impedance.to_bytes(2, "little")
        + weight.to_bytes(2, "little")
    )


def test_complete_stable_with_impedance():
    p = decode_packet(packet(0x22))
    assert p is not None
    assert p.weight_kg == 82.4
    assert p.stable is True
    assert p.removed is False
    assert p.impedance_ohm == 485


def test_kg_exact_division():
    p = decode_packet(packet(0x20, weight=16000))
    assert p.weight_kg == 80.0


def test_weight_only_no_impedance_flag():
    p = decode_packet(packet(0x20))
    assert p.impedance_ohm is None


def test_unstable():
    p = decode_packet(packet(0x00))
    assert p.stable is False
    assert p.removed is False


def test_removed():
    p = decode_packet(packet(0xA0))
    assert p.removed is True


@pytest.mark.parametrize("value", [0, 3000, 65535])
def test_invalid_impedance(value):
    p = decode_packet(packet(0x22, impedance=value))
    assert p.impedance_ohm is None


@pytest.mark.parametrize("data", [b"\x02", bytes(12), bytes(14)])
def test_wrong_length(data):
    assert decode_packet(data) is None


def test_pounds_exact_factor():
    p = decode_packet(packet(0x20, weight=18000, unit=3))
    assert p.weight_kg == pytest.approx(180 * 0.45359237)


def test_unknown_unit_has_no_weight_but_flags_still_parse():
    p = decode_packet(packet(0xA4, weight=0, impedance=0, unit=0x06))
    assert p.weight_kg is None
    assert p.removed is True
    assert p.stable is True
    assert p.impedance_ohm is None


def test_unknown_unit_stable_has_no_weight():
    p = decode_packet(packet(0x20, unit=0))
    assert p.weight_kg is None
    assert p.stable is True
