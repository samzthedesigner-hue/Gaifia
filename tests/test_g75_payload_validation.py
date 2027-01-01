import pytest

from gaifia.core import GaifiaError
from gaifia.g75_payload_validation import validate_untrusted_payload


def test_valid_payload_reports_bounded_shape_and_digest():
    result = validate_untrusted_payload({"facts": [{"x": 1}, {"x": 2}]})
    assert result.accepted
    assert result.node_count == 6
    assert len(result.digest) == 64


@pytest.mark.parametrize("payload", [
    {"access_token": "secret"},
    {"nested": {"password": "secret"}},
])
def test_credential_fields_are_rejected(payload):
    with pytest.raises(GaifiaError):
        validate_untrusted_payload(payload)


def test_cycle_and_non_json_objects_are_rejected():
    value = []
    value.append(value)
    with pytest.raises(GaifiaError):
        validate_untrusted_payload(value)
    with pytest.raises(GaifiaError):
        validate_untrusted_payload({"object": object()})


def test_depth_node_string_and_total_byte_limits_are_enforced():
    with pytest.raises(GaifiaError):
        validate_untrusted_payload({"a": {"b": {"c": 1}}}, max_depth=2)
    with pytest.raises(GaifiaError):
        validate_untrusted_payload([1, 2, 3], max_nodes=3)
    with pytest.raises(GaifiaError):
        validate_untrusted_payload({"x": "abcdef"}, max_string_bytes=5)
    with pytest.raises(GaifiaError):
        validate_untrusted_payload({"x": "a" * 100}, max_bytes=32)


def test_nonfinite_numbers_and_invalid_limits_are_rejected():
    with pytest.raises(GaifiaError):
        validate_untrusted_payload({"x": float("nan")})
    with pytest.raises(GaifiaError):
        validate_untrusted_payload({}, max_depth=True)
