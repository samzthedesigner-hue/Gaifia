"""Curated discovery seeds for broad software-engineering curriculum.

Entries are discovery hints, not assertions that a dataset is currently public,
licensed, or available. Resolve each through the HF Hub and pin an immutable
revision before any rows are streamed.
"""
from __future__ import annotations

from dataclasses import dataclass

from .core import GaifiaError
from .remote_dataset_stream import search_huggingface_domain


@dataclass(frozen=True, slots=True)
class CodeDatasetSeed:
    dataset_id: str
    competencies: tuple[str, ...]
    discovery_query: str
    status: str = "discovery_required"


CODE_DATASET_SEEDS = (
    CodeDatasetSeed("bigcode/the-stack-v2", ("repository_code", "multilingual_programming", "software_structure"), "The Stack v2 source code"),
    CodeDatasetSeed("bigcode/the-stack-v2-dedup", ("repository_code", "deduplication", "software_structure"), "The Stack v2 deduplicated code"),
    CodeDatasetSeed("bigcode/starcoderdata", ("multilingual_programming", "code_completion", "repository_code"), "StarCoder code dataset"),
    CodeDatasetSeed("code_search_net", ("code_search", "docstring_alignment", "retrieval"), "CodeSearchNet"),
    CodeDatasetSeed("mbpp", ("python_problem_solving", "unit_tests", "program_synthesis"), "MBPP"),
    CodeDatasetSeed("openai_humaneval", ("python_problem_solving", "unit_tests", "program_synthesis"), "HumanEval"),
    CodeDatasetSeed("deepmind/code_contests", ("competitive_programming", "algorithms", "reasoning"), "CodeContests"),
    CodeDatasetSeed("google-research-datasets/mbpp", ("python_problem_solving", "unit_tests"), "MBPP programming problems"),
    CodeDatasetSeed("m-a-p/CodeFeedback-Filtered-Instruction", ("code_instruction", "debugging", "code_explanation"), "code instruction feedback"),
    CodeDatasetSeed("HuggingFaceH4/CodeAlpaca_20K", ("code_instruction", "code_explanation"), "CodeAlpaca instruction dataset"),
    CodeDatasetSeed("bigcode/commitpackft", ("commit_messages", "repository_changes", "code_review"), "CommitPack code changes"),
    CodeDatasetSeed("bigcode/the-stack-smol", ("multilingual_programming", "repository_code"), "The Stack Smol"),
)


def discover_code_dataset_candidates(*, per_query_limit: int = 20) -> tuple[dict, ...]:
    if isinstance(per_query_limit, bool) or not 1 <= per_query_limit <= 50:
        raise GaifiaError("code dataset discovery limit must be in 1..50")
    # Live Hub search is authoritative. Seed IDs are returned separately as
    # hints and are never treated as verified until Hub metadata resolves.
    found = search_huggingface_domain("programming", limit=per_query_limit)
    unique = {}
    for row in found:
        dataset_id = row.get("dataset_id") or row.get("id")
        if isinstance(dataset_id, str) and dataset_id:
            unique[dataset_id] = row
    return tuple(unique.values())


def code_dataset_seed(dataset_id: str) -> CodeDatasetSeed:
    if not isinstance(dataset_id, str):
        raise GaifiaError("dataset id must be text")
    for seed in CODE_DATASET_SEEDS:
        if seed.dataset_id == dataset_id:
            return seed
    raise GaifiaError("unknown code dataset seed")


__all__ = ["CODE_DATASET_SEEDS", "CodeDatasetSeed",
           "code_dataset_seed", "discover_code_dataset_candidates"]
