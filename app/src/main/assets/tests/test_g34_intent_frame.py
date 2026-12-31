"""G34: typed intent frame validation and conservative resolution."""
import unittest

from gaifia.core import GaifiaError
from gaifia.g34_intent_frame import (
    EvidenceSpan, IntentCandidate, PermissionScope, ResolutionStatus,
    SpeechAct, TaskFamily, resolve_intent,
)


def candidate(cid="c1", *, act=SpeechAct.REQUEST, task=TaskFamily.EXPLAIN,
              outcome="explain the topic", confidence=0.9,
              permission=PermissionScope.READ_ONLY, ambiguity=()):
    return IntentCandidate(cid, act, task, outcome, ("be accurate",), (),
                           (EvidenceSpan(0, 4),), confidence,
                           "explicit structured teaching fixture", permission,
                           ambiguity)


class G34IntentFrameTests(unittest.TestCase):
    def test_resolved_frame_preserves_evidence_and_grants_no_permission(self):
        result = resolve_intent("Explain this", [candidate()])
        self.assertEqual(result.status, ResolutionStatus.RESOLVED)
        self.assertEqual(result.frame.selected.candidate_id, "c1")
        self.assertEqual(result.frame.permission_granted, PermissionScope.NONE)
        self.assertEqual(result.frame.selected.permission, PermissionScope.READ_ONLY)
        self.assertEqual(len(result.frame.source_text_digest), 64)

    def test_conflicting_close_candidates_require_clarification(self):
        result = resolve_intent("Explain this", [
            candidate("a", task=TaskFamily.EXPLAIN, confidence=0.88),
            candidate("b", act=SpeechAct.COMMAND, task=TaskFamily.ACT,
                      outcome="change external account", confidence=0.82,
                      permission=PermissionScope.EXTERNAL_SIDE_EFFECT),
        ])
        self.assertEqual(result.status, ResolutionStatus.NEEDS_CLARIFICATION)
        self.assertIsNone(result.frame)

    def test_low_confidence_abstains(self):
        result = resolve_intent("Explain this", [candidate(confidence=0.4)])
        self.assertEqual(result.status, ResolutionStatus.ABSTAINED)

    def test_ambiguity_note_blocks_resolution(self):
        result = resolve_intent("Explain this", [candidate(ambiguity=("referent unclear",))])
        self.assertEqual(result.status, ResolutionStatus.NEEDS_CLARIFICATION)

    def test_evidence_must_point_into_source(self):
        bad = IntentCandidate("bad", SpeechAct.REQUEST, TaskFamily.EXPLAIN,
            "explain", evidence=(EvidenceSpan(0, 20),), confidence=0.9,
            confidence_basis="fixture")
        with self.assertRaisesRegex(GaifiaError, "exceeds source"):
            resolve_intent("short", [bad])

    def test_duplicate_candidate_ids_rejected(self):
        with self.assertRaisesRegex(GaifiaError, "IDs must be unique"):
            resolve_intent("Explain this", [candidate("same"), candidate("same")])

    def test_no_candidates_abstains_and_empty_input_clarifies(self):
        self.assertEqual(resolve_intent("x", []).status, ResolutionStatus.ABSTAINED)
        self.assertEqual(resolve_intent(" ", [candidate()]).status,
                         ResolutionStatus.NEEDS_CLARIFICATION)

    def test_invalid_confidence_and_evidence_rejected(self):
        with self.assertRaises(GaifiaError):
            candidate(confidence=1.1)
        with self.assertRaises(GaifiaError):
            EvidenceSpan(2, 2)


if __name__ == "__main__":
    unittest.main()
