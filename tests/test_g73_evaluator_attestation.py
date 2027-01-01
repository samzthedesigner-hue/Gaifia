import dataclasses
import pytest

from gaifia.core import GaifiaError, stable_digest
from gaifia.g73_evaluator_attestation import create_evaluator_attestation, verify_evaluator_attestation


def test_attestation_authenticates_report_and_split():
    secret = b"s" * 32
    report, split = stable_digest({"score": 0.9}), stable_digest({"test": [1, 2]})
    att = create_evaluator_attestation(
        evaluator_id="independent-evaluator", evaluator_version="1.0",
        report_digest=report, split_digest=split, secret=secret,
        nonce="unique-run-001", issued_at=100, ttl_seconds=500,
    )
    assert verify_evaluator_attestation(att, secret=secret,
        expected_report_digest=report, expected_split_digest=split, now=200,
        minimum_evaluator_version="1.0")
    assert not verify_evaluator_attestation(att, secret=b"x" * 32,
        expected_report_digest=report, expected_split_digest=split, now=200)
    assert not verify_evaluator_attestation(att, secret=secret,
        expected_report_digest=stable_digest({"score": 0.1}),
        expected_split_digest=split, now=200)


def test_expired_or_tampered_attestation_fails():
    secret = b"s" * 32
    report, split = stable_digest("r"), stable_digest("s")
    att = create_evaluator_attestation(
        evaluator_id="e", evaluator_version="1", report_digest=report,
        split_digest=split, secret=secret, nonce="n", issued_at=10, ttl_seconds=2,
    )
    assert not verify_evaluator_attestation(att, secret=secret,
        expected_report_digest=report, expected_split_digest=split, now=13)
    tampered = dataclasses.replace(att, evaluator_id="attacker")
    assert not verify_evaluator_attestation(tampered, secret=secret,
        expected_report_digest=report, expected_split_digest=split, now=11)


def test_short_secret_is_rejected():
    with pytest.raises(GaifiaError):
        create_evaluator_attestation(
            evaluator_id="e", evaluator_version="1", report_digest="a"*64,
            split_digest="b"*64, secret=b"short", nonce="n",
        )
