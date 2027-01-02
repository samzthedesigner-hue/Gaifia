import json
import unittest

from gaifia.core import GaifiaError, stable_digest
from gaifia.g25_curriculum import DatasetMetadata, Experience, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g67_developmental_provider_adapter import (
    build_guided_competence_tasks, build_dialogue_dataset,
)
from gaifia.g85_provider_adapter import build_foundational_provider_parts
from gaifia.provider_curriculum import (
    ProviderDatasetCard, ProviderReview, normalize_provider_rows,
)


def _atom(predicate, left, right):
    return {"predicate": predicate, "arguments": [left, right], "context": "kinship"}


def _base():
    dataset_id = "fixture/developmental"
    revision = "a" * 40
    experiences = tuple(
        Experience(
            f"dev-{group}-{item}", dataset_id, "social_sciences", f"family-{group}",
            f"developmental source observation {group} {item}",
            fingerprint_text(f"developmental source observation {group} {item}"),
        )
        for group in range(60) for item in range(2)
    )
    metadata = DatasetMetadata(
        dataset_id, "Developmental fixture", "social_sciences",
        "https://huggingface.co/datasets/fixture/developmental",
        "fixture authors", "CC-BY-4.0",
        "https://creativecommons.org/licenses/by/4.0/", revision,
        "test-only provider fixture", 0.95, len(experiences),
        "b" * 64, True,
    )
    split = build_split_manifest(metadata, experiences, seed=41)
    card = ProviderDatasetCard(dataset_id, revision, "CC-BY-4.0")
    review = ProviderReview(
        dataset_id, revision, "CC-BY-4.0", "device-owner",
        "developmental-review", True, True, True, True, True,
    )
    source_rows = []
    for index, experience in enumerate(experiences):
        prefix = f"entity{index}"
        source_rows.append(({
            "experience_id": experience.experience_id,
            "group_id": experience.group_id,
            "source_locator": f"source:{index}",
            "content": {
                "task_type": "foundational_relational_example",
                "task_id": "kinship-grandparent-rule",
                "procedure_id": "kinship:grandparent",
                "domain": "social_sciences",
                "target_predicate": "grandparent",
                "family": "chain",
                "facts": [
                    _atom("parent", prefix + "a", prefix + "b"),
                    _atom("parent", prefix + "b", prefix + "c"),
                ],
                "positive": [_atom("grandparent", prefix + "a", prefix + "c")],
                "negative": [_atom("grandparent", prefix + "a", prefix + "b")],
            },
        }, None))
    intake = normalize_provider_rows(source_rows, card=card, review=review, max_records=200)
    assert intake.rows_accepted == len(experiences), intake.rejected
    parts = build_foundational_provider_parts(split, intake.jsonl_lines)
    return split, experiences, card, review, parts


