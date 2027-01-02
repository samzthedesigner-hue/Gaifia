"""G92: conservative adapters for multilingual, factual, research and coding tasks.

Only source-provided paired fields are retained. This module does not generate
translations, facts, explanations, bug fixes or annotations.
"""
from __future__ import annotations

from typing import Any
import hashlib
import json

from .core import GaifiaError
from .media_dataset_adapters import HFMediaDatasetPin


def _ids(row: dict[str, Any], pin: HFMediaDatasetPin, family_keys: tuple[str, ...]) -> tuple[str, str, str]:
    if not isinstance(row, dict):
        raise GaifiaError("domain dataset row must be an object")
    eid = row.get("id") or row.get("task_id") or row.get("experience_id")
    if eid is None:
        digest = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
        eid = pin.dataset_id + ":" + digest[:24]
    group = row.get("group_id") or row.get("source_family")
    if not group:
        group = next((row.get(k) for k in family_keys if isinstance(row.get(k), (str, int)) and str(row[k]).strip()), None)
    if not isinstance(group, (str, int)) or not str(group).strip():
        raise GaifiaError("domain task requires a source-family group identity")
    locator = f"hf://datasets/{pin.dataset_id}@{pin.revision}/{pin.config}/{pin.split}/{eid}"
    return str(eid), str(group), locator


def _row(row: dict[str, Any], pin: HFMediaDatasetPin, family_keys: tuple[str, ...], payload: dict[str, Any]) -> dict[str, Any]:
    eid, group, locator = _ids(row, pin, family_keys)
    payload["source_reference"] = locator
    return {"experience_id": eid, "group_id": group, "source_locator": locator, "content": payload}


