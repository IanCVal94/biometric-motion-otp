from biometric_otp.security import generate_numeric_otp, hash_otp, verify_otp


def test_generate_numeric_otp_length_and_digits():
    code = generate_numeric_otp(6)
    assert len(code) == 6
    assert code.isdigit()


def test_hash_and_verify_round_trip():
    hashed = hash_otp("202512")
    assert verify_otp("202512", hashed) is True
    assert verify_otp("000000", hashed) is False


def test_hex_roundtrip_preserves_salt_and_digest():
    hashed = hash_otp("123456")
    restored = hashed.from_hex(hashed.to_hex())
    assert restored.salt == hashed.salt
    assert restored.digest == hashed.digest
