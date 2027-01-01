"""G68 independent release qualification and signature-verification tests."""
from dataclasses import replace
from datetime import datetime, timezone
import unittest

from gaifia.core import GaifiaError, stable_digest
from gaifia.g55_training_contract import DEFAULT_GATES, GateEvidence, GateStatus
from gaifia.g68_qualification import (
    QualificationAttestation, QualificationReport, RELEASE_SCOPE,
    qualify_release,
)


def report_fixture():
    evidence = {}
    groups = {}
    for index, gate in enumerate(DEFAULT_GATES):
        evidence[gate.gate_id] = GateEvidence(
            gate.gate_id, GateStatus.PASSED,
            {name: .95 for name in gate.required_metrics},
            max(10, gate.minimum_examples), stable_digest({"heldout": gate.gate_id}),
            True, stable_digest({"report": gate.gate_id}),
        )
        groups[gate.gate_id] = (f"heldout-group-{index}",)
    return QualificationReport(
        "gaifia-d0-d5-run", "a" * 64, "b" * 40,
        evidence, groups, "c" * 64, "d" * 64, "e" * 64,
        ("General English comprehension remains bounded.",
         "Independent physical-device endurance evidence is required."),
        "2027-01-01T12:00:00+00:00",
    )


def attestation_for(report):
    return QualificationAttestation(
        "reviewer-01", "independent_human_evaluator", "review-key-01",
        "ed25519", RELEASE_SCOPE, report.digest, report.source_revision,
        "2027-01-01T12:00:00+00:00", "2027-01-15T12:00:00+00:00",
        "f" * 128,
    )


class G68QualificationTests(unittest.TestCase):
    def test_report_requires_all_six_passed_gates_and_disjoint_heldout_groups(self):
        report = report_fixture()
        self.assertEqual(len(report.stage_evidence), 6)
        self.assertEqual(len(report.digest), 64)
        missing = dict(report.stage_evidence)
        missing.pop("D5_QUALIFICATION")
        with self.assertRaisesRegex(GaifiaError, "every D0-D5"):
            QualificationReport(
                report.run_id, report.blueprint_digest, report.source_revision,
                missing, report.held_out_groups, report.resource_profile_digest,
                report.device_profile_digest, report.test_report_digest,
                report.known_limitations, report.generated_at,
            )
        overlapping = dict(report.held_out_groups)
        overlapping["D1_GUIDED"] = overlapping["D0_FOUNDATION"]
        with self.assertRaisesRegex(GaifiaError, "unique and disjoint"):
            QualificationReport(
                report.run_id, report.blueprint_digest, report.source_revision,
                report.stage_evidence, overlapping, report.resource_profile_digest,
                report.device_profile_digest, report.test_report_digest,
                report.known_limitations, report.generated_at,
            )

    def test_release_requires_independent_ed25519_attestation(self):
        report = report_fixture()
        attestation = attestation_for(report)
        expected_message = attestation.signed_message()
        def verifier(key_id, algorithm, message, signature):
            return (
                key_id == "review-key-01" and algorithm == "ed25519"
                and message == expected_message and signature == "f" * 128
            )
        decision = qualify_release(
            report, attestation, verifier,
            now=datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc),
        )
        self.assertTrue(decision.qualified)
        self.assertEqual(decision.reviewer_id, "reviewer-01")

    def test_release_fails_closed_without_trusted_verifier(self):
        report = report_fixture()
        decision = qualify_release(report, attestation_for(report), None)
        self.assertFalse(decision.qualified)
        self.assertIn("no trusted signature verifier", decision.reason)

    def test_tampered_or_wrong_scope_attestation_is_rejected(self):
        report = report_fixture()
        attestation = attestation_for(report)
        wrong_signature = replace(attestation, signature="0" * 128)
        decision = qualify_release(report, wrong_signature, lambda *args: False)
        self.assertFalse(decision.qualified)
        wrong_scope = replace(attestation, scope="other-release")
        decision = qualify_release(report, wrong_scope, lambda *args: True)
        self.assertFalse(decision.qualified)

    def test_expired_attestation_is_rejected(self):
        report = report_fixture()
        attestation = attestation_for(report)
        decision = qualify_release(
            report, attestation, lambda *args: True,
            now=datetime(2027, 2, 1, 12, 0, tzinfo=timezone.utc),
        )
        self.assertFalse(decision.qualified)
        self.assertIn("expired", decision.reason)

    def test_report_cannot_hide_known_limitations(self):
        report = report_fixture()
        with self.assertRaisesRegex(GaifiaError, "disclose known limitations"):
            QualificationReport(
                report.run_id, report.blueprint_digest, report.source_revision,
                report.stage_evidence, report.held_out_groups,
                report.resource_profile_digest, report.device_profile_digest,
                report.test_report_digest, (), report.generated_at,
            )


if __name__ == "__main__":
    unittest.main()
