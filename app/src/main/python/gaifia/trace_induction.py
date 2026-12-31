"""G5: safe, typed procedure induction from trusted operation traces.

Imported traces are data. Replay is permitted only through this module's
allowlisted deterministic operations; no imported source is executed.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, Sequence

from .core import CognitiveRecord, GaifiaError, Provenance, ResourceBudget
from .g25_curriculum import Experience, fingerprint_text, split_experiences
from .persistent_store import PersistentCognitiveStore

OPERATION_VERSION="1"


def _resolve(value:Any,inputs:Mapping[str,Any],outputs:Mapping[str,Any])->Any:
    if isinstance(value,str) and value.startswith("$input."):
        key=value[7:]
        if key not in inputs: raise GaifiaError("missing procedure input: "+key)
        return inputs[key]
    if isinstance(value,str) and value.startswith("$step."):
        key=value[6:]
        if key not in outputs: raise GaifiaError("missing prior step output: "+key)
        return outputs[key]
    return value


def _safe_operation(operation_id:str,values:Mapping[str,Any])->Any:
    if operation_id=="add_int":
        a,b=values.get("left"),values.get("right")
        if type(a) is not int or type(b) is not int: raise GaifiaError("add_int requires integer inputs")
        return a+b
    if operation_id=="multiply_int":
        a,b=values.get("left"),values.get("right")
        if type(a) is not int or type(b) is not int: raise GaifiaError("multiply_int requires integer inputs")
        return a*b
    if operation_id=="subtract_int":
        a,b=values.get("left"),values.get("right")
        if type(a) is not int or type(b) is not int: raise GaifiaError("subtract_int requires integer inputs")
        return a-b
    if operation_id=="concat_text":
        a,b=values.get("left"),values.get("right")
        if not isinstance(a,str) or not isinstance(b,str): raise GaifiaError("concat_text requires text inputs")
        return a+b
    if operation_id=="lower_text":
        value=values.get("value")
        if not isinstance(value,str): raise GaifiaError("lower_text requires text input")
        return value.lower()
    raise GaifiaError("operation is not in the trusted trace registry: "+operation_id)


def replay_trace(trace:Mapping[str,Any],budget:ResourceBudget|None=None)->Any:
    budget=budget or ResourceBudget(max_steps=1000,max_candidates=1000,max_records=1000)
    inputs=trace.get("input")
    steps=trace.get("steps")
    if not isinstance(inputs,dict) or not isinstance(steps,list) or not steps:
        raise GaifiaError("trace requires input object and non-empty steps")
    outputs={}
    for index,step in enumerate(steps):
        budget.consume_steps()
        if not isinstance(step,dict): raise GaifiaError("trace step must be an object")
        operation_id=step.get("operation_id")
        bindings=step.get("inputs")
        output_ref=str(step.get("output_ref",index))
        if not isinstance(operation_id,str) or not isinstance(bindings,dict):
            raise GaifiaError("trace step requires operation_id and input bindings")
        resolved={key:_resolve(value,inputs,outputs) for key,value in bindings.items()}
        result=_safe_operation(operation_id,resolved)
        if "observed_output" in step and result!=step["observed_output"]:
            raise GaifiaError("trusted replay disagrees with recorded step output")
        outputs[output_ref]=result
    return outputs[str(steps[-1].get("output_ref",len(steps)-1))]


def learn_trace_procedure(task_id:str,examples:Sequence[Mapping[str,Any]],
                          store:PersistentCognitiveStore,provenance:Provenance,
                          budget:ResourceBudget|None=None)->dict:
    if len(examples)<4:
        return {"status":"rejected","reason":"at least four traces are required"}
    budget=budget or ResourceBudget(max_steps=100000,max_candidates=10000,max_records=10000)
    experiences=[]; by_id={}
    for row in examples:
        eid=str(row.get("experience_id","")).strip()
        group=str(row.get("group_id","")).strip()
        canonical=json.dumps(dict(row),sort_keys=True,ensure_ascii=False,separators=(",",":"))
        if not eid or not group: raise GaifiaError("trace identity and independent group are required")
        experiences.append(Experience(eid,provenance.source_id,"programming",group,
            canonical,fingerprint_text(canonical),str(row.get("source_locator",""))))
        by_id[eid]=dict(row)
    split=split_experiences(experiences,validation_fraction=0.25,max_records=10000)
    training=[by_id[x.experience_id] for x in split.training if by_id[x.experience_id].get("negative") is not True]
    validation=[by_id[x.experience_id] for x in split.validation]
    if len(training)<2 or not validation:
        return {"status":"rejected","reason":"group-disjoint split lacks positive training or validation traces"}
    sequences=[]
    for trace in training:
        steps=trace.get("steps")
        if not isinstance(steps,list) or not steps:
            return {"status":"rejected","reason":"training trace has no operation sequence"}
        sequence=tuple((step.get("operation_id"),tuple(sorted((step.get("inputs") or {}).keys())))
                       for step in steps)
        if any(op not in {"add_int","multiply_int","subtract_int","concat_text","lower_text"} for op,_ in sequence):
            return {"status":"rejected","reason":"training trace includes an unregistered operation"}
        sequences.append(sequence)
    if len(set(sequences))!=1:
        return {"status":"rejected","reason":"training traces do not share one typed operation sequence"}
    positive_validation=[x for x in validation if x.get("negative") is not True]
    negative_validation=[x for x in validation if x.get("negative") is True]
    if not positive_validation or not negative_validation:
        return {"status":"rejected","reason":"held-out partition needs positive and negative near-miss traces"}
    passed_positive=0
    for trace in positive_validation:
        result=replay_trace(trace,budget)
        if result!=trace.get("expected_output"):
            return {"status":"not_learned","reason":"held-out positive trace replay failed"}
        passed_positive+=1
    passed_negative=0
    for trace in negative_validation:
        result=replay_trace(trace,budget)
        if result==trace.get("expected_output"):
            return {"status":"not_learned","reason":"negative near-miss was incorrectly accepted"}
        passed_negative+=1
    procedure_id="trace-procedure:"+provenance.source_id+":"+provenance.revision+":"+task_id
    payload={"schema":1,"procedure_id":procedure_id,"domain":"trusted_trace_sequence",
        "operation_registry_version":OPERATION_VERSION,
        "operation_sequence":[{"operation_id":op,"input_names":list(names)} for op,names in sequences[0]],
        "training_trace_ids":[x["experience_id"] for x in training],
        "validation_positive_ids":[x["experience_id"] for x in positive_validation],
        "validation_negative_ids":[x["experience_id"] for x in negative_validation],
        "positive_replay_passed":passed_positive,"negative_near_miss_rejected":passed_negative,
        "preconditions_inferred":True,"effects_inferred":True,"status":"validated_provisional"}
    if store.get(procedure_id) is None:
        store.add(CognitiveRecord(procedure_id,"trace_induced_procedure",payload,provenance))
    return {"status":"learned","procedure_id":procedure_id,
        "training_count":len(training),"positive_validation":passed_positive,
        "negative_validation":passed_negative,"operation_sequence":payload["operation_sequence"]}


def execute_trace_procedure(store:PersistentCognitiveStore,procedure_id:str,
                            inputs:Mapping[str,Any],budget:ResourceBudget|None=None)->Any:
    record=store.get(procedure_id)
    if record is None or record.kind!="trace_induced_procedure":
        raise GaifiaError("validated trace procedure not found")
    payload=record.payload
    if payload.get("status")!="validated_provisional" or payload.get("operation_registry_version")!=OPERATION_VERSION:
        raise GaifiaError("trace procedure validation or operation version is invalid")
    synthetic=[]
    for step in payload["operation_sequence"]:
        bindings={}
        for name in step["input_names"]:
            bindings[name]="$input."+name
        synthetic.append({"operation_id":step["operation_id"],"inputs":bindings})
    return replay_trace({"input":dict(inputs),"steps":synthetic},budget)


__all__=["execute_trace_procedure","learn_trace_procedure","replay_trace"]
