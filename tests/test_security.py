import pytest

from qr_attendance import security as sec

SECRET = "s3cret"


def test_signed_token_round_trip():
    token = sec.make_token(SECRET, "A-1")
    assert token.startswith("QRA1:A-1:")
    parsed = sec.parse(token, SECRET)
    assert parsed.admission_number == "A-1" and parsed.signed is True


def test_forged_signature_is_rejected():
    with pytest.raises(sec.InvalidCode) as info:
        sec.parse("QRA1:A-1:000000000000", SECRET)
    assert info.value.reason == "forged"


def test_token_signed_with_another_secret_is_rejected():
    other = sec.make_token("different", "A-1")
    with pytest.raises(sec.InvalidCode) as info:
        sec.parse(other, SECRET)
    assert info.value.reason == "forged"


def test_a_signature_cannot_be_moved_to_another_student():
    token = sec.make_token(SECRET, "A-1")
    sig = token.split(":")[2]
    with pytest.raises(sec.InvalidCode):
        sec.parse(f"QRA1:A-2:{sig}", SECRET)


@pytest.mark.parametrize("raw", ["", "   ", "hello world", "QRA1:only-two", "QRA1:a:b:c", "QRA1::sig",
                                 "QRA1:../etc:abc", "http://example.com"])
def test_malformed_codes_are_rejected(raw):
    with pytest.raises(sec.InvalidCode):
        sec.parse(raw, SECRET)


def test_plain_admission_numbers_only_work_when_legacy_is_enabled():
    with pytest.raises(sec.InvalidCode):
        sec.parse("A-1", SECRET)
    parsed = sec.parse("A-1", SECRET, accept_legacy=True)
    assert parsed.admission_number == "A-1" and parsed.signed is False


def test_secrets_are_unique_and_long_enough():
    assert sec.new_secret() != sec.new_secret()
    assert len(sec.new_secret()) >= 32
