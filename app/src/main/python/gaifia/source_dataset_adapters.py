"""G81: conservative source-specific adapters for streamed public datasets.

Only records that can be converted without guessing are emitted. The adapters
produce G77-compatible typed rows; they do not claim broad language/programming
understanding and never execute supplied code.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
from typing import Any, Iterable

from .core import GaifiaError
from .media_dataset_adapters import (
    HFMediaDatasetPin, adapt_hf_audio_record, adapt_hf_video_record,
)
from .text_dataset_adapters import (
    adapt_hf_conversation_row, adapt_hf_document_row,
    adapt_hf_narrative_row, adapt_hf_poetry_row,
)
from .general_domain_adapters import (
    adapt_hf_translation_pair, adapt_hf_lexical_entry, adapt_hf_knowledge_relation,
    adapt_hf_research_abstract, adapt_hf_tabular_observation,
    adapt_hf_instruction_example, adapt_hf_code_review_task,
    adapt_hf_software_debug_task, adapt_hf_text_comprehension,
    adapt_hf_fact_assertion, adapt_hf_scientific_claim, adapt_hf_temporal_event,
    adapt_hf_mathematical_proof, adapt_hf_algorithmic_task,
    adapt_hf_chromium_workflow,
)

_EQUATION = re.compile(r"^\s*(-?\d+)\s*([+*])\s*(-?\d+)\s*=\s*(-?\d+)\s*$")


def _identity(row: dict[str, Any], dataset_id: str, index: int) -> tuple[str, str, str]:
    prompt = row.get("question") or row.get("text") or row.get("prompt") or row.get("problem")
    if not isinstance(prompt, str) or not prompt.strip():
        raise GaifiaError("source row has no usable prompt")
    digest = hashlib.sha256(" ".join(prompt.casefold().split()).encode()).hexdigest()
    stable_key = row.get("id") or row.get("task_id")
    eid = str(stable_key or f"{dataset_id}:{digest[:20]}")
    group = row.get("group_id") or row.get("source_family")
    if not group and row.get("task_id") is not None:
        group = f"{dataset_id}:task-family:{row['task_id']}"
    if not group and dataset_id.casefold().endswith("gsm8k"):
        template = re.sub(r"-?\d+(?:[,.]\d+)?", "<number>", prompt.casefold())
        template = " ".join(re.sub(r"[^a-z<> ]", " ", template).split())
        group = f"{dataset_id}:template:{hashlib.sha256(template.encode()).hexdigest()[:20]}"
    if not isinstance(group, str) or not group.strip():
        raise GaifiaError("stable source-family group_id is required; adapter will not fabricate one")
    return eid, group, prompt.strip()


def _gsm8k(row: dict[str, Any], dataset_id: str, index: int) -> dict[str, Any]:
    eid, group, question = _identity(row, dataset_id, index)
    answer = row.get("answer")
    if not isinstance(answer, str):
        raise GaifiaError("GSM8K answer must be text")
    # Accept only a clearly stated final binary equation; never infer an
    # operation from the prose or silently turn a word problem into arithmetic.
    candidates = [line.strip().replace(",", "") for line in answer.splitlines() if line.strip()]
    final_match = re.search(r"####\s*(-?\d+)\s*$", answer.strip())
    final_value = int(final_match.group(1)) if final_match else None
    equation = None
    for line in reversed(candidates):
        match = _EQUATION.fullmatch(line)
        if match and (final_value is None or int(match.group(4)) == final_value):
            equation = match
            break
    if equation is None:
        raise GaifiaError("GSM8K row lacks an explicit supported binary equation matching its final answer")
    x, operator, y, output = equation.groups()
    x, y, output = int(x), int(y), int(output)
    expected = x + y if operator == "+" else x * y
    if expected != output:
        raise GaifiaError("GSM8K final equation is arithmetically inconsistent")
    return {
        "experience_id": eid, "group_id": group,
        "source_locator": str(row.get("source_locator") or f"row/{index}"),
        "content": {"task_type": "arithmetic", "task_id": "gsm8k-explicit-equation",
                    "x": x, "y": y, "output": output,
                    "source_question_digest": hashlib.sha256(question.encode()).hexdigest()},
    }


def _ast_metrics(source: str) -> dict[str, int]:
    if len(source.encode("utf-8")) > 100_000:
        raise GaifiaError("MBPP solution exceeds static-analysis byte limit")
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise GaifiaError("MBPP solution is not valid Python syntax") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > 10_000:
        raise GaifiaError("MBPP solution exceeds AST node limit")
    return {
        "node_count": len(nodes),
        "function_count": sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in nodes),
        "class_count": sum(isinstance(n, ast.ClassDef) for n in nodes),
        "call_count": sum(isinstance(n, ast.Call) for n in nodes),
        "loop_count": sum(isinstance(n, (ast.For, ast.AsyncFor, ast.While)) for n in nodes),
        "conditional_count": sum(isinstance(n, ast.If) for n in nodes),
    }


def _mbpp(row: dict[str, Any], dataset_id: str, index: int) -> dict[str, Any]:
    eid, group, prompt = _identity(row, dataset_id, index)
    code = row.get("code") or row.get("solution")
    if not isinstance(code, str) or not code.strip():
        raise GaifiaError("MBPP row requires a reference solution for static structure tasks")
    # This is deliberately a syntax/structure exercise, not a correctness test.
    expected = _ast_metrics(code)
    return {
        "experience_id": eid, "group_id": group,
        "source_locator": str(row.get("source_locator") or f"row/{index}"),
        "content": {"task_type": "python_structure", "task_id": "mbpp-static-ast-shape",
                    "source": code, "expected": expected,
                    "problem_digest": hashlib.sha256(prompt.encode()).hexdigest()},
    }


def _programming_task(
    row: dict[str, Any], dataset_id: str, index: int,
    *, default_language: str | None = None,
) -> dict[str, Any]:
    eid, group, prompt = _identity(row, dataset_id, index)
    solution = row.get("reference_solution") or row.get("canonical_solution") or row.get("code") or row.get("solution")
    tests = row.get("tests") or row.get("test_list") or row.get("test")
    if isinstance(tests, str) and tests.strip():
        tests = [tests]
    language = row.get("language") or default_language
    if not isinstance(solution, str) or not solution.strip():
        raise GaifiaError("programming task requires a reference solution")
    if not isinstance(language, str) or not language.strip():
        raise GaifiaError("programming task requires an explicit language")
    if language.strip().casefold() != "python":
        raise GaifiaError("native executable correctness tasks currently support Python only")
    if not isinstance(tests, list) or not tests:
        raise GaifiaError("programming task requires source-provided test cases")

    # HumanEval-style canonical_solution fields may contain only the indented
    # function body. Combine them with the source-provided prompt only when the
    # result parses as a complete function; never infer or generate a body.
    try:
        solution_tree = ast.parse(solution)
    except (SyntaxError, ValueError, RecursionError):
        solution_tree = None
    if solution_tree is None or not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for node in solution_tree.body
    ):
        try:
            combined = prompt.rstrip() + "\n" + solution.lstrip("\n")
            combined_tree = ast.parse(combined)
        except (SyntaxError, ValueError, RecursionError) as exc:
            raise GaifiaError("reference solution must be a complete Python function or a valid prompt/body pair") from exc
        if not any(isinstance(node, ast.FunctionDef) for node in combined_tree.body):
            raise GaifiaError("programming reference solution has no top-level function")
        solution = combined
        solution_tree = combined_tree

    function_names = [
        node.name for node in solution_tree.body if isinstance(node, ast.FunctionDef)
    ]
    if len(function_names) != 1:
        raise GaifiaError("programming reference must define exactly one top-level function")
    function_name = function_names[0]

    normalized_tests = []
    for test in tests:
        if isinstance(test, dict):
            args = test.get("args")
            kwargs = test.get("kwargs", {})
            expected = test.get("expected")
            if not isinstance(args, list) or "expected" not in test or not isinstance(kwargs, dict):
                raise GaifiaError("typed programming tests require args[], expected and optional kwargs")
        elif isinstance(test, str) and test.strip():
            try:
                test_module = ast.parse(test)
            except (SyntaxError, ValueError, RecursionError) as exc:
                raise GaifiaError("programming assertion test is not valid Python syntax") from exc
            if len(test_module.body) != 1 or not isinstance(test_module.body[0], ast.Assert):
                raise GaifiaError("only one source-provided assert expression per programming test is supported")
            expression = test_module.body[0].test
            if (not isinstance(expression, ast.Compare) or len(expression.ops) != 1
                    or not isinstance(expression.ops[0], ast.Eq)
                    or len(expression.comparators) != 1
                    or not isinstance(expression.left, ast.Call)
                    or not isinstance(expression.left.func, ast.Name)
                    or expression.left.func.id not in {function_name, "candidate"}):
                raise GaifiaError("assertion tests must compare one direct function call with a literal expected value")
            if any(keyword.arg is None for keyword in expression.left.keywords):
                raise GaifiaError("programming tests cannot use keyword argument unpacking")
            try:
                args = [ast.literal_eval(value) for value in expression.left.args]
                kwargs = {keyword.arg: ast.literal_eval(keyword.value)
                          for keyword in expression.left.keywords}
                expected = ast.literal_eval(expression.comparators[0])
                json.dumps({"args": args, "kwargs": kwargs, "expected": expected},
                           allow_nan=False)
            except (ValueError, TypeError, OverflowError) as exc:
                raise GaifiaError("programming tests must use bounded JSON-compatible literal values") from exc
        else:
            raise GaifiaError("programming tests must be typed objects or source assert expressions")
        try:
            json.dumps({"args": args, "kwargs": kwargs, "expected": expected}, allow_nan=False)
        except (TypeError, ValueError, OverflowError) as exc:
            raise GaifiaError("programming tests must contain JSON-compatible literal values") from exc
        normalized_tests.append({"args": args, "kwargs": kwargs, "expected": expected})

    payload = {
        "task_type": "programming_task", "task_id": str(row.get("task_id") or eid),
        "prompt": prompt, "language": language.strip(),
        "reference_solution": solution,
        "tests": normalized_tests,
        "source_reference": str(row.get("source_reference") or f"{dataset_id}/row/{eid}"),
    }
    return {
        "experience_id": eid, "group_id": group,
        "source_locator": str(row.get("source_locator") or f"{dataset_id}/row/{index}"),
        "content": payload,
    }


def _algorithmic_task(row: dict[str, Any], dataset_id: str, index: int) -> dict[str, Any]:
    eid, group, problem = _identity(row, dataset_id, index)
    algorithm = row.get("algorithm") or row.get("approach")
    complexity = row.get("complexity") or row.get("time_complexity")
    tests = row.get("test_cases") or row.get("tests")
    source_reference = row.get("source_reference") or f"{dataset_id}/row/{eid}"
    if not isinstance(algorithm, str) or not algorithm.strip():
        raise GaifiaError("algorithmic task requires a source-provided algorithm description")
    if not isinstance(complexity, str) or not complexity.strip():
        raise GaifiaError("algorithmic task requires a source-provided complexity annotation")
    if not isinstance(tests, list) or not tests:
        raise GaifiaError("algorithmic task requires source-provided test cases")
    return {
        "experience_id": eid, "group_id": group,
        "source_locator": str(row.get("source_locator") or f"{dataset_id}/row/{index}"),
        "content": {
            "task_type": "algorithmic_task", "task_id": str(row.get("task_id") or eid),
            "problem": problem, "algorithm": algorithm.strip(),
            "complexity": complexity.strip(), "test_cases": tests,
            "source_reference": str(source_reference),
        },
    }


def _typed_v1(row: dict[str, Any], dataset_id: str, index: int) -> dict[str, Any]:
    """Pass through explicitly annotated multimodal/language task records.

    This adapter does not manufacture labels: the source must supply stable
    experience/group IDs and a structured task payload which G77 validates.
    """
    experience_id = row.get("experience_id")
    group_id = row.get("group_id")
    content = row.get("content")
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except (ValueError, RecursionError) as exc:
            raise GaifiaError("typed dataset content string must contain valid JSON") from exc
    if not isinstance(experience_id, (str, int)) or not str(experience_id).strip():
        raise GaifiaError("typed dataset row requires stable experience_id")
    if not isinstance(group_id, str) or not group_id.strip():
        raise GaifiaError("typed dataset row requires genuine source-family group_id")
    if not isinstance(content, dict):
        raise GaifiaError("typed dataset row requires structured content annotations")
    return {
        "experience_id": str(experience_id).strip(),
        "group_id": group_id.strip(),
        "source_locator": str(row.get("source_locator") or f"row/{index}"),
        "content": content,
    }


def _code_source_v1(row: dict[str, Any], dataset_id: str, index: int) -> dict[str, Any]:
    """Normalize one already rights-cleared file from a pinned code forge."""
    required = ("provider", "revision", "license_id", "path", "language",
                "source", "sha256")
    if any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
        raise GaifiaError("code source row requires provider, revision, licence, path, language, source and SHA-256")
    if row["provider"] not in {"github", "gitlab", "codeberg", "software_heritage", "sourceforge"}:
        raise GaifiaError("unsupported code source provider")
    if not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
        raise GaifiaError("code source row requires a SHA-256 content digest")
    if row["provider"] == "software_heritage":
        if not re.fullmatch(r"swh:1:cnt:[0-9a-f]{40}(?:;.*)?", row["path"]):
            raise GaifiaError("Software Heritage code path must be a content SWHID")
    else:
        from .code_source_providers import _safe_path
        _safe_path(row["path"])
        if row["provider"] == "sourceforge" and not re.fullmatch(r"[0-9a-f]{40,64}", row["revision"]):
            raise GaifiaError("SourceForge imported code requires an immutable full commit SHA")
    source = row["source"]
    source_bytes = source.encode("utf-8")
    if len(source_bytes) > 250_000 or "\x00" in source:
        raise GaifiaError("code source file exceeds size limit or contains binary data")
    if hashlib.sha256(source_bytes).hexdigest() != row["sha256"]:
        raise GaifiaError("code source content digest does not match supplied SHA-256")
    experience_id = row.get("experience_id") or f"{dataset_id}:{row['revision']}:{row['path']}"
    group_id = row.get("group_id") or row.get("repository")
    if not isinstance(group_id, str) or not group_id.strip():
        raise GaifiaError("code source repository-family group_id is required")
    return {
        "experience_id": str(experience_id),
        "group_id": group_id.strip(),
        "source_locator": f"{row['provider']}:{dataset_id}@{row['revision']}:{row['path']}",
        "content": {
            "task_type": "code_artifact",
            "task_id": str(row.get("task_id") or "pinned-source-file"),
            "provider": row["provider"], "repository": str(row.get("repository") or dataset_id),
            "revision": row["revision"], "license_id": row["license_id"],
            "path": row["path"], "language": row["language"],
            "source": source, "sha256": row["sha256"],
        },
    }


def _codevault_v1(row: dict[str, Any], dataset_id: str, index: int) -> dict[str, Any]:
    """Accept only the canonical pending-review row emitted by codevault_read_api."""
    experience_id = row.get("experience_id")
    group_id = row.get("group_id")
    source_locator = row.get("source_locator")
    content = row.get("content")
    if not isinstance(experience_id, str) or not experience_id.startswith("codevault:"):
        raise GaifiaError("CodeVault row requires a stable CodeVault experience ID")
    if not isinstance(group_id, str) or not group_id.strip():
        raise GaifiaError("CodeVault row requires a repository-family group ID")
    if not isinstance(source_locator, str) or not source_locator.startswith("codevault:"):
        raise GaifiaError("CodeVault row requires its source-file locator")
    if not isinstance(content, dict) or content.get("task_type") != "code_artifact_candidate":
        raise GaifiaError("CodeVault row must remain a pending code-artifact candidate")
    if content.get("provider") != "codevault" or content.get("review_status") != "pending":
        raise GaifiaError("CodeVault source candidates cannot bypass provenance review")
    if content.get("content_truncated") is True or content.get("training_eligible") is False:
        raise GaifiaError("CodeVault D1 previews and incomplete content are review-only, not training rows")
    required = ("repository", "path", "language", "source", "sha256", "source_reference")
    if any(not isinstance(content.get(key), str) or not content[key].strip() for key in required):
        raise GaifiaError("CodeVault candidate is missing source content or provenance")
    if not re.fullmatch(r"[0-9a-f]{64}", content["sha256"]):
        raise GaifiaError("CodeVault candidate digest must be SHA-256")
    if hashlib.sha256(content["source"].encode("utf-8")).hexdigest() != content["sha256"]:
        raise GaifiaError("CodeVault candidate source digest does not match")
    return {"experience_id": experience_id, "group_id": group_id,
            "source_locator": source_locator, "content": content}


def adapt_source_rows(dataset_id: str, source_format: str,
                      rows: Iterable[dict[str, Any]], *, max_records: int = 500,
                      max_row_bytes: int = 1_000_000, revision: str | None = None,
                      config: str = "default", split: str = "train") -> tuple[tuple[dict[str, Any], ...], tuple[str, ...]]:
    """Convert bounded provider rows into G77 canonical typed records."""
    if not isinstance(dataset_id, str):
        raise GaifiaError("dataset identity must be text")
    valid_identity = (re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+){1,4}", dataset_id)
                      if source_format == "code_source_v1" else
                      re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", dataset_id))
    if not valid_identity:
        raise GaifiaError("dataset identity must be a valid provider/project path")
    supported_formats = {
        "gsm8k", "mbpp", "gaifia_typed_v1", "code_source_v1", "codevault_v1",
        "hf_document_text", "hf_narrative_text", "hf_poetry_text",
        "hf_conversation_text", "hf_audio_aligned", "hf_video_aligned",
        "hf_translation_pair", "hf_lexical_entry", "hf_knowledge_relation",
        "hf_research_abstract", "hf_tabular_observation", "hf_instruction_example",
        "hf_code_review_task", "hf_software_debug_task", "hf_text_comprehension",
        "hf_fact_assertion", "hf_scientific_claim", "hf_temporal_event",
        "hf_mathematical_proof", "hf_algorithmic_task", "hf_chromium_workflow",
        "mbpp_programming_task", "human_eval_programming_task",
        "programming_task_v1", "algorithmic_task_v1",
    }
    if source_format not in supported_formats:
        raise GaifiaError("unregistered source-specific adapter")
    if isinstance(max_records, bool) or not 1 <= max_records <= 5000:
        raise GaifiaError("max_records must be in 1..5000")
    if isinstance(max_row_bytes, bool) or not 1 <= max_row_bytes <= 1_000_000:
        raise GaifiaError("max_row_bytes must be in 1..1000000")
    decoder = {"gsm8k": _gsm8k, "mbpp": _mbpp,
               "gaifia_typed_v1": _typed_v1, "code_source_v1": _code_source_v1, "codevault_v1": _codevault_v1,
               "mbpp_programming_task": lambda row, did, i: _programming_task(row, did, i, default_language="python"),
               "human_eval_programming_task": lambda row, did, i: _programming_task(row, did, i, default_language="python"),
               "programming_task_v1": _programming_task,
               "algorithmic_task_v1": _algorithmic_task}.get(source_format)
    if source_format.startswith("hf_"):
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise GaifiaError("HF text/media adapters require a pinned 40-character revision")
        media_pin = HFMediaDatasetPin(dataset_id, revision, config, split)

        def _experience(row: dict[str, Any]) -> str:
            value = row.get("experience_id") or row.get("id") or row.get("audio_id") or row.get("video_id")
            if not isinstance(value, (str, int)) or not str(value).strip():
                raise GaifiaError("media/text row requires a stable source record ID")
            return str(value)

        def _group(row: dict[str, Any], keys: tuple[str, ...]) -> str:
            value = row.get("group_id") or row.get("source_family")
            if not value:
                value = next((row.get(key) for key in keys if row.get(key)), None)
            if not isinstance(value, (str, int)) or not str(value).strip():
                raise GaifiaError("media/text row requires a stable source-family group ID")
            return str(value)

        decoders = {
            "hf_document_text": lambda row, did, i: adapt_hf_document_row(row, pin=media_pin),
            "hf_narrative_text": lambda row, did, i: adapt_hf_narrative_row(row, pin=media_pin),
            "hf_poetry_text": lambda row, did, i: adapt_hf_poetry_row(row, pin=media_pin),
            "hf_conversation_text": lambda row, did, i: adapt_hf_conversation_row(row, pin=media_pin),
            "hf_audio_aligned": lambda row, did, i: adapt_hf_audio_record(
                row, pin=media_pin, experience_id=_experience(row),
                group_id=_group(row, ("speaker_id", "recording_id", "session_id"))),
            "hf_video_aligned": lambda row, did, i: adapt_hf_video_record(
                row, pin=media_pin, experience_id=_experience(row),
                group_id=_group(row, ("video_id", "clip_id", "source_video_id"))),
            "hf_translation_pair": lambda row, did, i: adapt_hf_translation_pair(row, pin=media_pin),
            "hf_lexical_entry": lambda row, did, i: adapt_hf_lexical_entry(row, pin=media_pin),
            "hf_knowledge_relation": lambda row, did, i: adapt_hf_knowledge_relation(row, pin=media_pin),
            "hf_research_abstract": lambda row, did, i: adapt_hf_research_abstract(row, pin=media_pin),
            "hf_tabular_observation": lambda row, did, i: adapt_hf_tabular_observation(
                row, pin=media_pin, fields=row.get("fields") or row.get("schema")),
            "hf_instruction_example": lambda row, did, i: adapt_hf_instruction_example(row, pin=media_pin),
            "hf_code_review_task": lambda row, did, i: adapt_hf_code_review_task(row, pin=media_pin),
            "hf_software_debug_task": lambda row, did, i: adapt_hf_software_debug_task(row, pin=media_pin),
            "hf_text_comprehension": lambda row, did, i: adapt_hf_text_comprehension(row, pin=media_pin),
            "hf_fact_assertion": lambda row, did, i: adapt_hf_fact_assertion(row, pin=media_pin),
            "hf_scientific_claim": lambda row, did, i: adapt_hf_scientific_claim(row, pin=media_pin),
            "hf_temporal_event": lambda row, did, i: adapt_hf_temporal_event(row, pin=media_pin),
            "hf_mathematical_proof": lambda row, did, i: adapt_hf_mathematical_proof(row, pin=media_pin),
            "hf_algorithmic_task": lambda row, did, i: adapt_hf_algorithmic_task(row, pin=media_pin),
            "hf_chromium_workflow": lambda row, did, i: adapt_hf_chromium_workflow(row, pin=media_pin),
        }
        decoder = decoders[source_format]
    if decoder is None:
        raise GaifiaError("unregistered source-specific adapter")
    accepted, rejected = [], []
    seen_ids, seen_content = set(), set()
    for index, row in enumerate(rows, 1):
        if index > max_records:
            rejected.append(f"{index}:record_budget_exhausted")
            break
        if not isinstance(row, dict):
            rejected.append(f"{index}:row_not_object")
            continue
        source_row = row.get("row", row)
        if not isinstance(source_row, dict):
            rejected.append(f"{index}:row_payload_not_object")
            continue
        try:
            normalized = decoder(source_row, dataset_id, index)
            encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            if len(encoded) > max_row_bytes:
                raise GaifiaError("normalized row exceeds byte limit")
            eid = normalized["experience_id"]
            digest = hashlib.sha256(encoded).hexdigest()
            if eid in seen_ids or digest in seen_content:
                raise GaifiaError("duplicate source row")
            seen_ids.add(eid)
            seen_content.add(digest)
            accepted.append(normalized)
        except (GaifiaError, TypeError, ValueError) as exc:
            rejected.append(f"{index}:{str(exc)[:180]}")
    return tuple(accepted), tuple(rejected)


__all__ = ["adapt_source_rows"]
