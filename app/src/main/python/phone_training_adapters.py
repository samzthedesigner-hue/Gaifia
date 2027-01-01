"""G0-G60 external-data adapters for validated language and code-structure tasks.

These adapters consume bounded, provenance-bound rows from the same DACS stream
as the existing arithmetic/relational learners. They do not use neural weights,
execute imported code, or claim broad language/programming mastery.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from gaifia.dacs import DemandActivatedSubsystems
from gaifia.g25_curriculum import Experience, split_experiences
from gaifia.language_frontend import LanguageLexicon, ParseStatus, parse_controlled_utterance
from gaifia.programming_analysis import analyze_python_source
from gaifia.persistent_store import PersistentCognitiveStore


def _expected_language(obj):
    fields = ("construction", "speech_act", "task_family", "subject", "relation",
              "object", "polarity", "question_kind", "target", "action")
    return {key: obj.get(key) for key in fields}


def _actual_language(parsed):
    meaning = parsed.meaning
    if meaning is None:
        return None
    return {
        "construction": meaning.construction,
        "speech_act": meaning.speech_act.value,
        "task_family": meaning.task_family.value,
        "subject": meaning.subject,
        "relation": meaning.relation,
        "object": meaning.object,
        "polarity": meaning.polarity,
        "question_kind": meaning.question_kind,
        "target": meaning.target,
        "action": meaning.action,
    }


def _program_counts(source):
    result = analyze_python_source(source)
    return {"node_count": result.node_count, "function_count": result.function_count,
            "class_count": result.class_count, "call_count": result.call_count,
            "loop_count": result.loop_count, "conditional_count": result.conditional_count}


def train_auxiliary_dataset_adapters(state_dir, dataset_id, local_filename=None, *, rows=None, revision=None, max_records=5000, max_total_bytes=50*1024*1024):
    """Run validated auxiliary adapters over DACS-staged or bounded provider rows.

    language_construction rows are grammar-supervision/evaluation examples.
    python_structure rows are static syntax-analysis supervision/evaluation.
    Each task is split by source group before validation. Only a task whose
    held-out rows all match is promoted to durable validated competence records.
    """
    if isinstance(max_records, bool) or not isinstance(max_records, int) or not 1 <= max_records <= 5000:
        raise GaifiaError("auxiliary adapter max_records must be within 1..5000")
    if isinstance(max_total_bytes, bool) or not isinstance(max_total_bytes, int) or not 1 <= max_total_bytes <= 50*1024*1024:
        raise GaifiaError("auxiliary adapter byte budget must be within 1..50 MiB")
    state = Path(state_dir)
    if rows is None:
        meta = None
        for path in (state / "datasets" / "staged").glob("*.metadata.json"):
            try:
                candidate = json.loads(path.read_text(encoding="utf-8"))
                if candidate.get("dataset_id") == dataset_id:
                    meta = candidate
                    break
            except (OSError, ValueError):
                continue
        if meta is None:
            raise GaifiaError("dataset provenance metadata is missing")
        revision = str(meta.get("revision", "unknown"))
        dacs = DemandActivatedSubsystems(state, warm_limit_bytes=8*1024*1024,
                                         hot_limit_bytes=2*1024*1024)
        resource_id = "staged:" + dataset_id + ":" + str(local_filename)
        row_stream = dacs.stream_lines(resource_id, max_bytes=50*1024*1024,
                                       max_records=5000, max_line_bytes=1_000_000)
    else:
        if not isinstance(revision, str) or not revision.strip():
            raise GaifiaError("remote auxiliary rows require a pinned revision")
        row_stream = rows
    groups = {"language_construction": {}, "python_structure": {}}
    rejected = []
    total_bytes = 0
    for line_no, raw in enumerate(row_stream, 1):
        if line_no > max_records:
            raise GaifiaError("auxiliary adapter record budget exceeded")
        try:
            raw_bytes = (json.dumps(raw, ensure_ascii=False, sort_keys=True).encode("utf-8")
                         if isinstance(raw, dict) else bytes(raw))
            if len(raw_bytes) > 1_000_000:
                raise GaifiaError("auxiliary adapter row exceeds 1 MiB")
            total_bytes += len(raw_bytes)
            if total_bytes > max_total_bytes:
                raise GaifiaError("auxiliary adapter stream exceeds byte budget")
            row = raw if isinstance(raw, dict) else json.loads(raw_bytes.decode("utf-8"))
            obj = json.loads(row["content"])
            kind = obj.get("task_type")
            if kind not in groups:
                continue
            task_id = str(obj.get("task_id", "")).strip()
            if not task_id:
                raise ValueError("task_id is required")
            exp = Experience(str(row["experience_id"]), dataset_id,
                str(row.get("domain", "")), str(row.get("group_id", row["experience_id"])),
                row["content"], str(row["content_fingerprint"]), row.get("source_locator"))
            groups[kind].setdefault(task_id, []).append((exp, obj, row))
        except Exception as exc:
            rejected.append(f"{line_no}:{type(exc).__name__}:{exc}")

    store = PersistentCognitiveStore(state / "cognitive-state.json")
    reports = []
    for kind, tasks in groups.items():
        for task_id, items in sorted(tasks.items()):
            if len(items) < 4:
                reports.append({"task_id": task_id, "adapter": kind, "status": "insufficient_examples"})
                continue
            split = split_experiences((x[0] for x in items), validation_fraction=0.25,
                                      max_records=5000)
            by_id = {x[0].experience_id: x for x in items}
            if not split.training or not split.validation:
                reports.append({"task_id": task_id, "adapter": kind, "status": "invalid_split"})
                continue
            mismatches = []
            digests = []
            candidate_lexicon = LanguageLexicon()
            if kind == "language_construction":
                # Learn relation constructions from training groups only. Held-out
                # examples are evaluated after this candidate grammar is frozen.
                try:
                    for training_exp in split.training:
                        _, training_obj, _ = by_id[training_exp.experience_id]
                        candidate_lexicon = candidate_lexicon.with_relation_example(
                            str(training_obj.get("utterance", "")),
                            str(training_obj.get("subject", "")),
                            str(training_obj.get("relation", "")),
                            str(training_obj.get("object", "")),
                        )
                except GaifiaError:
                    mismatches.append(training_exp.experience_id)
            for exp in split.training + split.validation:
                _, obj, row = by_id[exp.experience_id]
                if kind == "language_construction":
                    parsed = parse_controlled_utterance(
                        str(obj.get("utterance", "")), lexicon=candidate_lexicon,
                    )
                    actual = _actual_language(parsed) if parsed.status is ParseStatus.PARSED else None
                    expected = _expected_language(obj)
                    if actual != expected:
                        mismatches.append(exp.experience_id)
                    else:
                        digests.append(stable_digest({"input": obj["utterance"], "meaning": actual}))
                else:
                    try:
                        actual = _program_counts(str(obj.get("source", "")))
                    except Exception:
                        actual = None
                    expected = obj.get("expected", {})
                    if actual != expected:
                        mismatches.append(exp.experience_id)
                    else:
                        digests.append(stable_digest({"source": hashlib.sha256(
                            str(obj["source"]).encode()).hexdigest(), "structure": actual}))
            passed = not mismatches
            report = {"task_id": task_id, "adapter": kind,
                "status": "validated" if passed else "held_out_mismatch",
                "training_count": len(split.training), "validation_count": len(split.validation),
                "mismatches": mismatches, "evidence_digest": stable_digest(sorted(digests))}
            reports.append(report)
            if not passed:
                continue
            provenance = Provenance(dataset_id, "huggingface_dataset",
                                    revision, "task:" + task_id)
            rid = "validated-dataset-competence:" + hashlib.sha256(
                (dataset_id + "|" + revision + "|" + kind + "|" + task_id).encode()).hexdigest()
            payload = {"schema": 1, "adapter": kind, "task_id": task_id,
                "dataset_id": dataset_id, "revision": revision,
                "training_ids": [x.experience_id for x in split.training],
                "validation_ids": [x.experience_id for x in split.validation],
                "evidence_digest": report["evidence_digest"],
                "scope": ("validated examples within Gaifia's existing controlled grammar"
                          if kind == "language_construction"
                          else "validated Python AST structural analysis; no code execution")}
            existing = store.get(rid)
            if existing is None:
                store.add(CognitiveRecord(rid, "validated_dataset_competence", payload, provenance))
            if kind == "language_construction" and candidate_lexicon.learned_patterns():
                learned_patterns = [
                    {"surface": list(surface), "relation": relation}
                    for surface, relation in candidate_lexicon.learned_patterns()
                ]
                lexicon_payload = {
                    "schema": 1, "learned_patterns": learned_patterns,
                    "dataset_id": dataset_id, "revision": revision,
                    "task_id": task_id, "evidence_digest": report["evidence_digest"],
                }
                lexicon_id = "learned-language-lexicon:" + hashlib.sha256(
                    (dataset_id + "|" + revision + "|" + task_id).encode()).hexdigest()
                prior_lexicon = store.get(lexicon_id)
                if prior_lexicon is None:
                    store.add(CognitiveRecord(
                        lexicon_id, "learned_language_lexicon",
                        lexicon_payload, provenance,
                    ))
                elif (prior_lexicon.kind != "learned_language_lexicon"
                      or prior_lexicon.payload != lexicon_payload):
                    raise GaifiaError("existing learned language lexicon conflicts with pinned dataset")
            elif existing.kind != "validated_dataset_competence" or existing.payload != payload:
                raise GaifiaError("existing validated competence conflicts with pinned dataset")
    return {"adapter_reports": reports, "rejected": rejected,
            "validated_tasks": sum(x["status"] == "validated" for x in reports),
            "scope_warning": "These adapters validate bounded grammar and static-code-analysis tasks; they do not establish general language or programming mastery."}


__all__ = ["train_auxiliary_dataset_adapters"]