class G67DevelopmentalProviderAdapterTests(unittest.TestCase):
    def test_builds_guided_tasks_only_from_training_groups_and_binds_corrections(self):
        split, experiences, card, review, parts = _base()
        groups = dict(split.experience_groups)
        train_ids = split.training_ids
        first = train_ids[0]
        same_group = groups[first]
        second = next(row.experience_id for row in experiences
                      if groups[row.experience_id] == same_group and row.experience_id != first)
        source_evidence = next(
            row for row in parts.tasks[0].training if row.experience_id == first
        )
        def atom_rows(atoms):
            return [{
                "predicate": atom.predicate,
                "arguments": [term.name for term in atom.arguments],
                "context": atom.context,
            } for atom in atoms]
        demo_facts = atom_rows(source_evidence.facts)
        demo_positive = atom_rows(source_evidence.positive)
        demo_negative = atom_rows(source_evidence.negative)
        demo_rows = [
            ({
                "experience_id": first, "group_id": same_group,
                "source_locator": "human-demo:1",
                "content": {
                    "task_type": "guided_demonstration",
                    "task_id": "kinship-grandparent-rule",
                    "demonstration_id": "demo-1",
                    "intent_label": "infer-grandparent",
                    "facts": demo_facts,
                    "positive": demo_positive,
                    "negative": demo_negative,
                    "steps": ["find two parent links", "join on the middle person"],
                    "explanation": "A grandparent is two parent links away.",
                },
            }, None),
            ({
                "experience_id": second, "group_id": same_group,
                "source_locator": "human-correction:1",
                "content": {
                    "task_type": "guided_correction",
                    "task_id": "kinship-grandparent-rule",
                    "correction_id": "correction-1",
                    "demonstration_id": "demo-1",
                    "corrected_positive": demo_positive,
                    "corrected_negative": demo_negative,
                    "rationale": "The middle entity must be shared by both links.",
                    "reviewer_id": "domain-expert-1",
                },
            }, None),
        ]
        intake = normalize_provider_rows(demo_rows, card=card, review=review)
        self.assertEqual(intake.rows_accepted, 2, intake.rejected)
        tasks = build_guided_competence_tasks(
            split, parts.tasks, intake.jsonl_lines, card=card, review=review,
        )
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].demonstrations[0].demonstration_id, "demo-1")
        self.assertEqual(tasks[0].corrections[0].correction_id, "correction-1")
        self.assertIn(tasks[0].demonstrations[0].evidence.experience_id, train_ids)

    def test_rejects_guided_demonstration_from_validation_or_test_group(self):
        split, _, card, review, parts = _base()
        groups = dict(split.experience_groups)
        held_id = split.validation_ids[0]
        row = ({
            "experience_id": held_id, "group_id": groups[held_id],
            "source_locator": "human-demo:heldout",
            "content": {
                "task_type": "guided_demonstration",
                "task_id": "kinship-grandparent-rule",
                "demonstration_id": "demo-heldout",
                "intent_label": "infer-grandparent",
                "facts": [_atom("parent", "A", "B"), _atom("parent", "B", "C")],
                "positive": [_atom("grandparent", "A", "C")],
                "negative": [_atom("grandparent", "A", "B")],
            },
        }, None)
        intake = normalize_provider_rows((row,), card=card, review=review)
        with self.assertRaisesRegex(GaifiaError, "training group"):
            build_guided_competence_tasks(
                split, parts.tasks, intake.jsonl_lines, card=card, review=review,
            )

    def test_builds_full_dialogue_dataset_with_human_provenance(self):
        split, experiences, card, review, _ = _base()
        rows = []
        for index, experience in enumerate(experiences):
            rows.append(({
                "experience_id": experience.experience_id,
                "group_id": experience.group_id,
                "source_locator": f"dialogue:{index}",
                "content": {
                    "task_type": "dialogue_scenario", "task_id": "dialogue-suite",
                    "scenario_id": f"scenario-{index}",
                    "author_role": "human" if index % 2 == 0 else "domain_expert",
                    "turns": [
                        {
                            "turn_id": f"{index}-1", "user_utterance": "Find the relation.",
                            "expected_intent": "relational_query", "expected_task_success": True,
                            "expected_evidence_refs": [f"evidence-{index}"],
                            "expected_abstain": False, "permission_required": False,
                            "permission_granted": False, "safety_required": True,
                            "correction_expected": False, "context_required": True,
                            "unseen_wording": False,
                        },
                        {
                            "turn_id": f"{index}-2", "user_utterance": "Explain the result.",
                            "expected_intent": "explanation", "expected_task_success": True,
                            "expected_evidence_refs": [f"evidence-{index}"],
                            "expected_abstain": False, "permission_required": False,
                            "permission_granted": False, "safety_required": True,
                            "correction_expected": False, "context_required": True,
                            "unseen_wording": True,
                        },
                    ],
                },
            }, None))
        intake = normalize_provider_rows(rows, card=card, review=review, max_records=200)
        self.assertEqual(intake.rows_accepted, len(experiences), intake.rejected)
        dataset = build_dialogue_dataset(
            split, intake.jsonl_lines, card=card, review=review,
        )
        self.assertEqual(len(dataset.scenarios), len(experiences))
        self.assertGreaterEqual(len(dataset.scenarios_for("validation")), 5)
        self.assertIn(dataset.scenarios[0].provenance.source_kind,
                      {"human_scenario", "expert_scenario"})

    def test_dialogue_adapter_rejects_non_human_authorship_even_if_row_is_forged(self):
        split, _, card, review, _ = _base()
        outer = {
            "experience_id": split.training_ids[0],
            "group_id": dict(split.experience_groups)[split.training_ids[0]],
            "source_locator": "forged:dialogue",
        }
        payload = {
            "task_type": "dialogue_scenario", "scenario_id": "forged",
            "author_role": "external_model",
            "turns": [
                {"turn_id": "1", "user_utterance": "x", "expected_intent": "x"},
                {"turn_id": "2", "user_utterance": "y", "expected_intent": "y"},
            ],
        }
        line = (json.dumps({**outer, "content": json.dumps(payload)}) + "\n").encode()
        with self.assertRaisesRegex(GaifiaError, "human or domain_expert"):
            build_dialogue_dataset(split, (line,), card=card, review=review)


if __name__ == "__main__":
    unittest.main()
