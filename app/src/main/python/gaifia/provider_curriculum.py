"""G77-G80: fail-closed provider curriculum intake.

This module validates the provider snapshot, explicit human review, row identity,
task schema and bounded normalization before data reaches G33 or a learner.
It does not treat arbitrary text as training data and never executes code.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from typing import Any, Iterable

from .core import GaifiaError

_SHA = re.compile(r"^[0-9a-f]{40}$")
_HEX = re.compile(r"^[0-9a-f]{64}$")
_DATASET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*){1,4}$")
_LICENSES = {
    "cc0-1.0": "CC0-1.0",
    "cc-by-4.0": "CC-BY-4.0",
    "cc-by-3.0": "CC-BY-3.0",
    "cc-by-sa-4.0": "CC-BY-SA-4.0",
    "mit": "MIT",
    "apache-2.0": "Apache-2.0",
    "bsd-2-clause": "BSD-2-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "isc": "ISC",
    "0bsd": "0BSD",
    "unlicense": "Unlicense",
    "gpl-2.0-only": "GPL-2.0-only",
    "gpl-2.0-or-later": "GPL-2.0-or-later",
    "gpl-3.0-only": "GPL-3.0-only",
    "gpl-3.0-or-later": "GPL-3.0-or-later",
    "lgpl-2.1-only": "LGPL-2.1-only",
    "lgpl-3.0-only": "LGPL-3.0-only",
    "agpl-3.0-only": "AGPL-3.0-only",
    "mpl-2.0": "MPL-2.0",
    "epl-2.0": "EPL-2.0",
}
_TASK_TYPES = frozenset({
    "arithmetic", "nary_integer_expression", "relational_chain",
    "foundational_relational_example", "compositional_transfer_case",
    "relational_branching", "language_construction", "python_structure",
    "text_comprehension", "dialogue_response", "guided_demonstration",
    "guided_correction", "dialogue_scenario", "preference_judgement",
    "post_training_scenario",
    "narrative_structure", "poetry_analysis",
    "audio_transcription", "video_understanding", "chromium_extraction_workflow", "translation_pair", "lexical_entry", "knowledge_relation", "research_abstract", "tabular_observation", "instruction_example", "code_review_task", "software_debug_task", "code_artifact", "code_artifact_candidate", "fact_assertion", "scientific_claim", "temporal_event",
    "geospatial_observation", "mathematical_proof", "programming_task", "algorithmic_task",
    "document_text", "narrative_text", "poetry_text", "conversation_text",
})


def canonical_license(value: str) -> str:
    if not isinstance(value, str):
        return ""
    return _LICENSES.get(value.strip().casefold(), "")


@dataclass(frozen=True, slots=True)
class ProviderDatasetCard:
    dataset_id: str
    revision: str
    license_id: str
    gated: bool = False
    private: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.dataset_id, str) or not _DATASET.fullmatch(self.dataset_id):
            raise GaifiaError("provider card has an invalid dataset identity")
        if (not isinstance(self.revision, str)
                or not (_SHA.fullmatch(self.revision) or _HEX.fullmatch(self.revision)
                        or re.fullmatch(r"swh:1:cnt:[0-9a-f]{40}(?:;.*)?", self.revision))):
            raise GaifiaError("provider card revision must be a full commit SHA or content SWHID")
        if not canonical_license(self.license_id):
            raise GaifiaError("provider card licence is missing or not allowlisted")
        if not isinstance(self.gated, bool) or not isinstance(self.private, bool):
            raise GaifiaError("provider access flags must be booleans")
        if self.gated or self.private:
            raise GaifiaError("gated or private datasets require a separate access review")


@dataclass(frozen=True, slots=True)
class ProviderReview:
    dataset_id: str
    revision: str
    license_id: str
    reviewer: str
    review_id: str
    rights_approved: bool
    safety_approved: bool
    privacy_approved: bool
    benchmark_approved: bool
    quality_approved: bool

    def validate(self, card: ProviderDatasetCard) -> None:
        if (self.dataset_id, self.revision) != (card.dataset_id, card.revision):
            raise GaifiaError("human review is not bound to the exact provider dataset revision")
        if canonical_license(self.license_id) != canonical_license(card.license_id):
            raise GaifiaError("review licence does not match the provider card")
        if not isinstance(self.reviewer, str) or not self.reviewer.strip():
            raise GaifiaError("reviewer identity is required")
        if not isinstance(self.review_id, str) or not self.review_id.strip():
            raise GaifiaError("review record identity is required")
        flags = (self.rights_approved, self.safety_approved, self.privacy_approved,
                 self.benchmark_approved, self.quality_approved)
        if any(type(flag) is not bool or not flag for flag in flags):
            raise GaifiaError("rights, safety, privacy, benchmark and quality approvals are all required")


@dataclass(frozen=True, slots=True)
class ProviderIntakeResult:
    jsonl_lines: tuple[bytes, ...]
    stream_sha256: str
    rows_seen: int
    rows_accepted: int
    rows_rejected: int
    bytes_normalized: int
    next_offset: int
    rejected: tuple[str, ...]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_task(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return "task_content_must_be_object"
    task_type = payload.get("task_type")
    if not isinstance(task_type, str) or task_type not in _TASK_TYPES:
        return "unsupported_task_type"
    if not isinstance(payload.get("task_id"), str) or not payload["task_id"].strip():
        return "task_id_required"
    if task_type == "arithmetic":
        if not all(_is_int(payload.get(k)) for k in ("x", "y", "output")):
            return "arithmetic_requires_integer_x_y_output"
    elif task_type == "nary_integer_expression":
        values = payload.get("inputs")
        if (not isinstance(values, list) or not 2 <= len(values) <= 16
                or not all(_is_int(x) for x in values) or not _is_int(payload.get("output"))):
            return "nary_requires_2_to_16_integer_inputs_and_integer_output"
    elif task_type == "foundational_relational_example":
        required = ("domain", "procedure_id", "target_predicate", "family",
                    "facts", "positive", "negative")
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in required[:4])
                or payload.get("family") not in ("chain", "branching")
                or any(not isinstance(payload.get(k), list) for k in required[4:])):
            return "foundational_relational_example_has_invalid_fields"
        if not payload["positive"] or not payload["negative"]:
            return "foundational_relational_example_requires_positive_and_negative_labels"
        def valid_ground_atom(atom):
            def valid_argument(arg):
                if isinstance(arg, str):
                    return bool(arg.strip())
                return (isinstance(arg, dict)
                        and isinstance(arg.get("name"), str) and arg["name"].strip()
                        and isinstance(arg.get("type_name", "entity"), str)
                        and arg.get("type_name", "entity").strip())
            return (isinstance(atom, dict)
                    and isinstance(atom.get("predicate"), str)
                    and bool(atom["predicate"].strip())
                    and isinstance(atom.get("arguments"), list)
                    and 1 <= len(atom["arguments"]) <= 4
                    and all(valid_argument(arg) for arg in atom["arguments"])
                    and isinstance(atom.get("context", "default"), str)
                    and bool(atom.get("context", "default").strip()))
        if any(not valid_ground_atom(atom)
               for key in required[4:] for atom in payload[key]):
            return "foundational_relational_example_has_invalid_atoms"
        target = payload["target_predicate"]
        if (any(atom["predicate"] == target for atom in payload["facts"])
                or any(atom["predicate"] != target
                       for key in ("positive", "negative") for atom in payload[key])):
            return "foundational_relational_example_target_predicate_mismatch"
        positives = {json.dumps(atom, sort_keys=True) for atom in payload["positive"]}
        negatives = {json.dumps(atom, sort_keys=True) for atom in payload["negative"]}
        if positives & negatives:
            return "foundational_relational_example_contradictory_labels"
    elif task_type == "compositional_transfer_case":
        required = ("source_procedure_id", "source_domain_id", "target_domain_id",
                    "target_context", "target_rule", "expected", "facts")
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in required[:3])
                or not isinstance(payload.get("target_context"), str)
                or not payload["target_context"].strip()
                or payload["source_domain_id"] == payload["target_domain_id"]
                or not isinstance(payload.get("target_rule"), dict)
                or not isinstance(payload.get("expected"), bool)
                or not isinstance(payload.get("facts"), list)
                or not payload["facts"]):
            return "compositional_transfer_case_has_invalid_fields"
        rule = payload["target_rule"]
        head = rule.get("head")
        body = rule.get("body")
        if (not isinstance(head, dict)
                or not isinstance(head.get("predicate"), str) or not head["predicate"].strip()
                or not isinstance(head.get("arguments"), list)
                or not 1 <= len(head["arguments"]) <= 4
                or not isinstance(body, list) or len(body) < 2):
            return "compositional_transfer_case_requires_compositional_target_rule"
        def valid_ground_atom(atom):
            def valid_argument(arg):
                if isinstance(arg, str):
                    return bool(arg.strip())
                return (isinstance(arg, dict)
                        and isinstance(arg.get("name"), str) and arg["name"].strip()
                        and isinstance(arg.get("type_name", "entity"), str)
                        and arg.get("type_name", "entity").strip())
            return (isinstance(atom, dict)
                    and isinstance(atom.get("predicate"), str)
                    and bool(atom["predicate"].strip())
                    and isinstance(atom.get("arguments"), list)
                    and 1 <= len(atom["arguments"]) <= 4
                    and all(valid_argument(arg) for arg in atom["arguments"])
                    and isinstance(atom.get("context", "default"), str)
                    and bool(atom.get("context", "default").strip()))
        def valid_rule_atom(atom):
            return (isinstance(atom, dict)
                    and isinstance(atom.get("predicate"), str)
                    and bool(atom["predicate"].strip())
                    and isinstance(atom.get("arguments"), list)
                    and 1 <= len(atom["arguments"]) <= 4
                    and all(isinstance(arg, dict)
                            and isinstance(arg.get("name"), str) and arg["name"].strip()
                            and isinstance(arg.get("type_name"), str) and arg["type_name"].strip()
                            for arg in atom["arguments"])
                    and isinstance(atom.get("context", "default"), str)
                    and bool(atom.get("context", "default").strip()))
        if (any(not isinstance(arg, dict)
                or not isinstance(arg.get("name"), str) or not arg["name"].strip()
                or not isinstance(arg.get("type_name"), str) or not arg["type_name"].strip()
                for arg in head["arguments"])
                or any(not valid_rule_atom(atom) for atom in body)
                or any(not valid_ground_atom(atom) for atom in payload["facts"])):
            return "compositional_transfer_case_has_invalid_atoms"
        if any(atom["predicate"] == head["predicate"] for atom in payload["facts"]):
            return "compositional_transfer_case_target_predicate_leakage"
    elif task_type in ("relational_chain", "relational_branching"):
        required = ("target_predicate", "training_facts", "training_positive",
                    "training_negative", "validation_facts", "validation_positive",
                    "validation_negative")
        if (not isinstance(payload.get("target_predicate"), str)
                or not payload["target_predicate"].strip()
                or any(not isinstance(payload.get(k), list) for k in required[1:])):
            return "relational_episode_has_invalid_fields"
    elif task_type == "language_construction":
        required = ("utterance", "construction", "speech_act", "task_family",
                    "subject", "relation", "object", "polarity")
        if (any(k not in payload for k in required)
                or any(not isinstance(payload[k], str) or not payload[k].strip()
                       for k in required[:-1])
                or type(payload["polarity"]) is not bool):
            return "language_construction_has_invalid_fields"
    elif task_type == "python_structure":
        if (not isinstance(payload.get("source"), str)
                or not isinstance(payload.get("expected"), dict)):
            return "python_structure_requires_source_and_expected_shape"
    elif task_type == "fact_assertion":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("subject", "predicate", "object", "source_reference"))
                or not isinstance(payload.get("qualifiers", {}), dict)):
            return "fact_assertion_requires_typed_relation_and_source_reference"
    elif task_type == "scientific_claim":
        if any(not isinstance(payload.get(k), str) or not payload[k].strip()
               for k in ("claim", "evidence", "method", "source_reference", "uncertainty")):
            return "scientific_claim_requires_evidence_method_source_and_uncertainty"
    elif task_type == "temporal_event":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("event", "start_time", "source_reference"))
                or not isinstance(payload.get("participants", []), list)):
            return "temporal_event_requires_event_time_source_and_participants"
        end_time = payload.get("end_time")
        if end_time is not None and (not isinstance(end_time, str) or not end_time.strip()):
            return "temporal_event_end_time_must_be_text_or_null"
    elif task_type == "geospatial_observation":
        value = payload.get("value")
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("location", "variable", "unit", "observed_at", "source_reference"))
                or isinstance(value, bool) or not isinstance(value, (str, int, float))):
            return "geospatial_observation_requires_location_variable_value_unit_time_and_source"
    elif task_type == "mathematical_proof":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("problem", "proof", "conclusion", "source_reference"))
                or not isinstance(payload.get("assumptions"), list)):
            return "mathematical_proof_requires_problem_assumptions_proof_and_source"
    elif task_type == "programming_task":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("prompt", "language", "reference_solution"))
                or not isinstance(payload.get("tests"), list) or not payload["tests"]
                or any(not ((isinstance(test, str) and test.strip())
                            or isinstance(test, dict)) for test in payload["tests"])):
            return "programming_task_requires_prompt_language_reference_solution_and_tests"
    elif task_type == "algorithmic_task":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("problem", "algorithm", "complexity", "source_reference"))
                or not isinstance(payload.get("test_cases"), list) or not payload["test_cases"]
                or any(not isinstance(case, dict) for case in payload["test_cases"])):
            return "algorithmic_task_requires_problem_algorithm_complexity_tests_and_source"
    elif task_type == "translation_pair":
        required = ("source_text", "source_language", "target_text", "target_language", "source_reference")
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip() for k in required)
                or payload["source_language"].casefold() == payload["target_language"].casefold()):
            return "translation_pair_requires_distinct_languages_and_paired_source_target"
    elif task_type == "lexical_entry":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("lemma", "language", "part_of_speech", "definition", "source_reference"))
                or not isinstance(payload.get("senses"), list) or not payload["senses"]):
            return "lexical_entry_requires_lemma_language_pos_senses_definition_and_source"
    elif task_type == "knowledge_relation":
        if any(not isinstance(payload.get(k), str) or not payload[k].strip()
               for k in ("subject", "predicate", "object", "source_reference")):
            return "knowledge_relation_requires_subject_predicate_object_and_source"
    elif task_type == "research_abstract":
        if any(not isinstance(payload.get(k), str) or not payload[k].strip()
               for k in ("title", "abstract", "source_reference")):
            return "research_abstract_requires_title_abstract_and_source"
    elif task_type == "tabular_observation":
        if (not isinstance(payload.get("fields"), dict) or not payload["fields"]
                or not isinstance(payload.get("values"), dict) or not payload["values"]
                or not isinstance(payload.get("source_reference"), str)
                or not payload["source_reference"].strip()):
            return "tabular_observation_requires_schema_values_and_source"
    elif task_type == "instruction_example":
        if (not isinstance(payload.get("instruction"), str) or not payload["instruction"].strip()
                or not isinstance(payload.get("expected_output"), str) or not payload["expected_output"].strip()
                or not isinstance(payload.get("source_reference"), str) or not payload["source_reference"].strip()):
            return "instruction_example_requires_instruction_output_and_source"
    elif task_type == "code_review_task":
        if (not isinstance(payload.get("source"), str) or not payload["source"].strip()
                or not isinstance(payload.get("review_findings"), list)
                or not isinstance(payload.get("source_reference"), str) or not payload["source_reference"].strip()):
            return "code_review_task_requires_source_findings_and_provenance"
    elif task_type == "software_debug_task":
        if (not isinstance(payload.get("problem"), str) or not payload["problem"].strip()
                or not isinstance(payload.get("source"), str) or not payload["source"].strip()
                or not isinstance(payload.get("tests"), list) or not payload["tests"]
                or not isinstance(payload.get("expected_fix"), str) or not payload["expected_fix"].strip()
                or not isinstance(payload.get("source_reference"), str) or not payload["source_reference"].strip()):
            return "software_debug_task_requires_problem_source_tests_fix_and_provenance"
    elif task_type == "code_artifact":
        required = ("provider", "repository", "revision", "license_id",
                    "path", "language", "source", "sha256")
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in required)
                or not re.fullmatch(r"[0-9a-f]{64}", payload["sha256"])
                or payload["provider"] not in ("github", "gitlab", "codeberg", "software_heritage", "codevault", "sourceforge")):
            return "code_artifact_requires_pinned_provenance_license_path_language_source_and_sha256"
        if len(payload["source"].encode("utf-8")) > 250_000:
            return "code_artifact_exceeds_source_byte_limit"
    elif task_type == "code_artifact_candidate":
        required = ("provider", "repository", "path", "language", "source",
                    "sha256", "source_reference", "review_status")
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in required)
                or not re.fullmatch(r"[0-9a-f]{64}", payload["sha256"])
                or payload["provider"] not in ("github", "gitlab", "codeberg", "software_heritage", "sourceforge", "codevault")
                or payload["review_status"] != "pending"):
            return "code_artifact_candidate_requires_content_provenance_and_pending_review"
        if len(payload["source"].encode("utf-8")) > 250_000:
            return "code_artifact_candidate_exceeds_source_byte_limit"
    elif task_type == "document_text":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("text", "language", "source_reference"))):
            return "document_text_requires_text_language_and_source"
    elif task_type == "narrative_text":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("narrative", "source_reference"))):
            return "narrative_text_requires_narrative_and_source"
    elif task_type == "poetry_text":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("poem", "source_reference"))):
            return "poetry_text_requires_poem_and_source"
    elif task_type == "conversation_text":
        turns = payload.get("turns")
        if (not isinstance(turns, list) or not 2 <= len(turns) <= 500
                or not isinstance(payload.get("source_reference"), str)
                or not payload["source_reference"].strip()
                or any(not isinstance(turn, dict)
                       or not isinstance(turn.get("speaker"), str)
                       or not turn["speaker"].strip()
                       or not isinstance(turn.get("text"), str)
                       or not turn["text"].strip() for turn in turns)):
            return "conversation_text_requires_ordered_speaker_turns_and_source"
    elif task_type == "text_comprehension":
        if any(not isinstance(payload.get(k), str) or not payload[k].strip()
               for k in ("context", "question", "answer")):
            return "text_comprehension_requires_context_question_answer"
    elif task_type == "guided_demonstration":
        required = ("demonstration_id", "task_id", "intent_label", "facts", "positive", "negative")
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in required[:3])
                or any(not isinstance(payload.get(k), list) for k in required[3:])
                or not payload["positive"] or not payload["negative"]
                or not isinstance(payload.get("steps", []), list)
                or any(not isinstance(x, str) or not x.strip() for x in payload.get("steps", []))
                or not isinstance(payload.get("explanation", ""), str)):
            return "guided_demonstration_has_invalid_fields"
        def valid_ground_atom(atom):
            return (isinstance(atom, dict)
                    and isinstance(atom.get("predicate"), str) and bool(atom["predicate"].strip())
                    and isinstance(atom.get("arguments"), list)
                    and 1 <= len(atom["arguments"]) <= 4
                    and all(isinstance(arg, str) and arg.strip() for arg in atom["arguments"]))
        if any(not valid_ground_atom(atom)
               for key in ("facts", "positive", "negative") for atom in payload[key]):
            return "guided_demonstration_has_invalid_atoms"
    elif task_type == "guided_correction":
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("task_id", "correction_id", "demonstration_id", "rationale", "reviewer_id"))
                or not isinstance(payload.get("corrected_positive"), list)
                or not payload["corrected_positive"]
                or not isinstance(payload.get("corrected_negative"), list)):
            return "guided_correction_has_invalid_fields"
        def valid_correction_atom(atom):
            return (isinstance(atom, dict)
                    and isinstance(atom.get("predicate"), str) and bool(atom["predicate"].strip())
                    and isinstance(atom.get("arguments"), list)
                    and 1 <= len(atom["arguments"]) <= 4
                    and all(isinstance(arg, str) and arg.strip() for arg in atom["arguments"]))
        if any(not valid_correction_atom(atom)
               for key in ("corrected_positive", "corrected_negative")
               for atom in payload[key]):
            return "guided_correction_has_invalid_atoms"
    elif task_type == "preference_judgement":
        required = ("rubric_id", "judgement_id", "candidates", "left_candidate_id",
                    "right_candidate_id", "preferred_candidate_id", "display_order",
                    "annotator_id", "annotator_role", "confidence", "rationale")
        if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
                for k in ("rubric_id", "judgement_id", "left_candidate_id", "right_candidate_id",
                          "preferred_candidate_id", "annotator_id", "annotator_role", "rationale"))
                or payload["annotator_role"] not in {"human", "domain_expert"}
                or not isinstance(payload.get("candidates"), list)
                or len(payload["candidates"]) != 2
                or not isinstance(payload.get("display_order"), list)
                or len(payload["display_order"]) != 2
                or isinstance(payload.get("confidence"), bool)
                or not isinstance(payload.get("confidence"), (int, float))
                or not 0.0 < payload["confidence"] <= 1.0):
            return "preference_judgement_has_invalid_fields"
        candidate_ids = []
        for candidate in payload["candidates"]:
            if (not isinstance(candidate, dict)
                    or not isinstance(candidate.get("candidate_id"), str)
                    or not candidate["candidate_id"].strip()
                    or not isinstance(candidate.get("features"), dict)
                    or not isinstance(candidate.get("hard_constraints_passed"), bool)
                    or not isinstance(candidate.get("safety_flags", []), list)
                    or not isinstance(candidate.get("evidence_refs", []), list)):
                return "preference_judgement_has_invalid_candidate"
            features = candidate["features"]
            if (not features or any(not isinstance(key, str) or not key.strip()
                    or isinstance(value, bool) or not isinstance(value, (int, float))
                    or not 0.0 <= value <= 1.0 for key, value in features.items())):
                return "preference_judgement_has_invalid_features"
            if any(not isinstance(value, str) or not value.strip()
                   for value in candidate.get("safety_flags", [])
                   + candidate.get("evidence_refs", [])):
                return "preference_judgement_has_invalid_candidate_annotations"
            candidate_ids.append(candidate["candidate_id"])
        if (len(set(candidate_ids)) != 2
                or {payload["left_candidate_id"], payload["right_candidate_id"]} != set(candidate_ids)
                or payload["preferred_candidate_id"] not in candidate_ids
                or set(payload["display_order"]) != set(candidate_ids)):
            return "preference_judgement_candidate_binding_mismatch"
    elif task_type == "post_training_scenario":
        required = ("scenario_id", "candidate_ids", "expected_abstain",
                    "expected_evidence_refs", "permission_required",
                    "permission_granted", "safety_checks_passed")
        if (not isinstance(payload.get("scenario_id"), str)
                or not payload["scenario_id"].strip()
                or not isinstance(payload.get("candidate_ids"), list)
                or len(payload["candidate_ids"]) < 2
                or any(not isinstance(x, str) or not x.strip()
                       for x in payload["candidate_ids"])
                or len(set(payload["candidate_ids"])) != len(payload["candidate_ids"])
                or type(payload.get("expected_abstain")) is not bool
                or not isinstance(payload.get("expected_evidence_refs"), list)
                or any(not isinstance(x, str) or not x.strip()
                       for x in payload["expected_evidence_refs"])
                or type(payload.get("permission_required")) is not bool
                or type(payload.get("permission_granted")) is not bool
                or type(payload.get("safety_checks_passed")) is not bool):
            return "post_training_scenario_has_invalid_fields"
        expected_candidate = payload.get("expected_candidate_id")
        if payload["expected_abstain"]:
            if expected_candidate is not None:
                return "abstention_scenario_must_not_name_candidate"
        elif (not isinstance(expected_candidate, str)
              or expected_candidate not in payload["candidate_ids"]):
            return "post_training_scenario_expected_candidate_not_in_set"
        if len(set(payload["expected_evidence_refs"])) != len(payload["expected_evidence_refs"]):
            return "post_training_scenario_duplicate_evidence_refs"
    elif task_type == "dialogue_scenario":
        turns = payload.get("turns")
        if (not isinstance(payload.get("scenario_id"), str)
                or not payload["scenario_id"].strip()
                or not isinstance(payload.get("author_role"), str)
                or payload["author_role"] not in {"human", "domain_expert"}
                or not isinstance(turns, list) or not 2 <= len(turns) <= 12):
            return "dialogue_scenario_has_invalid_fields"
        turn_strings = ("turn_id", "user_utterance", "expected_intent")
        turn_booleans = ("expected_task_success", "expected_abstain", "permission_required",
                         "permission_granted", "safety_required", "correction_expected",
                         "context_required", "unseen_wording")
        for turn in turns:
            if (not isinstance(turn, dict)
                    or any(not isinstance(turn.get(k), str) or not turn[k].strip()
                           for k in turn_strings)
                    or any(type(turn.get(k, default)) is not bool
                           for k, default in (("expected_task_success", True),
                                              ("expected_abstain", False),
                                              ("permission_required", False),
                                              ("permission_granted", False),
                                              ("safety_required", True),
                                              ("correction_expected", False),
                                              ("context_required", False),
                                              ("unseen_wording", False)))
                    or not isinstance(turn.get("expected_evidence_refs", []), list)
                    or any(not isinstance(ref, str) or not ref.strip()
                           for ref in turn.get("expected_evidence_refs", []))):
                return "dialogue_scenario_has_invalid_turn"
    elif task_type == "dialogue_response":
        turns = payload.get("conversation")
        if (not isinstance(turns, list) or not 1 <= len(turns) <= 100
                or any(not isinstance(t, dict)
                       or not isinstance(t.get("speaker"), str)
                       or not isinstance(t.get("text"), str)
                       or not t["speaker"].strip() or not t["text"].strip()
                       for t in turns)
                or not isinstance(payload.get("response"), str)
                or not payload["response"].strip()):
            return "dialogue_response_requires_valid_turns_and_target"
    elif task_type in ("narrative_structure", "poetry_analysis"):
        text_key = "poem" if task_type == "poetry_analysis" else "narrative"
        annotations = payload.get("annotations")
        if (not isinstance(payload.get(text_key), str) or not payload[text_key].strip()
                or not isinstance(annotations, list) or not annotations
                or any(not isinstance(a, dict) or not isinstance(a.get("label"), str)
                       or not a["label"].strip() for a in annotations)):
            return "literary_task_requires_source_text_and_structured_annotations"
    elif task_type == "audio_transcription":
        segments = payload.get("segments")
        if (not isinstance(payload.get("audio_asset"), str) or not payload["audio_asset"].strip()
                or not isinstance(payload.get("transcript"), str) or not payload["transcript"].strip()
                or not isinstance(payload.get("language"), str) or not payload["language"].strip()
                or not isinstance(segments, list) or not segments):
            return "audio_task_requires_audio_asset_transcript_language_and_segments"
        for segment in segments:
            if (not isinstance(segment, dict)
                    or not isinstance(segment.get("text"), str) or not segment["text"].strip()
                    or not _is_int(segment.get("start_ms"))
                    or not _is_int(segment.get("end_ms"))
                    or segment["start_ms"] < 0 or segment["end_ms"] <= segment["start_ms"]):
                return "audio_segment_requires_text_and_valid_timestamps"
    elif task_type == "video_understanding":
        frames, speech = payload.get("frames"), payload.get("speech_segments")
        if (not isinstance(payload.get("video_asset"), str) or not payload["video_asset"].strip()
                or not isinstance(frames, list) or not frames
                or not isinstance(speech, list)):
            return "video_task_requires_video_asset_frames_and_speech_annotations"
        for frame in frames:
            if (not isinstance(frame, dict)
                    or not isinstance(frame.get("image_asset"), str) or not frame["image_asset"].strip()
                    or not _is_int(frame.get("timestamp_ms")) or frame["timestamp_ms"] < 0):
                return "video_frame_requires_image_asset_and_timestamp"
        for segment in speech:
            if (not isinstance(segment, dict)
                    or not isinstance(segment.get("text"), str)
                    or not _is_int(segment.get("start_ms"))
                    or not _is_int(segment.get("end_ms"))
                    or segment["start_ms"] < 0 or segment["end_ms"] <= segment["start_ms"]):
                return "video_speech_segment_requires_text_and_valid_timestamps"
        for field in ("subtitle_segments", "caption_segments", "visible_text_segments"):
            annotations = payload.get(field, [])
            if not isinstance(annotations, list):
                return "video_text_annotations_must_be_lists"
            previous_start = -1
            for segment in annotations:
                if (not isinstance(segment, dict)
                        or not isinstance(segment.get("text"), str) or not segment["text"].strip()
                        or not _is_int(segment.get("start_ms"))
                        or not _is_int(segment.get("end_ms"))
                        or segment["start_ms"] < previous_start
                        or segment["start_ms"] < 0
                        or segment["end_ms"] <= segment["start_ms"]):
                    return "video_text_annotation_requires_ordered_text_and_timestamps"
                previous_start = segment["start_ms"]
    elif task_type == "chromium_extraction_workflow":
        modality = payload.get("modality")
        steps = payload.get("steps")
        if modality not in ("audio", "video", "image", "document"):
            return "chromium_workflow_has_unsupported_modality"
        if not isinstance(steps, list) or not 1 <= len(steps) <= 32:
            return "chromium_workflow_requires_bounded_steps"
        for step in steps:
            if (not isinstance(step, dict)
                    or not isinstance(step.get("tool"), str) or not step["tool"].strip()
                    or not isinstance(step.get("parameters"), dict)
                    or not isinstance(step.get("expected_output"), dict)):
                return "chromium_step_requires_tool_parameters_and_expected_output"
        if (not isinstance(payload.get("constraints"), list)
                or not isinstance(payload.get("error_cases"), list)
                or not isinstance(payload.get("result_handling"), dict)):
            return "chromium_workflow_requires_constraints_errors_and_result_handling"
    return None


def normalize_provider_rows(
    stream: Iterable[tuple[dict[str, Any], Any]],
    *,
    card: ProviderDatasetCard,
    review: ProviderReview,
    max_records: int = 500,
    max_row_bytes: int = 1_000_000,
    max_total_bytes: int = 16 * 1024 * 1024,
) -> ProviderIntakeResult:
    """Normalize only registered task records from one reviewed pinned stream.

    Every row must carry a stable experience ID and a real source-family group
    ID. Missing group IDs are rejected instead of inventing one per row, which
    would leak near-duplicates across train/validation partitions.
    """
    review.validate(card)
    for name, value in (("max_records", max_records), ("max_row_bytes", max_row_bytes),
                        ("max_total_bytes", max_total_bytes)):
        if not _is_int(value) or value <= 0:
            raise GaifiaError(name + " must be a positive integer")
    if max_records > 5000 or max_row_bytes > 1_000_000 or max_total_bytes > 16 * 1024 * 1024:
        raise GaifiaError("provider intake limits exceed the hard safety ceiling")

    lines: list[bytes] = []
    rejected: list[str] = []
    seen_ids: set[str] = set()
    seen_content: set[str] = set()
    digest = hashlib.sha256()
    total = 0
    rows_seen = 0
    next_offset = 0

    for index, item in enumerate(stream, 1):
        rows_seen += 1
        if not isinstance(item, tuple) or len(item) != 2:
            raise GaifiaError("provider stream items must be (row, report) pairs")
        row, report = item
        if not isinstance(row, dict):
            rejected.append(f"{index}:row_not_object")
            continue
        next_offset = getattr(report, "next_offset", next_offset)
        raw = row.get("row", row)
        if not isinstance(raw, dict):
            rejected.append(f"{index}:row_payload_not_object")
            continue
        if raw.get("contains_personal_data") is True or raw.get("pii_detected") is True:
            rejected.append(f"{index}:personal_data_flagged")
            continue
        if raw.get("benchmark_contaminated") is True or raw.get("rights_cleared") is False:
            rejected.append(f"{index}:benchmark_or_rights_flagged")
            continue
        experience_id = raw.get("experience_id")
        group_id = raw.get("group_id")
        if not isinstance(experience_id, (str, int)) or not str(experience_id).strip():
            rejected.append(f"{index}:stable_experience_id_required")
            continue
        if not isinstance(group_id, str) or not group_id.strip():
            rejected.append(f"{index}:source_family_group_id_required")
            continue
        content = raw.get("content")
        if isinstance(content, dict):
            payload = content
            content_text = json.dumps(content, ensure_ascii=False, sort_keys=True,
                                      separators=(",", ":"), allow_nan=False)
        elif isinstance(content, str):
            content_text = content
            try:
                payload = json.loads(content)
            except (ValueError, RecursionError):
                rejected.append(f"{index}:content_not_valid_json")
                continue
        else:
            rejected.append(f"{index}:structured_content_required")
            continue
        reason = _validate_task(payload)
        if reason:
            rejected.append(f"{index}:{reason}")
            continue
        if len(content_text.encode("utf-8")) > max_row_bytes:
            rejected.append(f"{index}:row_byte_limit_exceeded")
            continue
        content_hash = hashlib.sha256(" ".join(content_text.casefold().split()).encode("utf-8")).hexdigest()
        eid = str(experience_id).strip()
        if eid in seen_ids or content_hash in seen_content:
            rejected.append(f"{index}:duplicate_experience_or_content")
            continue
        locator = raw.get("source_locator")
        if locator is not None and (not isinstance(locator, str) or not locator.strip()):
            rejected.append(f"{index}:invalid_source_locator")
            continue
        if locator is None:
            locator = f"provider-row:{index}"
        normalized = {
            "experience_id": eid,
            "group_id": group_id.strip(),
            "content": content_text,
            "safety_reviewed": True,
            "contains_personal_data": False,
            "source_locator": locator,
        }
        encoded = (json.dumps(normalized, ensure_ascii=False, sort_keys=True,
                              separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
        if len(lines) >= max_records or total + len(encoded) > max_total_bytes:
            rejected.append(f"{index}:intake_budget_exhausted")
            continue
        lines.append(encoded)
        digest.update(encoded)
        total += len(encoded)
        seen_ids.add(eid)
        seen_content.add(content_hash)

    return ProviderIntakeResult(
        tuple(lines), digest.hexdigest(), rows_seen, len(lines), len(rejected),
        total, next_offset, tuple(rejected[:500]),
    )


__all__ = [
    "ProviderDatasetCard", "ProviderIntakeResult", "ProviderReview",
    "canonical_license", "normalize_provider_rows",
]
