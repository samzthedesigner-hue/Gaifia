"""G6 representation learning with a sealed final test partition."""
from __future__ import annotations

import json
from typing import Any, Iterable, Mapping

from .core import CognitiveRecord, Provenance, ResourceBudget
from .g25_curriculum import Experience, fingerprint_text, split_experiences
from .concept_discovery import ConceptObservation
from .representation_evaluation import evaluate_representation_with_sealed_test
from .persistent_store import PersistentCognitiveStore


def learn_representation(task_id:str,examples:Iterable[Mapping[str,Any]],
                         store:PersistentCognitiveStore,provenance:Provenance,
                         budget:ResourceBudget|None=None)->dict:
    rows=tuple(dict(x) for x in examples)
    if len(rows)<10:
        return {"status":"rejected","reason":"at least ten independent groups are required for train/validation/final-test"}
    experiences=[]; by_id={}
    for row in rows:
        eid=str(row.get("experience_id","")).strip()
        group=str(row.get("group_id","")).strip()
        entity_id=str(row.get("entity_id","")).strip()
        if not eid or not group or not entity_id or type(row.get("label")) is not bool:
            raise ValueError("representation example requires experience/group/entity IDs and boolean label")
        features=row.get("features")
        if not isinstance(features,dict) or not features:
            raise ValueError("representation features must be a non-empty object")
        canonical=json.dumps(dict(row),sort_keys=True,ensure_ascii=False,separators=(",",":"))
        experiences.append(Experience(eid,provenance.source_id,"concepts",group,
            canonical,fingerprint_text(canonical),str(row.get("source_locator",""))))
        by_id[eid]=row
    outer=split_experiences(experiences,validation_fraction=0.2,max_records=10000)
    if len(outer.training)<4 or not outer.validation:
        return {"status":"rejected","reason":"outer split lacks final-test examples"}
    inner=split_experiences(outer.training,validation_fraction=0.25,max_records=10000)
    if len(inner.training)<2 or not inner.validation:
        return {"status":"rejected","reason":"inner split lacks training/validation examples"}
    def materialize(partition):
        return tuple(ConceptObservation(by_id[x.experience_id]["entity_id"],
            by_id[x.experience_id]["label"],by_id[x.experience_id]["features"])
            for x in partition)
    try:
        result=evaluate_representation_with_sealed_test(
            materialize(inner.training),materialize(inner.validation),materialize(outer.validation),
            budget=budget or ResourceBudget(max_steps=2_000_000,max_candidates=100_000,max_records=100_000))
    except Exception as exc:
        return {"status":"not_learned","reason":"sealed representation evaluation rejected the partitions: "+str(exc)}
    if not result.complete:
        return {"status":"not_learned","reason":result.stop_reason or "representation evaluation incomplete",
            "accuracy":result.accuracy,"correct":result.correct,"total":result.total}
    record_id="representation:"+provenance.source_id+":"+provenance.revision+":"+task_id
    payload={"schema":1,"task_id":task_id,"representation_id":result.representation_id,
        "validation_digest":result.validation_digest,"final_test_digest":result.final_test_digest,
        "accuracy":result.accuracy,"correct":result.correct,"total":result.total,
        "false_positive_ids":list(result.false_positive_ids),
        "false_negative_ids":list(result.false_negative_ids),
        "final_test_positive_ids":list(result.final_test_positive_ids),
        "final_test_negative_ids":list(result.final_test_negative_ids),
        "final_test_sealed":True,"final_test_used_for_selection":False,
        "status":"validated_provisional"}
    if store.get(record_id) is None:
        store.add(CognitiveRecord(record_id,"representation_evaluation",payload,provenance))
    return {"status":"learned","record_id":record_id,"representation_id":result.representation_id,
        "accuracy":result.accuracy,"correct":result.correct,"total":result.total,
        "final_test_digest":result.final_test_digest}


__all__=["learn_representation"]
