import pytest

from biometric_otp.modes import get_profile, validate_demo_otp
from biometric_otp.security import generate_numeric_otp, hash_otp, verify_otp


def test_generate_numeric_otp_length_and_digits():
    code = generate_numeric_otp(6)
    assert len(code) == 6
    assert code.isdigit()


def test_mobile_random_otp_only_uses_enterable_digits(monkeypatch):
    bounds = []

    def highest_digit(bound):
        bounds.append(bound)
        return bound - 1

    monkeypatch.setattr("secrets.randbelow", highest_digit)
    code = generate_numeric_otp(6, max_digit=5)
    assert code == "555555"
    assert bounds == [6] * 6
    validate_demo_otp(code, get_profile("mobile"))


@pytest.mark.parametrize("otp", ["123456", "12345", "１２３４５６", "12a450"])
def test_mobile_rejects_unenterable_codes(otp):
    with pytest.raises(ValueError, match="exactly 6 digits from 0 to 5"):
        validate_demo_otp(otp, get_profile("mobile"))


def test_computer_accepts_all_decimal_digits():
    validate_demo_otp("906123", get_profile("computer"))


def test_hash_and_verify_round_trip():
    hashed = hash_otp("202512")
    assert verify_otp("202512", hashed) is True
    assert verify_otp("000000", hashed) is False


def test_hex_roundtrip_preserves_salt_and_digest():
    hashed = hash_otp("123456")
    restored = hashed.from_hex(hashed.to_hex())
    assert restored.salt == hashed.salt
    assert restored.digest == hashed.digest