def adapt_hf_translation_pair(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    required = ("source_text", "source_language", "target_text", "target_language")
    if any(not isinstance(row.get(k), str) or not row[k].strip() for k in required):
        raise GaifiaError("translation row must contain a source-provided aligned text pair and both languages")
    if row["source_language"].casefold() == row["target_language"].casefold():
        raise GaifiaError("translation pair must use distinct language labels")
    return _row(row, pin, ("document_id", "pair_id", "sentence_id"), {
        "task_type": "translation_pair", "task_id": "hf-translation-pair",
        **{k: row[k].strip() for k in required},
    })


def adapt_hf_lexical_entry(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    required = ("lemma", "language", "part_of_speech", "definition")
    if any(not isinstance(row.get(k), str) or not row[k].strip() for k in required):
        raise GaifiaError("lexical row requires lemma, language, part of speech and definition")
    senses = row.get("senses")
    if not isinstance(senses, list) or not senses:
        raise GaifiaError("lexical row requires source-provided sense records")
    return _row(row, pin, ("entry_id", "lexeme_id", "sense_family"), {
        "task_type": "lexical_entry", "task_id": "hf-lexical-entry",
        **{k: row[k].strip() for k in required}, "senses": senses,
    })


def adapt_hf_knowledge_relation(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    required = ("subject", "predicate", "object")
    if any(not isinstance(row.get(k), str) or not row[k].strip() for k in required):
        raise GaifiaError("knowledge relation requires source-provided subject predicate object")
    return _row(row, pin, ("entity_id", "subject_id", "record_id"), {
        "task_type": "knowledge_relation", "task_id": "hf-knowledge-relation",
        **{k: row[k].strip() for k in required},
    })


def adapt_hf_research_abstract(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    title, abstract = row.get("title"), row.get("abstract") or row.get("summary")
    if not isinstance(title, str) or not title.strip() or not isinstance(abstract, str) or not abstract.strip():
        raise GaifiaError("research row requires source-provided title and abstract")
    return _row(row, pin, ("paper_id", "doi", "arxiv_id", "work_id"), {
        "task_type": "research_abstract", "task_id": "hf-research-abstract",
        "title": title.strip(), "abstract": abstract.strip(),
    })


def adapt_hf_tabular_observation(row: dict[str, Any], *, pin: HFMediaDatasetPin,
                                 fields: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(fields, dict) or not fields or not isinstance(row, dict):
        raise GaifiaError("tabular row requires an explicit source schema")
    values = {key: row[key] for key in fields if key in row}
    if not values:
        raise GaifiaError("tabular row has no values matching the declared schema")
    return _row(row, pin, ("record_id", "observation_id", "entity_id"), {
        "task_type": "tabular_observation", "task_id": "hf-tabular-observation",
        "fields": fields, "values": values,
    })


def adapt_hf_instruction_example(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    instruction = row.get("instruction") or row.get("prompt")
    output = row.get("output") or row.get("response") or row.get("completion")
    if not isinstance(instruction, str) or not instruction.strip() or not isinstance(output, str) or not output.strip():
        raise GaifiaError("instruction row requires paired source instruction and expected output")
    return _row(row, pin, ("task_id", "conversation_id", "example_id"), {
        "task_type": "instruction_example", "task_id": "hf-instruction-example",
        "instruction": instruction.strip(), "expected_output": output.strip(),
    })


def adapt_hf_code_review_task(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    source = row.get("code") or row.get("source")
    findings = row.get("review_findings") or row.get("comments") or row.get("findings")
    if not isinstance(source, str) or not source.strip() or not isinstance(findings, list):
        raise GaifiaError("code review row requires source code and source-provided findings")
    return _row(row, pin, ("pull_request_id", "commit_id", "review_id"), {
        "task_type": "code_review_task", "task_id": "hf-code-review",
        "source": source, "review_findings": findings,
    })


def adapt_hf_software_debug_task(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    problem = row.get("problem") or row.get("issue")
    source = row.get("source") or row.get("code")
    tests = row.get("tests") or row.get("test_cases")
    fix = row.get("expected_fix") or row.get("patch") or row.get("solution")
    if (not isinstance(problem, str) or not problem.strip() or not isinstance(source, str) or not source.strip()
            or not isinstance(tests, list) or not tests or not isinstance(fix, str) or not fix.strip()):
        raise GaifiaError("debug row requires problem, source, tests and source-provided fix")
    return _row(row, pin, ("issue_id", "pull_request_id", "task_id"), {
        "task_type": "software_debug_task", "task_id": "hf-software-debug",
        "problem": problem, "source": source, "tests": tests, "expected_fix": fix,
    })


def adapt_hf_document_text(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    text = row.get("text") or row.get("content") or row.get("document")
    language = row.get("language") or row.get("lang")
    if not isinstance(text, str) or not text.strip() or not isinstance(language, str) or not language.strip():
        raise GaifiaError("document row requires source text and an explicit language")
    return _row(row, pin, ("document_id", "article_id", "work_id"), {
        "task_type": "document_text", "task_id": "hf-document-text",
        "text": text, "language": language,
    })


def adapt_hf_narrative_text(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    narrative = row.get("narrative") or row.get("story") or row.get("text")
    if not isinstance(narrative, str) or not narrative.strip():
        raise GaifiaError("narrative row requires source-provided story text")
    payload = {
        "task_type": "narrative_text", "task_id": "hf-narrative-text",
        "narrative": narrative,
    }
    for key in ("title", "genre", "language", "author", "collection"):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            payload[key] = value.strip()
    return _row(row, pin, ("story_id", "work_id", "collection_id"), payload)


def adapt_hf_poetry_text(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    poem = row.get("poem") or row.get("poetry") or row.get("text")
    if not isinstance(poem, str) or not poem.strip():
        raise GaifiaError("poetry row requires source-provided poem text")
    payload = {"task_type": "poetry_text", "task_id": "hf-poetry-text", "poem": poem}
    for key in ("title", "poet", "language", "form", "collection"):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            payload[key] = value.strip()
    return _row(row, pin, ("poem_id", "work_id", "collection_id"), payload)


def adapt_hf_conversation_text(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    turns = row.get("turns") or row.get("messages") or row.get("dialogue")
    if not isinstance(turns, list) or not 2 <= len(turns) <= 500:
        raise GaifiaError("conversation row requires 2..500 ordered speaker turns")
    normalized = []
    for index, turn in enumerate(turns):
        if not isinstance(turn, dict):
            raise GaifiaError("conversation turn must be an object")
        speaker = turn.get("speaker") or turn.get("role")
        text = turn.get("text") or turn.get("content")
        if not isinstance(speaker, str) or not speaker.strip() or not isinstance(text, str) or not text.strip():
            raise GaifiaError("conversation turn requires speaker and text")
        normalized.append({"turn_index": index, "speaker": speaker.strip(), "text": text.strip()})
    payload = {"task_type": "conversation_text", "task_id": "hf-conversation-text",
               "turns": normalized}
    language = row.get("language")
    if isinstance(language, str) and language.strip():
        payload["language"] = language.strip()
    return _row(row, pin, ("conversation_id", "dialogue_id", "thread_id"), payload)


def adapt_hf_text_comprehension(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    context = row.get("context") or row.get("passage") or row.get("document")
    question = row.get("question")
    answer = row.get("answer") or row.get("answers")
    if isinstance(answer, list):
        answer = answer[0] if answer else None
    if any(not isinstance(value, str) or not value.strip()
           for value in (context, question, answer)):
        raise GaifiaError("comprehension row requires paired context, question and source answer")
    return _row(row, pin, ("question_id", "document_id", "article_id"), {
        "task_type": "text_comprehension", "task_id": "hf-text-comprehension",
        "context": context, "question": question, "answer": answer,
    })


def adapt_hf_fact_assertion(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    required = ("subject", "predicate", "object")
    if any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
        raise GaifiaError("fact row requires source-provided subject, predicate and object")
    qualifiers = row.get("qualifiers", {})
    if not isinstance(qualifiers, dict):
        raise GaifiaError("fact qualifiers must be a source-provided object")
    return _row(row, pin, ("fact_id", "statement_id", "entity_id"), {
        "task_type": "fact_assertion", "task_id": "hf-fact-assertion",
        **{key: row[key].strip() for key in required}, "qualifiers": qualifiers,
    })


def adapt_hf_scientific_claim(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    required = ("claim", "evidence", "method", "uncertainty")
    if any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
        raise GaifiaError("scientific claim requires source-provided claim, evidence, method and uncertainty")
    return _row(row, pin, ("study_id", "paper_id", "experiment_id"), {
        "task_type": "scientific_claim", "task_id": "hf-scientific-claim",
        **{key: row[key].strip() for key in required},
    })


def adapt_hf_temporal_event(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    event, start = row.get("event") or row.get("description"), row.get("start_time") or row.get("date")
    if not isinstance(event, str) or not event.strip() or not isinstance(start, str) or not start.strip():
        raise GaifiaError("temporal event requires source-provided event and start time")
    participants = row.get("participants", [])
    if not isinstance(participants, list):
        raise GaifiaError("temporal event participants must be a list")
    payload = {
        "task_type": "temporal_event", "task_id": "hf-temporal-event",
        "event": event.strip(), "start_time": start.strip(), "participants": participants,
    }
    end = row.get("end_time")
    if isinstance(end, str) and end.strip():
        payload["end_time"] = end.strip()
    return _row(row, pin, ("event_id", "event_group", "source_id"), payload)


def adapt_hf_mathematical_proof(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    required = ("problem", "proof", "conclusion")
    if any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
        raise GaifiaError("proof row requires source-provided problem, proof and conclusion")
    assumptions = row.get("assumptions", [])
    if not isinstance(assumptions, list):
        raise GaifiaError("proof assumptions must be a list")
    return _row(row, pin, ("problem_id", "theorem_id", "proof_id"), {
        "task_type": "mathematical_proof", "task_id": "hf-mathematical-proof",
        **{key: row[key].strip() for key in required}, "assumptions": assumptions,
    })


def adapt_hf_algorithmic_task(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    problem = row.get("problem") or row.get("prompt")
    algorithm = row.get("algorithm") or row.get("solution")
    complexity = row.get("complexity") or row.get("time_complexity")
    cases = row.get("test_cases") or row.get("tests")
    if (any(not isinstance(value, str) or not value.strip()
            for value in (problem, algorithm, complexity))
            or not isinstance(cases, list) or not cases
            or any(not isinstance(case, dict) for case in cases)):
        raise GaifiaError("algorithmic task requires problem, reference algorithm, complexity and test cases")
    return _row(row, pin, ("problem_id", "task_id", "contest_id"), {
        "task_type": "algorithmic_task", "task_id": "hf-algorithmic-task",
        "problem": problem, "algorithm": algorithm, "complexity": complexity,
        "test_cases": cases,
    })


def adapt_hf_chromium_workflow(row: dict[str, Any], *, pin: HFMediaDatasetPin) -> dict[str, Any]:
    from .chromium_extraction_workflow import TOOL_SPECS
    modality = row.get("modality")
    steps = row.get("steps")
    outputs = row.get("requested_outputs") or row.get("target_outputs")
    if modality not in {"audio", "video", "image", "document"}:
        raise GaifiaError("Chromium workflow row requires a supported media modality")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 32:
        raise GaifiaError("Chromium workflow row requires 1..32 ordered steps")
    if not isinstance(outputs, list) or not outputs or any(not isinstance(x, str) or not x.strip() for x in outputs):
        raise GaifiaError("Chromium workflow row requires named requested outputs")
    normalized = []
    seen = set()
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise GaifiaError("Chromium workflow steps must be objects")
        tool = step.get("tool_id") or step.get("tool")
        parameters = step.get("parameters", {})
        dependencies = step.get("depends_on", [])
        spec = TOOL_SPECS.get(tool) if isinstance(tool, str) else None
        expected_output = step.get("expected_output")
        if (spec is None or modality not in spec.modalities
                or not isinstance(parameters, dict) or not isinstance(dependencies, list)
                or not isinstance(expected_output, dict)
                or any(not isinstance(dep, str) or dep not in seen for dep in dependencies)):
            raise GaifiaError("Chromium workflow step has an unknown tool, invalid modality or dependency")
        if any(not isinstance(key, str) for key in parameters):
            raise GaifiaError("Chromium workflow parameters must use named fields")
        step_id = step.get("step_id") or f"step-{index + 1}"
        if not isinstance(step_id, str) or not step_id.strip() or step_id in seen:
            raise GaifiaError("Chromium workflow step IDs must be unique and non-empty")
        normalized.append({
            "step_id": step_id, "tool": tool, "tool_id": tool,
            "parameters": parameters, "expected_output": expected_output,
            "depends_on": dependencies,
        })
        seen.add(step_id)
    constraints = row.get("constraints")
    error_cases = row.get("error_cases")
    result_handling = row.get("result_handling")
    if (not isinstance(constraints, list) or not isinstance(error_cases, list)
            or not isinstance(result_handling, dict)):
        raise GaifiaError("Chromium workflow row requires constraints, error cases and result handling")
    return _row(row, pin, ("workflow_id", "task_id", "scenario_id"), {
        "task_type": "chromium_extraction_workflow",
        "task_id": "hf-chromium-extraction-workflow",
        "modality": modality, "steps": normalized,
        "requested_outputs": list(outputs), "constraints": constraints,
        "error_cases": error_cases, "result_handling": result_handling,
    })


__all__ = [
    "adapt_hf_translation_pair", "adapt_hf_lexical_entry", "adapt_hf_knowledge_relation",
    "adapt_hf_research_abstract", "adapt_hf_tabular_observation",
    "adapt_hf_instruction_example", "adapt_hf_code_review_task",
    "adapt_hf_software_debug_task", "adapt_hf_document_text",
    "adapt_hf_narrative_text", "adapt_hf_poetry_text",
    "adapt_hf_conversation_text", "adapt_hf_text_comprehension",
    "adapt_hf_fact_assertion", "adapt_hf_scientific_claim",
    "adapt_hf_temporal_event", "adapt_hf_mathematical_proof",
    "adapt_hf_algorithmic_task", "adapt_hf_chromium_workflow",
]
