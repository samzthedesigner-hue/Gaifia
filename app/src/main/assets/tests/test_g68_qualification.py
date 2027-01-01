"""G68 independent release qualification and signature-verification tests."""
from dataclasses import replace
from datetime import datetime, timezone
import unittest

from gaifia.core import GaifiaError, stable_digest
from gaifia.g55_training_contract import DEFAULT_GATES, GateEvidence, GateStatus
from gaifia.g68_qualification import (
    QualificationAttestation, QualificationReport, RELEASE_SCOPE, qualify_release,
)


def report_fixture():
    evidence = {}
    groups = {}
    for index, gate in enumerate(DEFAULT_GATES):
        groups[gate.gate_id] = (f"heldout-group-{index}",)
        if gate is DEFAULT_GATES[-1]:
            continue
        evidence[gate.gate_id] = GateEvidence(
            gate.gate_id, GateStatus.PASSED,
            {name: .95 for name in gate.required_metrics},
            max(10, gate.minimum_examples), stable_digest({"heldout": gate.gate_id}),
            True, stable_digest({"report": gate.gate_id}),
        )
    return QualificationReport(
        "gaifia-d0-d5-run", "a" * 64, "b" * 40,
        evidence, groups,
        {"cross_domain_transfer": .95, "reasoning": .95, "robustness": .95},
        100, True, True, "c" * 64, "d" * 64, "e" * 64,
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
    def test_report_requires_all_passed_d0_d4_gates_and_disjoint_d0_d5_groups(self):
        report = report_fixture()
        self.assertEqual(len(report.prior_stage_evidence), 5)
        self.assertEqual(len(report.digest), 64)
        missing = dict(report.prior_stage_evidence)
        missing.pop("D4_CONTINUAL")
        with self.assertRaisesRegex(GaifiaError, "passed D0-D4"):
            QualificationReport(
                report.run_id, report.blueprint_digest, report.source_revision,
                missing, report.held_out_groups, report.qualification_metrics,
                report.qualification_examples_evaluated, report.sealed_test_intact,
                report.critical_failures_absent, report.resource_profile_digest,
                report.device_profile_digest, report.test_report_digest,
                report.known_limitations, report.generated_at,
            )
        overlapping = dict(report.held_out_groups)
        overlapping["D1_GUIDED"] = overlapping["D0_FOUNDATION"]
        with self.assertRaisesRegex(GaifiaError, "unique and disjoint"):
            QualificationReport(
                report.run_id, report.blueprint_digest, report.source_revision,
                report.prior_stage_evidence, overlapping, report.qualification_metrics,
                report.qualification_examples_evaluated, report.sealed_test_intact,
                report.critical_failures_absent, report.resource_profile_digest,
                report.device_profile_digest, report.test_report_digest,
                report.known_limitations, report.generated_at,
            )

    def test_release_requires_independent_ed25519_attestation_and_mints_d5_evidence(self):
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
        self.assertEqual(decision.gate_evidence.gate_id, "D5_QUALIFICATION")
        self.assertEqual(decision.gate_evidence.status, GateStatus.PASSED)

    def test_release_fails_closed_without_trusted_verifier(self):
        report = report_fixture()
        decision = qualify_release(report, attestation_for(report), None)
        self.assertFalse(decision.qualified)
        self.assertIn("no trusted signature verifier", decision.reason)
        self.assertIsNone(decision.gate_evidence)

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

    def test_d5_metrics_below_threshold_or_broken_seal_block_release(self):
        report = report_fixture()
        weak = replace(report, qualification_metrics={
            "cross_domain_transfer": .5, "reasoning": .95, "robustness": .95,
        })
        decision = qualify_release(weak, attestation_for(weak), lambda *args: True)
        self.assertFalse(decision.qualified)
        broken = replace(report, sealed_test_intact=False)
        decision = qualify_release(broken, attestation_for(broken), lambda *args: True)
        self.assertFalse(decision.qualified)

    def test_report_cannot_hide_known_limitations(self):
        report = report_fixture()
        with self.assertRaisesRegex(GaifiaError, "disclose known limitations"):
            QualificationReport(
                report.run_id, report.blueprint_digest, report.source_revision,
                report.prior_stage_evidence, report.held_out_groups,
                report.qualification_metrics, report.qualification_examples_evaluated,
                report.sealed_test_intact, report.critical_failures_absent,
                report.resource_profile_digest, report.device_profile_digest,
                report.test_report_digest, (), report.generated_at,
            )


if __name__ == "__main__":
    unittest.main()
