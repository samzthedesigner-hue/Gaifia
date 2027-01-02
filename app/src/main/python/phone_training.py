"""On-device Gaifia training bridge. All cognition executes inside Android."""
from __future__ import annotations
import json, os, time, hashlib, zipfile, platform, tracemalloc, tempfile, re, uuid
from dataclasses import replace
from pathlib import Path
from gaifia.core import Provenance, ResourceBudget, Atom, Term, TermKind, CognitiveRecord, stable_digest
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.g26_learning_cohort import LearningEpisode
from gaifia.arithmetic_induction import ArithmeticExample
from gaifia.g28_nary_induction import NaryExample
from gaifia.g29_nary_learning_cycle import NaryLearningEpisode
from gaifia.g31_relational_learning_cycle import RelationalLearningEpisode
from gaifia.g32_branching_learning_cycle import BranchingRelationalLearningEpisode
from gaifia.g27_training_session import run_training_session
from gaifia.memory_consolidation import MemoryConsolidator
from gaifia.language_frontend import parse_controlled_utterance, ParseStatus, load_language_lexicon
from gaifia.g25_curriculum import DatasetMetadata, Experience, assess_dataset, IntakeStatus, split_experiences, fingerprint_text
from gaifia.g56_data_governance import build_split_manifest
from gaifia.g33_stream_intake import read_jsonl_experiences
from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
from gaifia.programming_analysis import analyze_python_source

def _read_plan(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if raw.get("schema") != 1 or raw.get("status") != "approved":
        raise ValueError("phone curriculum is not approved")
    source = raw.get("source", {})
    required = ("source_id", "source_kind", "revision", "license")
    if any(not isinstance(source.get(k), str) or not source[k].strip() for k in required):
        raise ValueError("curriculum provenance is incomplete")
    if source["license"] != "CC0-1.0" or source["source_kind"] != "synthetic_generated":
        raise ValueError("built-in curriculum must be synthetic CC0 material")
    return raw

def _prov(source, locator):
    return Provenance(source["source_id"], source["source_kind"], source["revision"], locator)

def _term(obj):
    return Term(str(obj["name"]), TermKind(obj.get("kind", "constant")), str(obj.get("type_name", "entity")))

def _atom(obj):
    return Atom(str(obj["predicate"]), tuple(_term(x) for x in obj["arguments"]), str(obj.get("context", "default")))

def _episodes(plan):
    source, out = plan["source"], []
    for row in plan["episodes"]:
        domain = row["domain"]
        provenance = _prov(source, "phone_full_training.json#" + row["episode_id"])
        if domain == "arithmetic":
            out.append(LearningEpisode(row["episode_id"], row["procedure_id"],
                tuple(ArithmeticExample(int(x["x"]),int(x["y"]),int(x["output"])) for x in row["training"]),
                tuple(ArithmeticExample(int(x["x"]),int(x["y"]),int(x["output"])) for x in row["validation"]),
                provenance, int(row.get("max_operators",2)), tuple(int(x) for x in row.get("constants",[-1,0,1,2]))))
        elif domain == "nary_integer_expression":
            out.append(NaryLearningEpisode(row["episode_id"],row["procedure_id"],
                tuple(NaryExample(tuple(int(v) for v in x["inputs"]),int(x["output"])) for x in row["training"]),
                tuple(NaryExample(tuple(int(v) for v in x["inputs"]),int(x["output"])) for x in row["validation"]),
                provenance,int(row.get("max_operators",2)),tuple(int(x) for x in row.get("constants",[])),
                int(row.get("max_abs_value",1000000))))
        elif domain == "relational_chain" or domain == "relational_branching" or domain.endswith("_relations"):
            common=dict(episode_id=row["episode_id"],procedure_id=row["procedure_id"],
                target_predicate=row["target_predicate"], domain=domain,
                training_facts=tuple(_atom(x) for x in row["training_facts"]),
                training_positive=tuple(_atom(x) for x in row["training_positive"]),
                training_negative=tuple(_atom(x) for x in row["training_negative"]),
                validation_facts=tuple(_atom(x) for x in row["validation_facts"]),
                validation_positive=tuple(_atom(x) for x in row["validation_positive"]),
                validation_negative=tuple(_atom(x) for x in row["validation_negative"]),
                provenance=provenance)
            if domain=="relational_branching":
                out.append(BranchingRelationalLearningEpisode(**common,body_length=int(row.get("body_length",3)),
                    max_variables=int(row.get("max_variables",3))))
            else:
                out.append(RelationalLearningEpisode(**common,min_body_length=int(row.get("min_body_length",2)),
                    max_body_length=int(row.get("max_body_length",3))))
        else:
            raise ValueError("no verified on-device learning adapter for domain: "+str(domain))
    return tuple(out)

def inspect_memory_inventory(state_dir):
    """Read-only inventory of the one durable cognitive store."""
    from collections import Counter
    from gaifia.core import RecordStatus
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    records=store.records()
    kinds=Counter(record.kind for record in records)
    sources=Counter(record.provenance.source_kind for record in records)
    statuses=Counter(record.status.value for record in records)
    return json.dumps({
        "schema":1,
        "storage_model":"one_shared_provenance_aware_cognitive_store",
        "total_records":len(records),
        "record_kinds":dict(sorted(kinds.items())),
        "provenance_source_kinds":dict(sorted(sources.items())),
        "record_statuses":dict(sorted(statuses.items())),
        "dependency_edges":sum(len(record.dependencies) for record in records),
        "read_only":True,
        "qualification":"Inventory only; this does not claim that every planned logical memory view is complete."
    },sort_keys=True)



def inspect_memory_views(state_dir):
    """Inspect seven logical views without creating separate memory stores."""
    from gaifia.memory_views import SharedCognitiveMemory
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    memory=SharedCognitiveMemory(store)
    report=memory.consistency_report()
    report["views"]={
        name:[{"record_id":row.record_id,"kind":row.kind,
               "status":row.status.value,"version":row.version,
               "provenance_source":row.provenance.source_id}
              for row in memory.view(name)]
        for name in memory.view_names
    }
    report["architecture"]="seven logical views over one authoritative store"
    return json.dumps(report,sort_keys=True)

def teach_language_construction(
    state_dir, language_code, reviewer_id, *,
    utterance="", subject="", canonical_relation="", object_phrase="",
    action_form="", action_family="explain",
):
    """Acquire explicitly human-labelled multilingual constructions into shared memory.

    A proposed construction must parse successfully before one provenance-bound
    lexicon record is committed. This extends the native interface without an
    external translator, language model, or inferred labels.
    """
    from gaifia.language_frontend import LanguageLexicon
    from gaifia.g34_intent_frame import TaskFamily
    from gaifia.core import RecordStatus
    if (not isinstance(language_code, str)
            or not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", language_code)):
        raise ValueError("language_code must be a BCP-47-style language tag")
    if not isinstance(reviewer_id, str) or not reviewer_id.strip() or len(reviewer_id) > 128:
        raise ValueError("human reviewer identity is required")
    store = PersistentCognitiveStore(Path(state_dir) / "cognitive-state.json")
    lexicon = load_language_lexicon(store.records(status=RecordStatus.ACTIVE))
    learned = False
    if any((utterance, subject, canonical_relation, object_phrase)):
        if not all(isinstance(value, str) and value.strip()
                   for value in (utterance, subject, canonical_relation, object_phrase)):
            raise ValueError("relation teaching requires utterance, subject, relation and object")
        lexicon = lexicon.with_relation_example(
            utterance, subject, canonical_relation, object_phrase,
        )
        parsed = parse_controlled_utterance(utterance, lexicon=lexicon)
        if (parsed.status is not ParseStatus.PARSED or parsed.meaning is None
                or parsed.meaning.relation != canonical_relation):
            raise ValueError("labelled relation example did not pass the native parser check")
        learned = True
    if action_form:
        if not isinstance(action_form, str) or not action_form.strip():
            raise ValueError("action form must be non-empty text")
        family = TaskFamily(action_family)
        lexicon = lexicon.with_action_form(action_form, family)
        action_probe = action_form.strip() + " Gaifia"
        parsed = parse_controlled_utterance(action_probe, lexicon=lexicon)
        if (parsed.status is not ParseStatus.PARSED or parsed.meaning is None
                or parsed.meaning.task_family is not family):
            raise ValueError("labelled action form did not pass the native parser check")
        learned = True
    if not learned:
        raise ValueError("provide at least one labelled relation or action construction")
    payload = lexicon.to_payload()
    payload["language_codes"] = [language_code.casefold()]
    record_digest = stable_digest(payload)
    record_id = "language-lexicon:" + record_digest
    record = CognitiveRecord(
        record_id, "learned_language_lexicon", payload,
        Provenance(
            source_id="human-teaching:" + reviewer_id.strip(),
            source_kind="human_teaching", revision="1",
            locator="language-construction:" + language_code.casefold() + ":" + record_digest,
        ),
    )
    existing = store.get(record_id)
    if existing is None:
        store.add(record)
    elif existing != record:
        raise ValueError("language lexicon record ID conflicts with existing memory")
    return json.dumps({
        "status": "learned" if existing is None else "already_learned",
        "language_code": language_code.casefold(),
        "record_id": record_id,
        "relation_patterns": len(payload["learned_patterns"]),
        "action_forms": len(payload["learned_actions"]),
        "reviewer": reviewer_id.strip(),
        "shared_memory": True,
        "external_llm_used": False,
    }, sort_keys=True)


def run_cognitive_text(state_dir,utterance,bindings_json="{}",task_id=None,persist_bindings=False):
    """Run one phone text task through the unified cognitive controller.

    The phone UI accepts explicit typed knowledge-resource or causal-model
    evidence; the controlled-language frontend still decides whether the utterance is
    understood. No external model or network call is involved.
    """
    from gaifia.cognitive_runtime import UnifiedCognitiveRuntime
    from gaifia.operation_catalog import build_core_operation_registry
    from gaifia.g35_operation_runtime import CognitiveValue, OperationSpec
    from gaifia.dacs import ActivationRequirements, DemandActivatedSubsystems
    from gaifia.core import ResourceBudget
    from gaifia.language_realizer import realize_runtime_result
    from gaifia.language_frontend import parse_controlled_utterance
    if not isinstance(persist_bindings,bool):
        raise ValueError("persist_bindings must be a boolean consent value")
    if not isinstance(utterance,str) or not utterance.strip() or len(utterance)>512:
        raise ValueError("utterance must contain 1..512 characters")
    if not isinstance(bindings_json,str) or len(bindings_json.encode("utf-8"))>64*1024:
        raise ValueError("typed evidence JSON must be text within 64 KiB")
    state=Path(state_dir)
    state.mkdir(parents=True,exist_ok=True)
    try:
        supplied=json.loads(bindings_json or "{}")
    except (TypeError,ValueError) as exc:
        raise ValueError("typed evidence must be valid JSON") from exc
    if not isinstance(supplied,dict):
        raise ValueError("typed evidence must be a JSON object")
    from gaifia.g69_contextual_language import BoundedDiscourseContext, ContextStatus
    from gaifia.g70_user_correction_learning import UserCorrectionMemory
    from gaifia.core import RecordStatus
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    language_lexicon=load_language_lexicon(store.records(status=RecordStatus.ACTIVE))
    discourse=BoundedDiscourseContext(lexicon=language_lexicon)
    prior_turns=sorted(
        (row for row in store.records(status=RecordStatus.ACTIVE)
         if row.kind=="discourse_turn" and isinstance(row.payload.get("text"),str)),
        key=lambda row:int(row.payload.get("turn_index",0)),
    )[-discourse.max_turns:]
    for row in prior_turns:
        discourse.add(row.payload["text"])
    context_result=discourse.add(utterance)
    if context_result.status is ContextStatus.NEEDS_CLARIFICATION:
        return json.dumps({
            "status":"needs_information",
            "reason":context_result.reason,
            "inquiry_questions":["Which recent subject does the reference in your message mean?"],
            "external_llm_used":False,
        },sort_keys=True)
    runtime_utterance=context_result.resolved_text or utterance
    if context_result.status in {ContextStatus.RESOLVED,ContextStatus.CORRECTION}:
        previous_turn=discourse.turns[-2] if len(discourse.turns)>=2 else None
        if context_result.status is ContextStatus.CORRECTION and previous_turn is not None:
            correction_id="user-correction:"+uuid.uuid4().hex
            UserCorrectionMemory(store).learn(
                record_id=correction_id,
                source_text=previous_turn.resolved_text,
                corrected_text=runtime_utterance,
                context_key="controlled-language-dialogue",
                provenance=Provenance(
                    "phone-user", "user_correction", revision="1",
                ),
            )
        next_index=max((int(row.payload.get("turn_index",0)) for row in prior_turns),default=0)+1
        store.add(CognitiveRecord(
            "discourse-turn:"+uuid.uuid4().hex,"discourse_turn",
            {"text":utterance,"resolved_text":runtime_utterance,"turn_index":next_index},
            Provenance("phone-user","user_input",revision="1"),
        ))
    parsed_utterance=parse_controlled_utterance(runtime_utterance, lexicon=language_lexicon)
    is_why=(parsed_utterance.meaning is not None
            and parsed_utterance.meaning.question_kind=="why")
    is_counterfactual=(parsed_utterance.meaning is not None
            and parsed_utterance.meaning.question_kind=="counterfactual")
    meaning_target=(parsed_utterance.meaning.target or "").casefold() if parsed_utterance.meaning else ""
    is_transfer=("transfer" in meaning_target or "analogy" in meaning_target)
    typed={}
    for kind,value in supplied.items():
        if kind=="knowledge_resource" and isinstance(value,dict) and not (is_why or is_counterfactual or is_transfer):
            topic=value.get("topic")
            definition=value.get("definition")
            if (not isinstance(topic,str) or not topic.strip() or len(topic)>256
                    or not isinstance(definition,str) or not definition.strip()
                    or len(definition)>8192):
                raise ValueError("knowledge_resource requires a topic <=256 chars and definition <=8192 chars")
            typed[kind]=(CognitiveValue(kind,{"topic":topic.strip(),"definition":definition.strip()},
                                        ("explicit_phone_input",)),)
        elif kind=="causal_model" and isinstance(value,dict) and (is_why or is_counterfactual):
            if is_counterfactual:
                variables=value.get("variables")
                equations=value.get("equations")
                if (not isinstance(variables,list) or not 1<=len(variables)<=128
                        or not isinstance(equations,list) or not 1<=len(equations)<=128):
                    raise ValueError("counterfactual model requires 1..128 variables and equations")
                variable_values={}
                for variable in variables:
                    if not isinstance(variable,dict):
                        raise ValueError("counterfactual variables must be objects")
                    name=variable.get("name"); state_value=variable.get("value")
                    if (not isinstance(name,str) or not name.strip() or len(name)>256
                            or not isinstance(state_value,bool)):
                        raise ValueError("counterfactual variable name/value is invalid")
                    key=name.strip().casefold()
                    if key in variable_values:
                        raise ValueError("counterfactual variable names must be unique")
                    variable_values[key]=state_value
                checked_equations=[]
                equation_effects=set()
                for equation in equations:
                    if not isinstance(equation,dict):
                        raise ValueError("counterfactual equations must be objects")
                    effect=equation.get("effect")
                    parents=equation.get("parents")
                    operator=equation.get("operator")
                    evidence_id=equation.get("evidence_id")
                    if (not isinstance(effect,str) or not effect.strip() or len(effect)>256
                            or not isinstance(parents,list) or not 1<=len(parents)<=128
                            or operator not in {"all","any"}
                            or not isinstance(evidence_id,str) or not evidence_id.strip()
                            or len(evidence_id)>128):
                        raise ValueError("counterfactual equation fields are invalid")
                    effect_key=effect.strip().casefold()
                    parent_keys=[]
                    for parent in parents:
                        if not isinstance(parent,str) or not parent.strip() or len(parent)>256:
                            raise ValueError("counterfactual parent variable is invalid")
                        parent_keys.append(parent.strip().casefold())
                    if (effect_key in equation_effects or effect_key not in variable_values
                            or effect_key in parent_keys
                            or any(parent not in variable_values for parent in parent_keys)):
                        raise ValueError("counterfactual equation references are invalid")
                    equation_effects.add(effect_key)
                    checked_equations.append({
                        "effect":effect_key,"parents":parent_keys,
                        "operator":operator,"evidence_id":evidence_id.strip(),
                    })
                resolved=set(variable_values)-equation_effects
                ordered=[]
                pending=list(checked_equations)
                while pending:
                    ready=[item for item in pending if set(item["parents"])<=resolved]
                    if not ready:
                        raise ValueError("counterfactual structural equations contain a cycle")
                    for item in ready:
                        ordered.append(item)
                        resolved.add(item["effect"])
                        pending.remove(item)
                typed[kind]=(CognitiveValue(kind,{
                    "variables":variable_values,"equations":ordered,
                },("explicit_phone_input",)),)
                continue
            edges=value.get("edges")
            if not isinstance(edges,list) or not 1<=len(edges)<=128:
                raise ValueError("causal_model requires 1..128 explicit edges")
            checked=[]
            for edge in edges:
                if not isinstance(edge,dict):
                    raise ValueError("causal_model edges must be objects")
                cause=edge.get("cause"); effect=edge.get("effect")
                mechanism=edge.get("mechanism")
                evidence_id=edge.get("evidence_id","")
                if (not all(isinstance(item,str) and item.strip()
                            for item in (cause,effect,mechanism))
                        or len(cause)>256 or len(effect)>256 or len(mechanism)>1000
                        or not isinstance(evidence_id,str) or not evidence_id.strip() or len(evidence_id)>128):
                    raise ValueError("causal_model edge fields are invalid")
                checked.append({"cause":cause.strip(),"effect":effect.strip(),
                                "mechanism":mechanism.strip(),"evidence_id":evidence_id})
            typed[kind]=(CognitiveValue(kind,{"edges":checked},
                                        ("explicit_phone_input",)),)
        elif kind=="transfer_request" and isinstance(value,dict) and is_transfer:
            typed[kind]=(CognitiveValue(kind,value,("explicit_phone_input",)),)
        elif (kind=="programming_arguments" and isinstance(value,dict)
              and parsed_utterance.meaning is not None
              and parsed_utterance.meaning.task_family.value=="compute"):
            args=value.get("args")
            kwargs=value.get("kwargs",{})
            if (not isinstance(args,list) or len(args)>128
                    or not isinstance(kwargs,dict) or len(kwargs)>128
                    or any(not isinstance(key,str) or not key.strip() for key in kwargs)):
                raise ValueError("programming_arguments requires <=128 positional and keyword values")
            typed[kind]=(CognitiveValue(
                "programming_arguments",{"args":args,"kwargs":kwargs},
                ("explicit_phone_input",),
            ),)
        else:
            raise ValueError("typed evidence does not match the supported utterance construction")
    registry=build_core_operation_registry()
    if is_why:
        def explain_cause(inputs,budget):
            meaning=inputs["meaning"].data
            proposition=meaning.get("condition") or {}
            if proposition.get("relation")!="causes":
                return CognitiveValue("answer",{
                    "topic":"causal explanation",
                    "text":"This why-question does not state an explicit causes relation; no causal inference was attempted.",
                    "evidence_provenance":list(inputs["model"].provenance),
                })
            source=str(proposition.get("subject") or "").strip().casefold()
            target=str(proposition.get("object") or "").strip().casefold()
            edges=inputs["model"].data["edges"]
            queue=[(source,(),(source,))]
            paths=[]
            while queue and len(paths)<3:
                node,path,nodes=queue.pop(0)
                if node==target and path:
                    paths.append((path,nodes))
                    continue
                if len(path)>=8:
                    continue
                for edge in edges:
                    cause=edge["cause"].casefold()
                    effect=edge["effect"].casefold()
                    if cause==node and effect not in nodes:
                        queue.append((effect,path+(edge,),nodes+(effect,)))
            if not paths:
                text=(f"No explicit causal path from {source} to {target} "
                      "appears in the supplied evidence model.")
                return CognitiveValue("answer",{
                    "topic":target or "causal explanation","text":text,
                    "path":[],"evidence_ids":[],
                    "evidence_provenance":list(inputs["model"].provenance),
                })
            path,nodes=paths[0]
            mechanisms="; ".join(edge["mechanism"] for edge in path)
            text=(f"The supplied model supports {' → '.join(nodes)}. "
                  f"Mechanism: {mechanisms}.")
            return CognitiveValue("answer",{
                "topic":target,"text":text,"path":list(nodes),
                "evidence_ids":[edge["evidence_id"] for edge in path if edge["evidence_id"]],
                "evidence_provenance":list(inputs["model"].provenance),
            })
        registry.register(OperationSpec(
            "causal.explain_path","1","explain",
            {"model":"causal_model","meaning":"language_meaning"},
            "answer",estimated_steps=1,
        ),explain_cause)
    elif is_counterfactual:
        def counterfactual(inputs,budget):
            meaning=inputs["meaning"].data
            proposition=meaning.get("condition") or {}
            intervention=str(proposition.get("subject") or "").strip().casefold()
            requested=str(proposition.get("object") or "").strip().casefold()
            if proposition.get("relation") not in {"is","are"} or requested not in {
                "absent","false","off","inactive","not present","present","true","on","active"
            }:
                return CognitiveValue("answer",{
                    "topic":"counterfactual analysis",
                    "text":"The intervention must explicitly set one variable to present or absent.",
                    "changed_variables":[],"evidence_provenance":list(inputs["model"].provenance),
                })
            values=dict(inputs["model"].data["variables"])
            equations=inputs["model"].data["equations"]
            if intervention not in values:
                raise ValueError("intervention variable is not present in the structural model")
            baseline=dict(values)
            for equation in equations:
                parent_values=[baseline[parent] for parent in equation["parents"]]
                predicted=(all(parent_values) if equation["operator"]=="all"
                           else any(parent_values))
                if baseline[equation["effect"]]!=predicted:
                    raise ValueError("structural model baseline contradicts its equations")
            counterfactual_values=dict(baseline)
            counterfactual_values[intervention]=requested in {"present","true","on","active"}
            for equation in equations:
                effect=equation["effect"]
                if effect==intervention:
                    continue
                parent_values=[counterfactual_values[parent] for parent in equation["parents"]]
                counterfactual_values[effect]=(all(parent_values)
                    if equation["operator"]=="all" else any(parent_values))
            changed=[name for name in counterfactual_values
                     if counterfactual_values[name]!=baseline[name]]
            evidence_ids=[equation["evidence_id"] for equation in equations
                          if equation["effect"] in changed]
            changes=", ".join(f"{name}={str(counterfactual_values[name]).lower()}"
                              for name in changed) or "no downstream variables change"
            text=(f"Under the intervention do({intervention}="
                  f"{str(counterfactual_values[intervention]).lower()}), "
                  f"the supplied structural model predicts: {changes}.")
            return CognitiveValue("answer",{
                "topic":"counterfactual result","text":text,
                "baseline":baseline,"counterfactual":counterfactual_values,
                "changed_variables":changed,"evidence_ids":evidence_ids,
                "evidence_provenance":list(inputs["model"].provenance),
            })
        registry.register(OperationSpec(
            "causal.counterfactual","1","explain",
            {"model":"causal_model","meaning":"language_meaning"},
            "answer",estimated_steps=1,
        ),counterfactual)
    elif is_transfer:
        from gaifia.phone_transfer import run_phone_transfer_request
        def transfer(inputs,budget):
            report=run_phone_transfer_request(inputs["request"].data,budget=budget)
            if report["validated"]:
                text=(f"Cross-domain rule projection passed {report['correct_cases']}/"
                      f"{report['cases_examined']} target cases. The result is validated "
                      "for these supplied cases only; procedure promotion was not performed.")
            else:
                text=(f"Cross-domain transfer was not validated: {report.get('reason') or report['status']}. "
                      "No procedure was promoted.")
            return CognitiveValue("answer",{
                "topic":"analogy transfer","text":text,
                "validated":report["validated"],"transfer_report":report,
            })
        registry.register(OperationSpec(
            "g43.analogical_transfer","1","explain",
            {"request":"transfer_request"},"answer",estimated_steps=1,
        ),transfer)
    else:
        def explain(inputs,budget):
            resource=inputs["resource"].data
            if not isinstance(resource,dict):
                raise ValueError("knowledge resource must be a structured object")
            topic=str(resource.get("topic","")).strip()
            definition=str(resource.get("definition","")).strip()
            if not topic or not definition:
                raise ValueError("knowledge resource is missing topic or definition")
            return CognitiveValue("answer",{
                "topic":topic,"text":definition,
                "evidence_provenance":list(inputs["resource"].provenance),
            })
        registry.register(OperationSpec(
            "knowledge.explain","1","explain",
            {"resource":"knowledge_resource"},"answer",estimated_steps=1,
        ),explain)
    knowledge_persisted=False
    if persist_bindings and "causal_model" in typed:
        raise ValueError("causal model persistence is not enabled yet; leave save unchecked")
    if persist_bindings and "transfer_request" in typed:
        raise ValueError("transfer requests are task-scoped until separate qualification and promotion")
    if persist_bindings:
        knowledge_values=typed.get("knowledge_resource",())
        for value in knowledge_values:
            resource=value.data
            topic=resource["topic"]
            definition=resource["definition"]
            active_matches=[
                row for row in store.records()
                if row.status.value=="active"
                and row.payload.get("claim_key")=="knowledge:"+topic.casefold()
                and isinstance(row.payload.get("cognitive_value"),dict)
                and row.payload["cognitive_value"].get("kind")=="knowledge_resource"
            ]
            if active_matches:
                if any(row.payload["cognitive_value"].get("data")==resource
                       for row in active_matches):
                    knowledge_persisted=True
                    continue
                raise ValueError(
                    "this topic already has active knowledge; retract or revise it before replacing"
                )
            previous_records=[
                row for row in store.records()
                if row.payload.get("claim_key")=="knowledge:"+topic.casefold()
            ]
            if any(row.status.value=="disputed" for row in previous_records):
                raise ValueError("disputed knowledge must be reviewed and retracted before relearning")
            previous_versions=[row.version for row in previous_records]
            version=max(previous_versions,default=0)+1
            retracted=sorted(
                (row for row in previous_records if row.status.value=="retracted"),
                key=lambda row:(row.version,row.record_id),
            )
            supersedes_id=retracted[-1].record_id if retracted else None
            digest=hashlib.sha256(
                (topic.casefold()+"|"+definition).encode("utf-8")
            ).hexdigest()[:20]
            record_id=f"taught-knowledge:{digest}:v{version}"
            payload={
                "claim_key":"knowledge:"+topic.casefold(),"polarity":True,
                "cognitive_value":{"kind":"knowledge_resource","data":resource},
                "learning_mode":"explicit_human_teaching",
            }
            if supersedes_id:
                payload["supersedes_record_id"]=supersedes_id
            store.add(CognitiveRecord(
                record_id,"semantic_fact",payload,
                Provenance("phone-user","human_teaching",revision=str(version)),
                version=version,
            ))
            knowledge_persisted=True
        if knowledge_persisted:
            # The controller now obtains the typed value from shared memory,
            # not from an ephemeral duplicate input.
            typed.pop("knowledge_resource",None)
    dacs=DemandActivatedSubsystems(state)
    runtime=UnifiedCognitiveRuntime(store,registry,dacs)
    binding_context={} if knowledge_persisted else supplied
    active_knowledge=[
        (row.record_id,row.version,row.payload.get("claim_key"),
         row.payload.get("cognitive_value"))
        for row in store.records()
        if row.status.value=="active"
        and isinstance(row.payload.get("cognitive_value"),dict)
    ]
    task_context=json.dumps({
        "utterance":runtime_utterance.strip().lower(),
        "typed_bindings":binding_context,
        "active_knowledge":active_knowledge,
    },sort_keys=True,separators=(",",":"),ensure_ascii=False)
    context_digest=hashlib.sha256(task_context.encode("utf-8")).hexdigest()[:20]
    # Keep the public task ID stable while scoping internal attempts to
    # the current evidence snapshot, so clarification/relearning cannot collide.
    external_task_id="phone-task:"+hashlib.sha256(
        utterance.strip().lower().encode("utf-8")).hexdigest()[:20]
    # A caller-supplied task_id is the opaque continuation ID returned by a
    # previous needs_information response, not the public utterance ID.
    stable_task_id=task_id or (external_task_id+":ctx:"+context_digest)
    programming_requirements = None
    if "programming_arguments" in typed:
        programming_requirements = ActivationRequirements(
            task_families=("compute",),
            resource_types=("programming_procedure_json",),
        )
    result=runtime.run_text(
        stable_task_id,runtime_utterance,bindings=typed,
        resource_requirements=programming_requirements,
        goal=runtime_utterance,
        target_output_kind=("programming_result" if programming_requirements is not None else "answer"),
        budget=ResourceBudget(max_steps=10000,max_depth=64,max_candidates=256,
                              max_records=10000,max_wall_seconds=5.0),
    )
    answer=None
    if result.control is not None and result.control.execution is not None:
        for value in result.control.execution.outputs.values():
            if isinstance(value,CognitiveValue) and value.kind=="answer":
                answer=value.data
            elif isinstance(value,CognitiveValue) and value.kind=="programming_result":
                answer={
                    "topic":"verified programming procedure",
                    "text":str(value.data.get("result")),
                    "result":value.data.get("result"),
                    "evidence_provenance":list(value.provenance),
                }
    elif result.control is not None and result.control.replay_payload is not None:
        for value in result.control.replay_payload.get("replay_outputs",{}).values():
            if isinstance(value,dict) and value.get("kind")=="answer":
                answer=value.get("data")
    questions=([question.text for question in result.inquiry.questions]
               if result.inquiry is not None else [])
    answer_text=(str(answer.get("topic","")).strip()+": "+str(answer.get("text","")).strip()
                 if isinstance(answer,dict) and isinstance(answer.get("text"),str)
                 else realize_runtime_result(result))
    return json.dumps({
        "task_id":external_task_id,"continuation_id":stable_task_id,
        "status":result.status,"reason":result.reason,
        "plan_id":(result.plan.selected.plan_id
                   if result.plan is not None and result.plan.selected is not None else None),
        "inquiry_questions":questions,"answer":answer,
        "answer_text":answer_text,
        "knowledge_persisted":knowledge_persisted,
        "resource_ids":list(result.resource_ids),
        "execution_authority":"unified_cognitive_runtime",
        "external_llm_used":False,
    },sort_keys=True)


def forget_cognitive_record(state_dir,record_id):
    """Selectively retract one cognitive record and dispute its dependents.

    The source remains in the audit trail; this is logical forgetting, not
    destructive deletion of provenance or history.
    """
    from gaifia.memory_views import SharedCognitiveMemory
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    result=SharedCognitiveMemory(store).retract(record_id)
    return json.dumps({
        "status":"retracted","record_id":result.retracted_record_id,
        "invalidated_dependents":list(result.invalidated_record_ids),
        "statuses":result.statuses,"audit_record_preserved":True,
    },sort_keys=True)




def remember_native_memory(state_dir,text,tags_json="[]"):
    """Save an explicit user memory directly into Gaifia's local cognitive state."""
    from gaifia.native_memory import NativeCognitiveMemory
    if not isinstance(tags_json,str) or len(tags_json.encode("utf-8"))>8192:
        raise ValueError("memory tags must be JSON text within 8 KiB")
    tags=json.loads(tags_json or "[]")
    if not isinstance(tags,list) or any(not isinstance(tag,str) for tag in tags):
        raise ValueError("memory tags must be a JSON string array")
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    row=NativeCognitiveMemory(store).learn(
        text,source_id="android-user",source_kind="user_provided",tags=tags,
    )
    return json.dumps({
        "status":"remembered","record_id":row.record_id,"text":row.payload["text"],
        "version":row.version,"storage":"native_local_cognitive_memory",
        "external_database_required":False,"rag_required":False,
    },sort_keys=True)


def recall_native_memory(state_dir,query,limit=10):
    """Recall locally stored Gaifia memories without external retrieval."""
    from gaifia.native_memory import NativeCognitiveMemory
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    rows=NativeCognitiveMemory(store).recall(query,limit=limit)
    return json.dumps({
        "status":"recalled","count":len(rows),
        "memories":[{
            "record_id":row.record_id,"text":row.payload["text"],
            "tags":list(row.payload.get("tags",())),
            "version":row.version,"source_id":row.provenance.source_id,
            "source_kind":row.provenance.source_kind,
        } for row in rows],
        "storage":"native_local_cognitive_memory",
        "external_database_required":False,"rag_required":False,
    },sort_keys=True)


def relearn_native_memory(state_dir,record_id,corrected_text,tags_json="[]"):
    """Replace a recalled memory with a provenance-bound corrected version."""
    from gaifia.native_memory import NativeCognitiveMemory
    if not isinstance(tags_json,str) or len(tags_json.encode("utf-8"))>8192:
        raise ValueError("memory tags must be JSON text within 8 KiB")
    tags=json.loads(tags_json or "[]")
    if not isinstance(tags,list) or any(not isinstance(tag,str) for tag in tags):
        raise ValueError("memory tags must be a JSON string array")
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    result=NativeCognitiveMemory(store).relearn(
        record_id,corrected_text,source_id="android-user-correction",
        source_kind="user_correction",tags=tags,
    )
    return json.dumps({
        "status":"relearned","old_record_id":result.prior_record_id,
        "new_record_id":result.replacement_record_id,
        "version":result.replacement_version,
        "invalidated_dependents":list(result.invalidated_record_ids),
    },sort_keys=True)


def inspect_dacs_catalogue(state_dir):
    """Return bounded metadata-only DACS inventory without opening payloads."""
    manager=DemandActivatedSubsystems(Path(state_dir),
        warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    rows=[]
    for item in sorted(manager.catalogue.values(),key=lambda x:x.resource_id):
        rows.append({"resource_id":item.resource_id,"version":item.version,
            "resource_type":item.resource_type,"scope":item.scope,
            "byte_size":item.byte_size,"dependencies":list(item.dependencies),
            "domain_tags":list(item.domain_tags),"task_families":list(item.task_families),
            "status":item.status,"sha256":item.sha256})
    return json.dumps({"schema":1,"metadata_only":True,"payloads_opened":False,
        "catalogue_count":len(rows),"resources":rows,"residency":manager.stats(),
        "qualification":"Metadata only; payload availability and competence require separate activation and evaluation."},sort_keys=True)


def initialize_identity_self_model(state_dir, seed_path):
    """Install the immutable founder identity seed into shared local cognitive memory."""
    from gaifia.identity_seed import install_identity_self_model
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    return json.dumps(
        install_identity_self_model(store,seed_path),
        sort_keys=True,
    )


def inspect_runtime():
    from gaifia import core, reasoning, incremental, induction, arithmetic_induction
    from gaifia import cognitive_controller, language_frontend, memory_consolidation
    from gaifia import cognitive_runtime, operation_catalog, dacs, specialist_workers
    return json.dumps({"engine":"Gaifia symbolic developmental runtime","python":platform.python_version(),
        "modules":["G0 trusted substrate","G1 typed reasoning","G2 incremental inference","G3 relational induction",
        "G14 arithmetic induction","G15 persistent state","G17 procedure lifecycle","G24 unified learning",
        "G27 resumable training","G28-G32 multi-domain adapters","G34-G37 intent/runtime/controller","G39 consolidation","DACS cold/warm/hot residency",
        "shared-budget sequential specialist workers","deterministic evidence-bound language realization"],
        "neural_weights":False,"external_llm_core":False,"training_location":"android_local_process", "nominal_parameter_target":350000000,"parameter_count_is_intelligence_metric":False, "unified_runtime":{"module_available":True,"trusted_operation_catalog_available":True,"autonomous_plan_generation":True,"native_typed_synthesis":True,"host_supplied_plan_candidates_required":False,"typed_bindings_required":True,"raw_language_to_typed_bindings":False,"native_inquiry_available":True,"shared_memory_views_available":True,"language_realization_available":True,"language_realization_is_general_generation":False,"binding_sources":["active_shared_memory","activated_dacs_resources","explicit_typed_inputs"]}},sort_keys=True)

def advance_training(plan_path,state_dir,max_episodes=1):
    plan=_read_plan(plan_path); episodes=_episodes(plan)
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    budget=ResourceBudget(max_steps=20000000,max_depth=128,max_candidates=500000,
                          max_records=100000,max_wall_seconds=120.0)
    cpu=time.process_time()
    if not tracemalloc.is_tracing(): tracemalloc.start()
    session_path=state/"training-session.json"
    progress=run_training_session(store,session_path,plan["session_id"],episodes,
        max_episodes=max_episodes,budget_per_episode=budget)
    current,peak=tracemalloc.get_traced_memory()
    memory_digest=hashlib.sha256((state/"cognitive-state.json").read_bytes()).hexdigest()
    session_digest=hashlib.sha256(session_path.read_bytes()).hexdigest()
    checkpoint_digest=hashlib.sha256((memory_digest+"|"+session_digest).encode("utf-8")).hexdigest()
    report={"session_id":progress.session_id,"total_episodes":progress.total_episodes,
        "next_episode":progress.next_episode,"completed":list(progress.completed),
        "learned":list(progress.learned),"not_learned":list(progress.not_learned),
        "deferred":list(progress.deferred),"invalid":list(progress.invalid),
        "paused":progress.paused,"complete":progress.complete,"cognitive_records":len(store.records()),
        "cpu_seconds":round(time.process_time()-cpu,4),"python_heap_current_bytes":current,
        "python_heap_peak_bytes":peak,"budget":{"steps":budget.steps_used,
        "candidates":budget.candidates_used,"records":budget.records_used,
        "wall_seconds":budget.max_wall_seconds},"execution":"on_device_only",
        "memory_sha256":memory_digest,"session_sha256":session_digest,
        "checkpoint_sha256":checkpoint_digest}
    _append_jsonl(state/"training-metrics.jsonl",report)
    _write_json(state/"latest-training-report.json",report)
    return json.dumps(report,sort_keys=True)

def teach_controlled_text(text,state_dir,source_id="human-teaching"):
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    parsed=parse_controlled_utterance(text)
    if parsed.status is not ParseStatus.PARSED or parsed.meaning is None:
        return json.dumps({"status":"abstained","reason":parsed.reason})
    m=parsed.meaning
    payload={"construction":m.construction,"speech_act":m.speech_act.value,"task_family":m.task_family.value,
        "subject":m.subject,"relation":m.relation,"object":m.object,"polarity":m.polarity,"source_text":text}
    rid="teaching:"+hashlib.sha256(text.encode("utf-8")).hexdigest()
    if store.get(rid) is None:
        store.add(CognitiveRecord(rid,"language_observation",payload,
            Provenance(source_id,"human_teaching",revision="1",locator="phone-input")))
    return json.dumps({"status":"acquired_provisionally","record_id":rid,"construction":m.construction})

def consolidate(state_dir):
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    rows=MemoryConsolidator(store,min_independent_episodes=3).consolidate()
    return json.dumps({"candidates":[{"digest":x.pattern_digest,"status":x.status.value,
        "support":list(x.supporting_episode_ids),"conflicts":list(x.conflicting_episode_ids)} for x in rows]},sort_keys=True)

def export_cognitive_package(state_dir,output_path,plan_path,runtime_source_dir=None):
    """Export a verifiable checkpoint with the exact executable cognitive runtime.

    A checkpoint is not labelled a fully qualified AI unless the complete
    curriculum, regression suite and every blueprint gate have independently
    passed. No parameter-sized dummy tensors are created.
    """
    state=Path(state_dir); out=Path(output_path); out.parent.mkdir(parents=True,exist_ok=True)
    plan=_read_plan(plan_path)
    from gaifia.portable_state import export_portable_state
    cognitive_store=PersistentCognitiveStore(state/"cognitive-state.json")
    portable_fd,portable_name=tempfile.mkstemp(prefix="gaifia-portable-",suffix=".json")
    os.close(portable_fd)
    portable_path=Path(portable_name)
    try:
        portable_report=export_portable_state(cognitive_store,portable_path)
    except Exception:
        try: portable_path.unlink()
        except FileNotFoundError: pass
        raise
    report_path=state/"latest-training-report.json"
    report=json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    session_path=state/"training-session.json"
    session_complete=False
    if session_path.exists():
        envelope=json.loads(session_path.read_text(encoding="utf-8"))
        payload=envelope.get("payload",{})
        session_complete=(payload.get("next_episode")==payload.get("total_episodes")
                          and not payload.get("invalid") and not payload.get("deferred"))
    regression_path=state/"latest-regression-report.json"
    regression=json.loads(regression_path.read_text(encoding="utf-8")) if regression_path.exists() else {}
    gate_path=state/"gate-qualification.json"
    gates=json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.exists() else {}
    # The synthetic pilot and local regression are not the independent D0-D5
    # release qualification. GAF remains loadable, but is not labelled qualified
    # until a trusted G68 Ed25519 release-verification flow exists.
    runtime_root=Path(runtime_source_dir) if runtime_source_dir else Path(__file__).resolve().parent
    source_files=[runtime_root/"phone_training.py"]
    source_files.extend(sorted((runtime_root/"gaifia").glob("*.py")))
    source_files.extend(sorted((runtime_root/"tests").glob("*.py")))
    source_files.extend(
        runtime_root/name for name in ("identity_bootstrap.json", "identity_bootstrap.tokens.json")
        if (runtime_root/name).is_file()
    )
    hashes={}
    architecture_descriptor={
        "schema":1,
        "project":"Gaifia",
        "artifact_kind":"trained_cognitive_model",
        "architecture":"one autonomous controller; one shared provenance-aware cognitive state; one native learning, unlearning, relearning and consolidation lifecycle; demand-activated specialist workers; bounded protected operation runtime",
        "core_mechanism":"developmental acquisition, structured representation construction, evidence-tested procedure induction, planning, execution, evaluation and transactional memory revision",
        "inference_objective":"interpret a task; select relevant learned concepts and procedures; construct and test a bounded plan; execute permitted operations; verify evidence and outcomes; update shared memory only with validated learning; communicate or abstain",
        "training_objective":"acquire reusable concepts, relations, procedures and language constructions that improve held-out task success, compositional transfer, calibration, retention and safe execution",
        "neural_core":False,
        "external_llm_required":False,
        "pretrained_weights_required":False,
        "parameter_count_is_intelligence_metric":False,
        "cognitive_capacity_units":350000000,
        "runtime_modules":[source.relative_to(runtime_root).as_posix()
                           for source in source_files if source.is_file()
                           and (source == runtime_root/"phone_training.py"
                                or source.parent == runtime_root/"gaifia")],
        "qualification_tests":[source.relative_to(runtime_root).as_posix()
                               for source in source_files if source.is_file()
                               and source.parent == runtime_root/"tests"],
        "runtime_assets":[source.relative_to(runtime_root).as_posix()
                          for source in source_files if source.is_file()
                          and source.suffix == ".json"],
        "authoritative_learned_state":"cognitive-state/cognitive-state.json",
        "resident_resource_cache":"optional_regenerable_dacs_cache",
    }
    architecture_bytes=(json.dumps(architecture_descriptor,sort_keys=True,
                                   separators=(",",":"))+"\n").encode("utf-8")
    architecture_digest=hashlib.sha256(architecture_bytes).hexdigest()
    try:
      with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.writestr("architecture/gaifia-architecture.json",architecture_bytes)
        z.writestr("cognitive-state/cognitive-state.json",cognitive_store.snapshot())
        z.write(portable_path,"cognitive-state/portable-state.json")
        for name in ("training-session.json","training-metrics.jsonl",
                     "latest-training-report.json","latest-external-training-report.json",
                     "latest-regression-report.json","gate-qualification.json","catalogue.json"):
            p=state/name
            if p.exists(): z.write(p,"cognitive-state/"+name)
        external_session_count=0
        dataset_file_count=0
        for source in source_files:
            if source.is_file():
                rel=source.relative_to(runtime_root).as_posix()
                raw=source.read_bytes()
                hashes[rel]=hashlib.sha256(raw).hexdigest()
                z.writestr("runtime/"+rel,raw)
        manifest={
            "schema":4,"project":"Gaifia","format":"gaifia-model-artifact",
            "artifact_kind":"trained_cognitive_model",
            "model_version":"gaf-1",
            "file_extension":".gaf",
            "container":"ZIP-compatible lossless archive",
            "compression_policy":"lossless_deflate",
            "quantization_applied":False,
            "auxiliary_weight_tensors_included":False,
            "cognitive_capacity_units":350000000,
            "parameter_count":None,
            "parameter_count_is_intelligence_metric":False,
            "neural_parameter_tensor_allocated":False,
            "neural_core":False,
            "external_llm_required":False,
            "pretrained_weights_required":False,
            "architecture":"resource-bounded developmental cognitive system",
            "architecture_descriptor":"architecture/gaifia-architecture.json",
            "architecture_descriptor_sha256":architecture_digest,
            "trained_state":"cognitive-state/cognitive-state.json",
            "trained_state_digest":hashlib.sha256(cognitive_store.snapshot().encode("utf-8")).hexdigest(),
            "runtime_role":"executable cognitive architecture required to operate the trained state",
            "training_location":"android_local_device_only",
            "session_complete":session_complete,
            "external_session_files_included":external_session_count,
            "dataset_files_included":0,
            "dataset_corpora_included":False,
            "remote_stream_cursors_included":False,
            "portable_state_included":True,
            "portable_state_schema":1,
            "portable_state_digest":portable_report["package_digest"],
            "latest_external_training_report_included":(state/"latest-external-training-report.json").exists(),
            "engine_regression_passed":regression.get("status")=="passed",
            "blueprint_gate_status":gates.get("gates",{}),
            "fully_qualified_final_ai":False,
            "qualification_status":"not_qualified",
            "qualification_reason":"No trusted G68 independent-human Ed25519 release verification has been performed for this exact artifact.",
            "runtime_source_included":True,
            "runtime_source_sha256":hashes,
            "curriculum_session_id":plan["session_id"],
            "training_source_pin":{
                "source_id":plan["source"]["source_id"],
                "source_kind":plan["source"]["source_kind"],
                "revision":plan["source"]["revision"],
                "license":plan["source"]["license"],
            },
            "episodes_in_manifest":len(plan.get("episodes",[])),
            "training_examples_included":False,
            "warning":"A checkpoint is not a claim of general intelligence. Final qualification requires every G0-G6 acceptance gate and held-out evaluations to pass."
        }
        z.writestr("package-manifest.json",json.dumps(manifest,sort_keys=True,indent=2))
    finally:
        try: portable_path.unlink()
        except FileNotFoundError: pass
    return json.dumps({"path":str(out),"session_complete":session_complete,
        "runtime_files_included":len(hashes),"final_qualification":manifest["fully_qualified_final_ai"],
        "package_type":"gaf_model_artifact",
        "artifact_format":"gaf",
        "fully_qualified":manifest["fully_qualified_final_ai"],
        "portable_state_included":True,"architecture_included":True,
        "dataset_corpora_included":False},sort_keys=True)

def import_cognitive_package(package_path,state_dir,max_package_bytes=268435456,
                            max_uncompressed_bytes=268435456,max_entries=5000,
                            require_runtime_match=False):
    """Validate a portable checkpoint and atomically restore its cognitive snapshot.

    Runtime source is hash-verified but never executed or installed. Only the
    canonical cognitive state and bounded JSON status reports are restored;
    dataset corpora and arbitrary archive paths are never extracted.
    """
    if type(require_runtime_match) is not bool:
        raise ValueError("require_runtime_match must be boolean")
    archive_path=Path(package_path)
    if not archive_path.is_file():
        raise ValueError("portable checkpoint file does not exist")
    if archive_path.stat().st_size>max_package_bytes:
        raise ValueError("portable checkpoint exceeds compressed size limit")
    allowed_state={
        "cognitive-state.json","portable-state.json","training-session.json","training-metrics.jsonl",
        "latest-training-report.json","latest-external-training-report.json",
        "latest-regression-report.json","gate-qualification.json","catalogue.json",
    }
    with zipfile.ZipFile(archive_path,"r") as archive:
        infos=archive.infolist()
        if len(infos)>max_entries:
            raise ValueError("portable checkpoint contains too many entries")
        total=sum(item.file_size for item in infos)
        if total>max_uncompressed_bytes:
            raise ValueError("portable checkpoint exceeds uncompressed size limit")
        names=set()
        for item in infos:
            name=item.filename
            if (not name or "\\" in name or name.startswith("/")
                    or any(part in {"..",""} for part in name.rstrip("/").split("/"))):
                raise ValueError("portable checkpoint contains an unsafe archive path")
            if name in names:
                raise ValueError("portable checkpoint contains duplicate archive paths")
            names.add(name)
            mode=(item.external_attr>>16)&0o170000
            if mode==0o120000:
                raise ValueError("portable checkpoint symlinks are not accepted")
        try:
            manifest=json.loads(archive.read("package-manifest.json").decode("utf-8"))
        except (KeyError,UnicodeDecodeError,json.JSONDecodeError) as exc:
            raise ValueError("portable checkpoint manifest is missing or invalid") from exc
        if not isinstance(manifest,dict) or manifest.get("project")!="Gaifia":
            raise ValueError("unsupported Gaifia model manifest")
        hashes=manifest.get("runtime_source_sha256")
        if not manifest.get("runtime_source_included") or not isinstance(hashes,dict) or not hashes:
            raise ValueError("portable checkpoint is missing runtime integrity metadata")
        if manifest.get("schema") in (2,3):
            if manifest.get("format")!="portable-cognitive-checkpoint":
                raise ValueError("unsupported legacy portable checkpoint")
        elif manifest.get("schema")==4:
            if (manifest.get("format")!="gaifia-model-artifact"
                    or manifest.get("artifact_kind")!="trained_cognitive_model"
                    or manifest.get("model_version")!="gaf-1"
                    or manifest.get("neural_core") is not False
                    or manifest.get("external_llm_required") is not False
                    or manifest.get("pretrained_weights_required") is not False
                    or manifest.get("file_extension")!=".gaf"
                    or manifest.get("compression_policy")!="lossless_deflate"
                    or manifest.get("quantization_applied") is not False
                    or manifest.get("auxiliary_weight_tensors_included") is not False):
                raise ValueError("unsupported or incompatible GAF model artifact")
            descriptor_name=manifest.get("architecture_descriptor")
            descriptor_digest=manifest.get("architecture_descriptor_sha256")
            if (descriptor_name!="architecture/gaifia-architecture.json"
                    or not isinstance(descriptor_digest,str)
                    or not re.fullmatch(r"[0-9a-f]{64}",descriptor_digest)
                    or descriptor_name not in names):
                raise ValueError("GAF architecture descriptor is missing or malformed")
            descriptor_raw=archive.read(descriptor_name)
            if hashlib.sha256(descriptor_raw).hexdigest()!=descriptor_digest:
                raise ValueError("GAF architecture descriptor integrity check failed")
            try:
                descriptor=json.loads(descriptor_raw.decode("utf-8"))
            except (UnicodeDecodeError,json.JSONDecodeError) as exc:
                raise ValueError("GAF architecture descriptor is invalid") from exc
            runtime_modules=descriptor.get("runtime_modules") if isinstance(descriptor,dict) else None
            qualification_tests=descriptor.get("qualification_tests") if isinstance(descriptor,dict) else None
            if (not isinstance(descriptor,dict) or descriptor.get("schema")!=1
                    or descriptor.get("project")!="Gaifia"
                    or descriptor.get("artifact_kind")!="trained_cognitive_model"
                    or descriptor.get("neural_core") is not False
                    or not isinstance(runtime_modules,list) or not runtime_modules
                    or any(not isinstance(name,str) or name not in hashes for name in runtime_modules)
                    or not isinstance(qualification_tests,list)
                    or any(not isinstance(name,str) or name not in hashes for name in qualification_tests)
                    or not isinstance(descriptor.get("runtime_assets"),list)
                    or any(name not in {"identity_bootstrap.json", "identity_bootstrap.tokens.json"}
                           or name not in hashes for name in descriptor.get("runtime_assets", []))
                    or manifest.get("parameter_count") is not None
                    or isinstance(manifest.get("cognitive_capacity_units"),bool)
                    or not isinstance(manifest.get("cognitive_capacity_units"),int)
                    or manifest.get("cognitive_capacity_units")<1):
                raise ValueError("GAF architecture descriptor is incompatible")
        else:
            raise ValueError("unsupported Gaifia model artifact schema")
        if require_runtime_match and manifest.get("schema")==4:
            runtime_root = Path(__file__).resolve().parent
            for relative in descriptor["runtime_modules"]:
                current_file = runtime_root / relative
                expected_digest = hashes.get(relative)
                if (not current_file.is_file() or not isinstance(expected_digest, str)
                        or hashlib.sha256(current_file.read_bytes()).hexdigest() != expected_digest):
                    raise ValueError(
                        "GAF cognitive architecture does not match this installed app runtime; "
                        "update Gaifia or export a model with the installed version"
                    )
        for relative,digest in hashes.items():
            if (not isinstance(relative,str) or Path(relative).suffix not in {".py", ".json"}
                    or (Path(relative).suffix == ".json"
                        and relative not in {"identity_bootstrap.json", "identity_bootstrap.tokens.json"})
                    or relative.startswith("/") or ".." in Path(relative).parts
                    or not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest)):
                raise ValueError("portable checkpoint runtime hash manifest is invalid")
            entry="runtime/"+relative
            if entry not in names:
                raise ValueError("portable checkpoint runtime file is missing")
            if hashlib.sha256(archive.read(entry)).hexdigest()!=digest:
                raise ValueError("portable checkpoint runtime integrity check failed")
        state_entries={}
        for name in sorted(names):
            prefix="cognitive-state/"
            if name.startswith(prefix):
                leaf=name[len(prefix):]
                if leaf in allowed_state and not name.endswith("/"):
                    state_entries[leaf]=archive.read(name)
        snapshot=state_entries.get("cognitive-state.json")
        if snapshot is None:
            raise ValueError("portable checkpoint has no cognitive state snapshot")
        if manifest.get("schema")==4 and hashlib.sha256(snapshot).hexdigest()!=manifest.get("trained_state_digest"):
            raise ValueError("GAF trained cognitive state digest mismatch")
        portable_snapshot=state_entries.get("portable-state.json")
        if manifest.get("schema") in (3,4) and portable_snapshot is None:
            raise ValueError("portable checkpoint is missing the versioned cognitive-state envelope")
        with tempfile.TemporaryDirectory() as temporary:
            validation_path=Path(temporary)/"cognitive-state.json"
            validation_path.write_bytes(snapshot)
            validated_store=PersistentCognitiveStore(validation_path)
            if portable_snapshot is not None:
                from gaifia.portable_state import import_portable_state
                portable_path=Path(temporary)/"portable-state.json"
                portable_path.write_bytes(portable_snapshot)
                portable_report=import_portable_state(
                    validated_store,portable_path,allow_replace=True)
                if validated_store.snapshot().encode("utf-8") != snapshot:
                    raise ValueError("portable state envelope disagrees with cognitive snapshot")
                portable_digest=json.loads(portable_snapshot.decode("utf-8")).get("package_digest")
                if manifest.get("schema") in (3,4) and (
                        manifest.get("portable_state_included") is not True
                        or manifest.get("portable_state_digest") != portable_digest
                        or manifest.get("dataset_corpora_included") is not False
                        or manifest.get("remote_stream_cursors_included",False) is not False):
                    raise ValueError("portable state manifest digest or corpus policy mismatch")
            for name,raw in state_entries.items():
                if name=="portable-state.json":
                    continue
                if name.endswith(".json") and name!="cognitive-state.json":
                    try: json.loads(raw.decode("utf-8"))
                    except (UnicodeDecodeError,json.JSONDecodeError) as exc:
                        raise ValueError("portable checkpoint contains invalid state metadata") from exc
        target=Path(state_dir)
        target.mkdir(parents=True,exist_ok=True)
        for name,raw in state_entries.items():
            destination=target/name
            fd,temporary=tempfile.mkstemp(prefix="."+name+".",suffix=".tmp",dir=target)
            try:
                with os.fdopen(fd,"wb") as stream:
                    stream.write(raw); stream.flush(); os.fsync(stream.fileno())
                os.replace(temporary,destination)
            except Exception:
                try: os.unlink(temporary)
                except FileNotFoundError: pass
                raise
    return json.dumps({
        "status":"imported","records_restored":len(validated_store.records()),
        "runtime_files_verified":len(hashes),"runtime_code_installed":False,
        "dataset_corpora_restored":False,
        "checkpoint_type":"portable_cognitive_state",
        "model_artifact_type":"gaf" if manifest.get("schema")==4 else "legacy_checkpoint",
        "architecture_restored_with_state":manifest.get("schema")==4,
    },sort_keys=True)


def _write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,sort_keys=True,indent=2,ensure_ascii=False),encoding="utf-8")
    os.replace(tmp,path)

def _append_jsonl(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a",encoding="utf-8") as f:
        f.write(json.dumps(value,sort_keys=True,allow_nan=False)+"\n")
        f.flush(); os.fsync(f.fileno())

def run_engine_regression(state_dir=None,runtime_source_dir=None):
    """Run the repository's executable cognitive regression suite on-device."""
    import pytest
    from pathlib import Path
    test_root = (Path(runtime_source_dir) if runtime_source_dir else Path(__file__).resolve().parent) / "tests"
    if not test_root.is_dir():
        return json.dumps({"status":"unavailable","reason":"bundled engine tests are missing"})
    started = time.monotonic()
    code = int(pytest.main(["-q","--disable-warnings","--maxfail=1",str(test_root)]))
    result = {"status":"passed" if code == 0 else "failed",
              "pytest_exit_code":code,"elapsed_seconds":round(time.monotonic()-started,3),
              "suite":"bundled Gaifia engine regression","execution":"on_device",
              "nominal_parameter_target":350000000,
              "parameter_count_is_intelligence_metric":False}
    if state_dir:
        _write_json(Path(state_dir)/"latest-regression-report.json",result)
    return json.dumps(result,sort_keys=True)


def qualify_blueprint_gates(state_dir,runtime_source_dir=None):
    """Run stage-specific tests and record conservative G0-G6 qualification.

    G4-G6 remain partial until the missing broad-language, general procedure
    discovery, and integrated autonomous-control acceptance criteria exist.
    A green unit-test subset cannot silently promote a research stage to pass.
    """
    import pytest
    root=(Path(runtime_source_dir) if runtime_source_dir else Path(__file__).resolve().parent)/"tests"
    groups={
        "G0":["test_g0_substrate.py","test_g15_persistent_store.py"],
        "G1":["test_g1_reasoning.py","test_g2_incremental.py","test_g3_induction.py"],
        "G2":["test_g15_persistent_store.py","test_g16_procedure_memory.py","test_g37_cognitive_controller.py","test_cognitive_workspace.py"],
        "G3":["test_g24_learning_cycle.py","test_g25_curriculum.py","test_g26_learning_cohort.py","test_g27_training_session.py","test_g30_multi_domain_session.py","test_g31_relational_learning.py","test_g32_branching_learning.py","test_g33_stream_intake.py","test_phone_training.py"],
        "G4":["test_language_frontend.py"],
        "G5":["test_g17_procedure_lifecycle.py","test_g24_learning_cycle.py","test_g29_nary_learning_cycle.py","test_g31_relational_learning.py","test_g32_branching_learning.py"],
        "G6":["test_g13_active_inquiry.py","test_g18_robust_inquiry.py","test_g19_multiworld_inquiry.py","test_g20_adversarial_inquiry.py","test_g21_source_reliability.py","test_g22_source_drift.py","test_g23_deceptive_sources.py","test_dacs.py","test_specialist_workers.py","test_representation_construction.py","test_representation_evaluation.py","test_adaptive_planning.py","test_analogical_transfer.py"]
    }
    scope_complete={"G0":True,"G1":True,"G2":True,"G3":True,
        "G4":False,"G5":False,"G6":False}
    reasons={
        "G4":"Controlled grammar is implemented; broad compositional English acquisition and held-out language transfer are not yet complete.",
        "G5":"Validated arithmetic and relational procedure induction exist; general trace segmentation, code procedure discovery and full meta-procedure mastery remain incomplete.",
        "G6":"Inquiry, representation and worker components have tests; full autonomous integration, arbitration and end-to-end scoped autonomy remain incomplete."
    }
    gates={}
    for gate,files in groups.items():
        missing=[name for name in files if not (root/name).is_file()]
        if missing:
            code=2
            detail="missing acceptance tests: "+", ".join(missing)
        else:
            code=int(pytest.main(["-q","--disable-warnings","--maxfail=1"]+[str(root/name) for name in files]))
            detail="stage test subset passed" if code==0 else "stage test subset failed"
        passed=(code==0 and scope_complete[gate])
        gates[gate]={"tests":files,"test_exit_code":code,
            "tests_passed":code==0,"scope_complete":scope_complete[gate],
            "status":"passed" if passed else ("partial" if code==0 else "failed"),
            "reason":detail if code!=0 else reasons.get(gate,detail)}
    result={"schema":1,"execution":"on_device_only","gates":gates,
        "all_gates_passed":all(x["status"]=="passed" for x in gates.values()),
        "nominal_parameter_target":350000000,
        "parameter_count_is_intelligence_metric":False}
    _write_json(Path(state_dir)/"gate-qualification.json",result)
    return json.dumps(result,sort_keys=True)

def dacs_status(state_dir):
    from gaifia.dacs import DemandActivatedSubsystems
    manager=DemandActivatedSubsystems(Path(state_dir),
        warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    return json.dumps(manager.stats(),sort_keys=True)

def inspect_training_plan(plan_path):
    plan=_read_plan(plan_path)
    return json.dumps({"session_id":plan["session_id"],"gates":plan.get("gates",[]),
        "phases":plan.get("phases",[]),"training_tracks":plan.get("training_tracks",[]),
        "executable_episode_count":len(plan.get("episodes",[])),
        "episode_domains":sorted(set(x["domain"] for x in plan.get("episodes",[])))},sort_keys=True)

def review_and_stage_dataset(file_path,state_dir,dataset_id,domain,creator,license_url,
                             quality_score,provenance_note,human_review_confirmed,source_url=None):
    """G25/G33 metadata gate plus DACS streaming and generic JSONL normalization."""
    source_file=Path(file_path)
    if not source_file.is_file(): raise ValueError("downloaded dataset file not found")
    digest=hashlib.sha256(); byte_count=0; raw_count=0
    with source_file.open("rb") as source:
        while True:
            chunk=source.read(64*1024)
            if not chunk: break
            byte_count+=len(chunk); digest.update(chunk)
    fingerprint=digest.hexdigest()
    with source_file.open("rb") as source:
        raw_count=sum(1 for line in source if line.strip())
    sidecar=source_file.with_name(source_file.name+".metadata.json")
    details=json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
    license_raw=str(details.get("license","")).lower().strip()
    license_map={"cc0-1.0":"CC0-1.0","cc-by-4.0":"CC-BY-4.0","cc-by-3.0":"CC-BY-3.0",
        "cc-by-sa-4.0":"CC-BY-SA-4.0","mit":"MIT","apache-2.0":"Apache-2.0",
        "bsd-2-clause":"BSD-2-Clause","bsd-3-clause":"BSD-3-Clause","isc":"ISC",
        "0bsd":"0BSD","unlicense":"Unlicense"}
    license_id=license_map.get(license_raw,license_raw)
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    metadata=DatasetMetadata(dataset_id=dataset_id,title=source_file.name,domain=domain,
        source_url=source_url or ("https://huggingface.co/datasets/"+dataset_id),creator=creator,
        license_id=license_id,license_url=license_url,
        version=str(details.get("revision","unknown")),provenance_note=provenance_note,
        quality_score=float(quality_score),record_count=raw_count,
        content_fingerprint=fingerprint,safety_reviewed=bool(human_review_confirmed),
        contains_personal_data=not bool(human_review_confirmed),
        known_benchmark_contamination=False,executable_payloads=False)
    decision=assess_dataset(metadata)
    if decision.status is not IntakeStatus.ELIGIBLE:
        return json.dumps({"status":decision.status.value,"reasons":list(decision.reasons),
            "dataset_id":dataset_id,"rows_read":raw_count,"bytes":byte_count},sort_keys=True)

    dacs=DemandActivatedSubsystems(state,warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    source_id="download:"+dataset_id+":"+source_file.name
    relative=str(source_file.resolve().relative_to(state.resolve()))
    dacs.register(ResourceDescriptor(source_id,relative,metadata.version,fingerprint,
        byte_count,"application/jsonl",domain))
    raw_stream=dacs.stream_lines(source_id,max_bytes=50*1024*1024,max_records=100000,
        max_line_bytes=1_000_000,scope=domain)

    # Convert arbitrary JSONL rows to the strict, provenance-preserving G33
    # experience envelope. This is normalization, not semantic interpretation.
    normalized_dir=state/"datasets"/"normalized"
    normalized_dir.mkdir(parents=True,exist_ok=True)
    normalized_path=normalized_dir/(hashlib.sha256((dataset_id+"|"+source_file.name+"|"+metadata.version).encode()).hexdigest()[:16]+".jsonl")
    normalized_hash=hashlib.sha256(); normalized_bytes=0; normalized_count=0; normalization_rejected=0
    with normalized_path.open("wb") as output:
        for line_no,raw_line in enumerate(raw_stream,1):
            if normalized_count>=5000:
                normalization_rejected+=1
                continue
            try:
                source_row=json.loads(raw_line.decode("utf-8"))
                if isinstance(source_row,str):
                    content=source_row
                    row={}
                elif isinstance(source_row,dict):
                    row=source_row
                    if "task_type" in row:
                        content=json.dumps(row,sort_keys=True,ensure_ascii=False,separators=(",",":"))
                    else:
                        preferred=("code","source_code","content","text","sentence","question","problem",
                                   "prompt","instruction","description","completion","solution")
                        content=next((row.get(key) for key in preferred
                                      if isinstance(row.get(key),str) and row.get(key).strip()),None)
                        if content is None:
                            content=json.dumps(row,sort_keys=True,ensure_ascii=False,separators=(",",":"))
                else:
                    content=json.dumps(source_row,sort_keys=True,ensure_ascii=False,separators=(",",":"))
                    row={}
                if not content.strip():
                    normalization_rejected+=1; continue
                eid=None
                for key in ("experience_id","id","uuid","example_id"):
                    candidate=row.get(key)
                    if isinstance(candidate,(str,int)) and str(candidate).strip():
                        eid=str(candidate); break
                if eid is None:
                    eid=hashlib.sha256(dataset_id.encode()+b"|"+str(line_no).encode()+raw_line).hexdigest()
                group=None
                for key in ("group_id","repo_id","repository","repo","project","problem_id","task_id","source","url"):
                    candidate=row.get(key)
                    if isinstance(candidate,str) and candidate.strip():
                        group=candidate.strip(); break
                if group is None:
                    group=dataset_id+":row:"+str(line_no)
                normalized={"experience_id":eid,"group_id":group,"content":content,
                    "safety_reviewed":True,"contains_personal_data":False,
                    "source_locator":str(details.get("filename",source_file.name))+"#L"+str(line_no)}
                encoded=(json.dumps(normalized,sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf-8")
                if len(encoded)>1_000_000 or normalized_bytes+len(encoded)>60*1024*1024:
                    normalization_rejected+=1; continue
                output.write(encoded); normalized_hash.update(encoded)
                normalized_bytes+=len(encoded); normalized_count+=1
            except (UnicodeDecodeError,json.JSONDecodeError,TypeError,ValueError):
                normalization_rejected+=1
        output.flush(); os.fsync(output.fileno())
    normalized_fingerprint=normalized_hash.hexdigest()
    normalized_metadata=DatasetMetadata(dataset_id=metadata.dataset_id,title=metadata.title,
        domain=metadata.domain,source_url=metadata.source_url,creator=metadata.creator,
        license_id=metadata.license_id,license_url=metadata.license_url,version=metadata.version,
        provenance_note=metadata.provenance_note+" | normalized JSONL envelope; source SHA256="+fingerprint,
        quality_score=metadata.quality_score,record_count=normalized_count,
        content_fingerprint=normalized_fingerprint,safety_reviewed=True,
        contains_personal_data=False,known_benchmark_contamination=False,executable_payloads=False)
    normalized_decision=assess_dataset(normalized_metadata)
    if normalized_decision.status is not IntakeStatus.ELIGIBLE:
        return json.dumps({"status":normalized_decision.status.value,
            "reasons":list(normalized_decision.reasons),"normalization_rejected":normalization_rejected},sort_keys=True)
    normalized_id="normalized:"+dataset_id+":"+source_file.name
    normalized_relative=str(normalized_path.resolve().relative_to(state.resolve()))
    dacs.register(ResourceDescriptor(normalized_id,normalized_relative,metadata.version,
        normalized_fingerprint,normalized_bytes,"application/jsonl",domain))
    normalized_stream=dacs.stream_lines(normalized_id,max_bytes=60*1024*1024,
        max_records=5000,max_line_bytes=1_000_000,scope=domain)
    intake=read_jsonl_experiences(normalized_metadata,normalized_stream,
        expected_stream_sha256=normalized_fingerprint,max_records=5000,
        max_line_bytes=1_000_000,max_total_bytes=60*1024*1024)
    stage=state/"datasets"/"staged"; stage.mkdir(parents=True,exist_ok=True)
    target=stage/(hashlib.sha256((dataset_id+"|"+source_file.name+"|"+metadata.version).encode()).hexdigest()[:16]+".jsonl")
    with target.open("w",encoding="utf-8") as stream_out:
        for item in intake.experiences:
            stream_out.write(json.dumps({"experience_id":item.experience_id,"dataset_id":item.dataset_id,
                "domain":item.domain,"group_id":item.group_id,"content":item.content,
                "content_fingerprint":item.content_fingerprint,"source_locator":item.source_locator},
                sort_keys=True,ensure_ascii=False)+"\n")
    with target.open("rb") as staged_stream:
        staged_hash=hashlib.file_digest(staged_stream,"sha256").hexdigest()
    staged_id="staged:"+dataset_id+":"+source_file.name
    dacs.register(ResourceDescriptor(staged_id,str(target.resolve().relative_to(state.resolve())),
        metadata.version,staged_hash,target.stat().st_size,"application/jsonl",domain))
    _write_json(target.with_suffix(".metadata.json"),{
        "dataset_id":dataset_id,"title":metadata.title,"domain":metadata.domain,
        "revision":metadata.version,"license":metadata.license_id,
        "license_id":metadata.license_id,"license_url":metadata.license_url,
        "creator":metadata.creator,"provenance_note":metadata.provenance_note,
        "quality_score":metadata.quality_score,"source_url":metadata.source_url,
        "source_sha256":fingerprint,"normalized_sha256":normalized_fingerprint,
        "content_fingerprint":normalized_fingerprint,
        "record_count":len(intake.experiences),"accepted_records":len(intake.experiences),
        "safety_reviewed":metadata.safety_reviewed,
        "contains_personal_data":metadata.contains_personal_data,
        "known_benchmark_contamination":metadata.known_benchmark_contamination,
        "executable_payloads":metadata.executable_payloads,
        "normalization_rejected":normalization_rejected,"g33_rejected":len(intake.rejected),
        "status":"eligible_staged_not_learned"})
    return json.dumps({"status":"eligible_staged_not_learned",
        "accepted_records":len(intake.experiences),"normalization_rejected":normalization_rejected,
        "g33_rejected":len(intake.rejected),"bytes":intake.bytes_read,
        "staged_resource_id":staged_id,"dacs":dacs.stats(),
        "message":"Normalized and validated experiences are staged only. They have not yet been consumed by a domain learner."},sort_keys=True)


def add_user_dataset(file_path,state_dir,dataset_name,domain,creator,license_id,license_url,
                     quality_score,provenance_note,human_review_confirmed,source_format='text'):
    """Normalize pasted/imported JSON, JSONL, CSV, TSV, Markdown or text into the governed staging library."""
    from gaifia.dataset_workspace import prepare_pasted_dataset
    source=Path(file_path)
    if not source.is_file(): raise ValueError('selected dataset file does not exist')
    if source.stat().st_size>50*1024*1024: raise ValueError('user dataset exceeds 50 MiB limit')
    raw=source.read_text(encoding='utf-8-sig')
    if not raw.strip(): raise ValueError('dataset is empty')
    safe=''.join(c.lower() if c.isalnum() else '-' for c in dataset_name.strip())[:48].strip('-')
    if not safe: raise ValueError('dataset name must contain letters or numbers')
    family='user:'+safe
    batch=prepare_pasted_dataset(raw,dataset_name=dataset_name,domain=domain,
        source_family_id=family,format=source_format,language='en')
    target_dir=Path(state_dir)/'datasets'/'downloaded'
    target_dir.mkdir(parents=True,exist_ok=True)
    target=target_dir/(safe+'.jsonl')
    encoded=''.join(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\\n'
                    for row in batch.rows)
    if len(encoded.encode('utf-8'))>50*1024*1024: raise ValueError('normalized user dataset exceeds 50 MiB')
    target.write_text(encoded,encoding='utf-8')
    _write_json(target.with_name(target.name+'.metadata.json'),{
        'revision':'user-import-'+batch.digest[:16],'license':license_id.strip(),
        'filename':source.name,'origin':'user_paste_or_local_import','source_format':batch.format,
        'source_family_id':family,'intake_digest':batch.digest,
        'rejected_rows':list(batch.rejected)})
    source_url='https://local.invalid/user-provided/'+safe
    return review_and_stage_dataset(str(target),state_dir,'user/'+safe,domain,creator,license_url,
        quality_score,provenance_note,human_review_confirmed,source_url=source_url)



def import_codevault_source_page(state_dir, database="neon", query="", limit=10):
    """Import one CodeVault Neon/D1 page as canonical, pending-review G77 rows."""
    from gaifia.codevault_read_api import CodeVaultAPI, to_codevault_candidate
    from gaifia.provider_curriculum import _validate_task
    if database not in ("neon", "d1"):
        raise ValueError("database must be neon or d1")
    if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=10:
        raise ValueError("CodeVault phone import limit must be in 1..10")
    inbox=Path(state_dir)/"datasets"/"codevault_candidates"
    inbox.mkdir(parents=True,exist_ok=True)
    cursor_path=inbox/(database+".cursor.json")
    cursor_data={}
    if cursor_path.is_file():
        try:
            cursor_data=json.loads(cursor_path.read_text(encoding="utf-8"))
        except (OSError,ValueError,TypeError):
            raise ValueError("CodeVault import cursor is invalid; refusing to skip source records")
    query_digest=hashlib.sha256(query.encode("utf-8")).hexdigest()
    if cursor_data and cursor_data.get("query_digest") != query_digest:
        cursor_data={}
    if cursor_data.get("completed") is True:
        return json.dumps({"status":"complete","database":database,
                           "training_eligible":False,"message":"All CodeVault pages for this filter were imported."})
    offset=cursor_data.get("next_offset",0)
    if isinstance(offset,bool) or not isinstance(offset,int) or offset<0:
        raise ValueError("CodeVault import cursor must be a non-negative integer")
    api=CodeVaultAPI()
    page=api.list_source_files(query=query,limit=limit,offset=offset)
    candidates=[]
    rejected=[]
    for metadata in page.records:
        try:
            content=(api.fetch_source_file(metadata.source_file_id) if database=="neon"
                     else api.fetch_mirror_content(metadata.source_file_id))
            candidate=to_codevault_candidate(metadata,content,allow_d1_preview=(database=="d1"))
            validation_error=_validate_task(candidate["content"])
            if validation_error:
                raise ValueError("G77 candidate validation failed: "+validation_error)
            candidates.append(candidate)
        except Exception as exc:
            rejected.append({"source_file_id":metadata.source_file_id,"reason":str(exc)[:200]})
    next_offset=page.next_offset
    cursor_payload={"schema":1,"database":database,"query_digest":query_digest,
        "next_offset":next_offset if next_offset is not None else offset,
        "last_imported_offset":offset,"completed":next_offset is None,
        "last_rejected":rejected}
    if not candidates:
        _write_json(cursor_path,cursor_payload)
        return json.dumps({"status":"no_complete_source_files" if page.records else "empty",
            "database":database,"offset":offset,"next_offset":next_offset,
            "rejected":rejected,"training_eligible":False},ensure_ascii=False)
    encoded="".join(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n"
                    for row in candidates)
    digest=hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    filename=f"codevault-{database}-{offset}-{digest[:16]}.jsonl"
    target=inbox/filename
    target.write_text(encoded,encoding="utf-8")
    metadata={
        "origin":"codevault_public_read_api","database":database,
        "offset":offset,"next_offset":next_offset,
        "dataset_name":"CodeVault public source files","domain":"programming",
        "records":len(candidates),"intake_digest":digest,
        "review_status":"pending","training_eligible":False,
        "reason":"Source records remain pending upstream licence and immutable revision verification.",
        "rejected_rows":rejected,
    }
    _write_json(target.with_name(target.name+".metadata.json"),metadata)
    _write_json(cursor_path,cursor_payload)
    return json.dumps({"status":"imported_to_review_inbox","database":database,
        "records":len(candidates),"file":str(target),"metadata":metadata,
        "training_eligible":False},ensure_ascii=False)


def _train_programming_rows(state_dir, dataset_id, revision, rows, metadata):
    """Acquire only source-verified Python procedures under a group-disjoint G56 split.

    This verifies and stores provider-supplied reference procedures. It does
    not generate code or claim that Gaifia can solve arbitrary programming tasks.
    """
    from gaifia.programming_learner import (
        build_programming_task_partitions, evaluate_programming_task,
        learn_programming_task,
    )
    if not isinstance(metadata, DatasetMetadata):
        raise ValueError("programming acquisition requires complete reviewed dataset metadata")
    if metadata.dataset_id != dataset_id or metadata.version != revision:
        raise ValueError("programming metadata does not match the pinned dataset revision")
    if metadata.domain != "programming":
        raise ValueError("programming task rows require the explicitly reviewed programming domain")
    normalized = tuple(rows)
    experiences = []
    for line in normalized:
        try:
            outer = json.loads(line.decode("utf-8"))
            content = outer["content"]
            experience = Experience(
                outer["experience_id"], dataset_id, metadata.domain,
                outer["group_id"], content, outer["content_fingerprint"],
                outer.get("source_locator"),
            )
        except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
            raise ValueError("programming row is missing normalized G33 provenance") from exc
        experiences.append(experience)
    seed = int(hashlib.sha256(
        (dataset_id + "|" + revision + "|programming").encode("utf-8")
    ).hexdigest()[:8], 16)
    split = build_split_manifest(metadata, experiences, seed=seed, max_records=5000)
    partitions = build_programming_task_partitions(split, normalized)
    partition_rows = (
        ("training", partitions.training),
        ("validation", partitions.validation),
        ("sealed_test", partitions.sealed_test),
    )
    evaluations = {}
    failures = []
    for label, tasks in partition_rows:
        evaluations[label] = []
        for task in tasks:
            result = evaluate_programming_task(task)
            evaluations[label].append(result)
            if not result.passed:
                failures.append({
                    "partition": label, "task_id": task.task_id,
                    "tests_run": result.tests_run, "tests_passed": result.tests_passed,
                    "report_digest": result.report_digest,
                })
    if failures:
        return {
            "status": "rejected_invalid_reference_solutions",
            "split_digest": partitions.split_digest,
            "training_tasks": len(partitions.training),
            "validation_tasks": len(partitions.validation),
            "sealed_test_tasks": len(partitions.sealed_test),
            "failures": failures,
            "promoted_procedures": 0,
            "scope_note": "Provider reference programs failed their own declared tests; no programming procedures were promoted.",
        }

    live = PersistentCognitiveStore(Path(state_dir) / "cognitive-state.json")
    parent_snapshot = live.snapshot()
    parent_digest = stable_digest(parent_snapshot)
    with tempfile.TemporaryDirectory(prefix="gaifia-programming-candidate-") as folder:
        candidate = PersistentCognitiveStore(Path(folder) / "candidate-state.json")
        candidate.restore_snapshot(parent_snapshot, allow_replace=True)
        learned = [
            learn_programming_task(candidate, task)
            for task in partitions.training
        ]
        candidate_snapshot = candidate.snapshot()
        if candidate_snapshot != parent_snapshot:
            live.compare_and_swap_snapshot(
                candidate_snapshot, expected_current_digest=parent_digest,
            )
        promoted = [
            {
                "task_id": result.task_id, "status": result.status,
                "record_id": result.record_id, "record_version": result.record_version,
                "tests_run": result.evaluation.tests_run,
                "tests_passed": result.evaluation.tests_passed,
                "report_digest": result.evaluation.report_digest,
            }
            for result in learned
        ]
    return {
        "status": "acquired",
        "split_digest": partitions.split_digest,
        "training_tasks": len(partitions.training),
        "validation_tasks": len(partitions.validation),
        "sealed_test_tasks": len(partitions.sealed_test),
        "training_reference_solutions_verified": len(evaluations["training"]),
        "validation_reference_solutions_verified": len(evaluations["validation"]),
        "sealed_reference_solutions_verified": len(evaluations["sealed_test"]),
        "promoted_procedures": sum(row["status"] == "learned" for row in promoted),
        "procedures": promoted,
        "scope_note": "Only provider reference procedures that pass their own tests were acquired. Validation/test results evaluate source solutions, not Gaifia-generated code.",
    }


def _train_dataset_rows(state_dir,dataset_id,revision,rows,max_episodes=1,
                        session_scope="default",local_filename=None,
                        auxiliary_rows=None,auxiliary_revision=None,dataset_metadata=None):
    """Train only through registered, typed adapters over bounded verified rows.

    Arithmetic/n-ary and relational episodes use their disjoint evidence
    lifecycles. Controlled-language rows and static Python AST structure rows
    use held-out auxiliary adapters; arbitrary text is not learned and imported
    code is never executed.
    """
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    arithmetic_groups={}
    nary_groups={}
    relational_episodes=[]
    relational_task_ids=set()
    programming_rows=[]
    rejected=[]
    for line_no,raw in enumerate(rows,1):
        try:
            row=json.loads(raw.decode("utf-8"))
            content=row.get("content")
            if not isinstance(content,str): raise ValueError("content must be text")
            obj=json.loads(content)
            if not isinstance(obj,dict): raise ValueError("structured learning row must be a JSON object")
            task_type=str(obj.get("task_type",""))
            task_id=str(obj.get("task_id",row.get("experience_id",""))).strip()
            if not task_id: raise ValueError("task_id is required")
            group_id=str(row.get("group_id",row["experience_id"]))
            exp=Experience(str(row["experience_id"]),dataset_id,str(row.get("domain","")),
                group_id,content,str(row["content_fingerprint"]),row.get("source_locator"))
            if task_type=="arithmetic":
                if not {"x","y","output"}.issubset(obj): raise ValueError("arithmetic row needs x, y and output")
                arithmetic_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type=="nary_integer_expression":
                if not isinstance(obj.get("inputs"),list) or "output" not in obj:
                    raise ValueError("n-ary row needs inputs[] and output")
                nary_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type=="programming_task":
                programming_rows.append(raw)
            elif task_type in ("relational_chain","relational_branching"):
                if task_id in relational_task_ids:
                    raise ValueError("relational task_id must identify exactly one complete episode")
                relational_task_ids.add(task_id)
                common=dict(episode_id=task_id,
                    procedure_id="dataset:"+hashlib.sha256((dataset_id+"|"+task_id).encode()).hexdigest(),
                    target_predicate=str(obj["target_predicate"]),
                    training_facts=tuple(_atom(x) for x in obj["training_facts"]),
                    training_positive=tuple(_atom(x) for x in obj["training_positive"]),
                    training_negative=tuple(_atom(x) for x in obj["training_negative"]),
                    validation_facts=tuple(_atom(x) for x in obj["validation_facts"]),
                    validation_positive=tuple(_atom(x) for x in obj["validation_positive"]),
                    validation_negative=tuple(_atom(x) for x in obj["validation_negative"]),
                    provenance=Provenance(dataset_id,"huggingface_dataset",revision,
                        str(row.get("source_locator") or row["experience_id"])),
                    domain=str(row.get("domain","relational_reasoning")))
                if task_type=="relational_branching":
                    relational_episodes.append(BranchingRelationalLearningEpisode(
                        **common,body_length=int(obj.get("body_length",3)),
                        max_variables=int(obj.get("max_variables",3))))
                else:
                    relational_episodes.append(RelationalLearningEpisode(
                        **common,min_body_length=int(obj.get("min_body_length",2)),
                        max_body_length=int(obj.get("max_body_length",3))))
            else:
                rejected.append(f"{line_no}:no_registered_adapter_for_task_type")
        except Exception as exc:
            rejected.append(f"{line_no}:{type(exc).__name__}:{exc}")

    episodes=list(relational_episodes)
    split_reports=[]
    for task_id,items in sorted(arithmetic_groups.items()):
        if len(items)<4:
            rejected.append(task_id+":arithmetic_task_requires_at_least_four_grouped_examples")
            continue
        split=split_experiences((x[0] for x in items),validation_fraction=0.25,max_records=5000)
        by_id={x[0].experience_id:x[1] for x in items}
        train=tuple(ArithmeticExample(int(by_id[x.experience_id]["x"]),
            int(by_id[x.experience_id]["y"]),int(by_id[x.experience_id]["output"])) for x in split.training)
        valid=tuple(ArithmeticExample(int(by_id[x.experience_id]["x"]),
            int(by_id[x.experience_id]["y"]),int(by_id[x.experience_id]["output"])) for x in split.validation)
        if not train or not valid:
            rejected.append(task_id+":group_disjoint_split_did_not_produce_both_partitions")
            continue
        pid="dataset:"+hashlib.sha256((dataset_id+"|"+task_id).encode()).hexdigest()
        episodes.append(LearningEpisode(task_id,pid,train,valid,
            Provenance(dataset_id,"huggingface_dataset",revision,"task:"+task_id),
            max_operators=1))
        split_reports.append({"task_id":task_id,"training_examples":len(train),
            "validation_examples":len(valid),"rejected":list(split.rejected)})

    for task_id,items in sorted(nary_groups.items()):
        if len(items)<4:
            rejected.append(task_id+":nary_task_requires_at_least_four_grouped_examples")
            continue
        split=split_experiences((x[0] for x in items),validation_fraction=0.25,max_records=5000)
        by_id={x[0].experience_id:x[1] for x in items}
        train=tuple(NaryExample(tuple(int(v) for v in by_id[x.experience_id]["inputs"]),
            int(by_id[x.experience_id]["output"])) for x in split.training)
        valid=tuple(NaryExample(tuple(int(v) for v in by_id[x.experience_id]["inputs"]),
            int(by_id[x.experience_id]["output"])) for x in split.validation)
        if not train or not valid:
            rejected.append(task_id+":group_disjoint_split_did_not_produce_both_partitions")
            continue
        pid="dataset:"+hashlib.sha256((dataset_id+"|"+task_id).encode()).hexdigest()
        episodes.append(NaryLearningEpisode(task_id,pid,train,valid,
            Provenance(dataset_id,"huggingface_dataset",revision,"task:"+task_id),
            max_operators=2))

    programming_report = {"status":"not_present","promoted_procedures":0}
    if programming_rows:
        try:
            programming_report = _train_programming_rows(
                state_dir, dataset_id, revision, programming_rows, dataset_metadata,
            )
            if programming_report.get("status") != "acquired":
                rejected.append("programming:" + str(programming_report.get("status")))
        except Exception as exc:
            programming_report = {
                "status":"blocked", "promoted_procedures":0,
                "reason":f"{type(exc).__name__}:{exc}",
            }
            rejected.append("programming:" + programming_report["reason"])

    from phone_training_adapters import train_auxiliary_dataset_adapters
    auxiliary = (train_auxiliary_dataset_adapters(
        state, dataset_id, local_filename, rows=auxiliary_rows,
        revision=auxiliary_revision,
    ) if local_filename or auxiliary_rows is not None else {
        "validated_tasks":0,"adapter_reports":[],"rejected":[],
        "scope_warning":"No auxiliary adapter rows were supplied."
    })
    if not episodes:
        if programming_report.get("status") == "acquired":
            result = {
                "status":"programming_reference_procedures_acquired",
                "dataset_id":dataset_id,"execution":"on_device_only",
                "programming":programming_report,"rejected":rejected,
                "auxiliary_adapters":auxiliary,
            }
            _write_json(state/"latest-external-training-report.json",result)
            _append_jsonl(state/"training-metrics.jsonl",result)
            return json.dumps(result,sort_keys=True)
        if auxiliary["validated_tasks"]:
            result = {"status":"auxiliary_adapters_complete","dataset_id":dataset_id,
                "execution":"on_device_only","auxiliary_adapters":auxiliary,
                "programming":programming_report, **auxiliary}
            _write_json(state/"latest-external-training-report.json",result)
            _append_jsonl(state/"training-metrics.jsonl",result)
            return json.dumps(result,sort_keys=True)
        return json.dumps({"status":"no_trainable_records","dataset_id":dataset_id,
            "rejected":rejected,"programming":programming_report,
            "supported_task_types":["arithmetic","nary_integer_expression",
            "relational_chain","relational_branching","language_construction",
            "python_structure","programming_task"],
            "message":"No registered learner accepted these rows. They remain observations only."},sort_keys=True)
    session_id="dataset-"+hashlib.sha256((dataset_id+"|"+session_scope+"|"+revision).encode()).hexdigest()[:24]
    journal=state/"external-sessions"/(session_id+".json")
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    budget=ResourceBudget(max_steps=100_000_000,max_depth=128,max_candidates=2_000_000,
        max_records=100_000,max_wall_seconds=7200.0)
    progress=run_training_session(store,journal,session_id,episodes,
        max_episodes=max_episodes,budget_per_episode=budget)
    memory_digest=hashlib.sha256(store.snapshot().encode("utf-8")).hexdigest()
    session_digest=hashlib.sha256(journal.read_bytes()).hexdigest()
    checkpoint_digest=hashlib.sha256((memory_digest+"|"+session_digest).encode("utf-8")).hexdigest()
    result={"status":"complete" if progress.complete else "paused_or_in_progress",
        "session_id":session_id,"dataset_id":dataset_id,
        "episodes_total":progress.total_episodes,"next_episode":progress.next_episode,
        "completed":list(progress.completed),"learned":list(progress.learned),
        "not_learned":list(progress.not_learned),"deferred":list(progress.deferred),
        "invalid":list(progress.invalid),"paused":progress.paused,
        "cognitive_records":len(store.records()),"split_reports":split_reports,
        "rejected":rejected,"execution":"on_device_only","auxiliary_adapters":auxiliary,
        "programming":programming_report,
        "memory_sha256":memory_digest,"session_sha256":session_digest,
        "checkpoint_sha256":checkpoint_digest,
        "note":"Only registered adapters learn. Unrecognized source rows are rejected or retained as observations; they do not become competence."}
    _write_json(state/"latest-external-training-report.json",result)
    _append_jsonl(state/"training-metrics.jsonl",result)
    return json.dumps(result,sort_keys=True)

def train_staged_dataset(state_dir,dataset_id,local_filename,max_episodes=1):
    """Train registered typed adapters over DACS-verified local staged data."""
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    dacs=DemandActivatedSubsystems(state,warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    resource_id="staged:"+dataset_id+":"+local_filename
    source_meta=None
    for meta_path in (state/"datasets"/"staged").glob("*.metadata.json"):
        try:
            candidate=json.loads(meta_path.read_text(encoding="utf-8"))
            if candidate.get("dataset_id")==dataset_id:
                source_meta=candidate; break
        except (OSError,ValueError):
            continue
    if source_meta is None:
        raise ValueError("staged dataset provenance metadata is missing")
    revision=str(source_meta.get("revision","unknown"))
    dataset_metadata = None
    try:
        required = ("title","domain","source_url","creator","license_id",
                    "license_url","provenance_note","quality_score","content_fingerprint")
        if all(key in source_meta for key in required):
            dataset_metadata = DatasetMetadata(
                dataset_id=dataset_id,title=source_meta["title"],domain=source_meta["domain"],
                source_url=source_meta["source_url"],creator=source_meta["creator"],
                license_id=source_meta["license_id"],license_url=source_meta["license_url"],
                version=revision,provenance_note=source_meta["provenance_note"],
                quality_score=float(source_meta["quality_score"]),
                record_count=int(source_meta.get("record_count",source_meta.get("accepted_records",0))),
                content_fingerprint=source_meta["content_fingerprint"],
                safety_reviewed=bool(source_meta.get("safety_reviewed",False)),
                contains_personal_data=bool(source_meta.get("contains_personal_data",False)),
                known_benchmark_contamination=bool(source_meta.get("known_benchmark_contamination",False)),
                executable_payloads=bool(source_meta.get("executable_payloads",False)),
            )
    except (TypeError,ValueError,KeyError):
        dataset_metadata = None
    rows=dacs.stream_lines(resource_id,max_bytes=50*1024*1024,
        max_records=5000,max_line_bytes=1_000_000)
    return _train_dataset_rows(state_dir,dataset_id,revision,rows,max_episodes,
        session_scope="local:"+local_filename,local_filename=local_filename,
        dataset_metadata=dataset_metadata)


def train_remote_dataset(state_dir,dataset_id,revision,config,split,domain,creator,
                         license_id,license_url,quality_score,provenance_note,
                         human_review_confirmed,max_records=200,page_size=25,
                         max_episodes=1,token=None,source_format="gaifia_typed_v1"):
    """Stream a bounded pinned provider slice directly into registered learners.

    Only a small in-memory slice is held. The corpus is never written to disk.
    A durable cursor advances only after the corresponding learning session
    completes; interrupted sessions replay the same pinned slice safely.
    """
    from gaifia.remote_dataset_stream import (
        RemoteDatasetPin, RemoteStreamCheckpoint, inspect_huggingface_dataset,
        stream_huggingface_rows,
    )
    from gaifia.g33_stream_intake import read_jsonl_experiences
    pin=RemoteDatasetPin(dataset_id,revision,config,split)
    if human_review_confirmed is not True:
        raise ValueError("explicit safety, rights, privacy, benchmark-contamination and quality review is required")
    if not isinstance(max_records,int) or isinstance(max_records,bool) or not 1<=max_records<=5000:
        raise ValueError("max_records must be within 1..5000")
    if not isinstance(page_size,int) or isinstance(page_size,bool) or not 1<=page_size<=100:
        raise ValueError("page_size must be within 1..100")
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    pin_key=hashlib.sha256((dataset_id+"|"+revision+"|"+config+"|"+split+"|"+source_format).encode()).hexdigest()[:24]
    checkpoint_path=state/"remote-stream-checkpoints"/(pin_key+".json")
    checkpoint=RemoteStreamCheckpoint.load(checkpoint_path,pin)
    start_offset=checkpoint.next_offset
    provider=inspect_huggingface_dataset(dataset_id,token=token)
    from gaifia.provider_curriculum import (
        ProviderDatasetCard, ProviderReview, canonical_license, normalize_provider_rows,
    )
    license_id=canonical_license(license_id)
    if not license_id:
        raise ValueError("provider licence is missing or outside the approved allowlist")
    card=ProviderDatasetCard(
        dataset_id=dataset_id, revision=str(provider.get("revision") or ""),
        license_id=str(provider.get("license_id") or ""),
        gated=provider.get("gated",False), private=provider.get("private",False),
    )
    review=ProviderReview(
        dataset_id=dataset_id, revision=revision, license_id=license_id,
        reviewer="explicit-device-owner-confirmation",
        review_id="provider-review:"+uuid.uuid4().hex,
        rights_approved=True, safety_approved=True, privacy_approved=True,
        benchmark_approved=True, quality_approved=True,
    )
    from gaifia.source_dataset_adapters import adapt_source_rows
    raw_rows = []
    raw_bytes_received = 0
    last_report = None
    for row, report in stream_huggingface_rows(
        pin,max_records=max_records,page_size=page_size,
        max_page_bytes=1_000_000,start_offset=checkpoint.next_offset,token=token,
    ):
        try:
            encoded_row = json.dumps(
                row,sort_keys=True,ensure_ascii=False,allow_nan=False,
            ).encode("utf-8")
        except (TypeError,ValueError) as exc:
            raise ValueError("remote provider row is not bounded JSON data") from exc
        if len(encoded_row) > 1_000_000:
            raise ValueError("remote provider row exceeds the 1 MiB source-row budget")
        raw_bytes_received += len(encoded_row)
        if raw_bytes_received > 16*1024*1024:
            raise ValueError("remote provider raw stream exceeds the 16 MiB intake budget")
        raw_rows.append(row)
        last_report = report
    provider_offset = last_report.next_offset if last_report is not None else checkpoint.next_offset
    raw_rows_seen = len(raw_rows)
    converted, adapter_rejected = adapt_source_rows(
        dataset_id, source_format, raw_rows, revision=revision,
        config=config, split=split, max_records=max_records,
    )
    source_adapter_accepted = len(converted)
    del raw_rows
    class _ProviderOffset:
        def __init__(self, next_offset):
            self.next_offset = next_offset
    adapted_stream = ((row, _ProviderOffset(provider_offset)) for row in converted)
    provider_intake=normalize_provider_rows(
        adapted_stream, card=card,review=review,max_records=max_records,
        max_row_bytes=1_000_000,max_total_bytes=16*1024*1024,
    )
    del converted
    if not converted:
        provider_intake = replace(provider_intake, next_offset=provider_offset)
    normalized_lines=provider_intake.jsonl_lines
    if not normalized_lines:
        advanced = raw_rows_seen > 0 and provider_offset > checkpoint.next_offset
        if advanced:
            RemoteStreamCheckpoint(pin,provider_offset,
                checkpoint.rows_acknowledged+raw_rows_seen).save(checkpoint_path)
        return json.dumps({
            "status":"no_eligible_remote_rows","dataset_id":dataset_id,
            "source_format":source_format,
            "checkpoint_offset":provider_offset if advanced else checkpoint.next_offset,
            "checkpoint_advanced":advanced,
            "rows_seen":raw_rows_seen,
            "source_adapter_rejected":list(adapter_rejected[:500]),
            "rows_rejected":provider_intake.rows_rejected,
            "rejected":list(provider_intake.rejected),
            "persisted_corpus":False,
        },sort_keys=True)
    stream_digest=provider_intake.stream_sha256
    metadata=DatasetMetadata(
        dataset_id=dataset_id,title=dataset_id,domain=domain,
        source_url="https://huggingface.co/datasets/"+dataset_id,
        creator=creator,license_id=license_id,license_url=license_url,
        version=revision,provenance_note=provenance_note,
        quality_score=float(quality_score),record_count=len(normalized_lines),
        content_fingerprint=stream_digest,safety_reviewed=True,
        contains_personal_data=False,known_benchmark_contamination=False,
        executable_payloads=False)
    intake=read_jsonl_experiences(metadata,normalized_lines,
        expected_stream_sha256=stream_digest,max_records=max_records,
        max_line_bytes=1_000_000,max_total_bytes=16*1024*1024)
    training_rows=[]
    for experience in intake.experiences:
        training_rows.append((json.dumps({
            "experience_id":experience.experience_id,
            "group_id":experience.group_id,"domain":domain,
            "content":experience.content,
            "content_fingerprint":experience.content_fingerprint,
            "source_locator":experience.source_locator,
        },ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"))
    session_scope="remote:"+source_format+":"+config+":"+split+":"+str(start_offset)
    raw_result=_train_dataset_rows(
        state_dir,dataset_id,revision,iter(training_rows),max_episodes,
        session_scope=session_scope,auxiliary_rows=training_rows,
        auxiliary_revision=revision,dataset_metadata=metadata,
    )
    result=json.loads(raw_result)
    advanced=False
    if result.get("status") in ("complete","auxiliary_adapters_complete",
                                "programming_reference_procedures_acquired"):
        RemoteStreamCheckpoint(pin,provider_intake.next_offset,
            checkpoint.rows_acknowledged+raw_rows_seen).save(checkpoint_path)
        advanced=True
    result["remote_stream"]={
        "provider":"huggingface_dataset_server","dataset_id":dataset_id,
        "revision":revision,"config":config,"split":split,
        "source_format":source_format,
        "rows_received":raw_rows_seen,
        "raw_bytes_received":raw_bytes_received,
        "source_adapter_accepted":source_adapter_accepted,
        "source_adapter_rejected":list(adapter_rejected[:500]),
        "rows_normalized":provider_intake.rows_accepted,
        "provider_intake_rejected":list(provider_intake.rejected),
        "rows_accepted":len(intake.experiences),
        "g33_rejected":list(intake.rejected),
        "provider_license_id":provider.get("license_id"),
        "review_record":{
            "review_id":review.review_id,"reviewer":review.reviewer,
            "dataset_id":review.dataset_id,"revision":review.revision,
            "license_id":review.license_id,
            "rights_approved":review.rights_approved,
            "safety_approved":review.safety_approved,
            "privacy_approved":review.privacy_approved,
            "benchmark_approved":review.benchmark_approved,
            "quality_approved":review.quality_approved,
            "authentication":"explicit_device_owner_confirmation_not_independently_authenticated",
        },
        "bytes_received":provider_intake.bytes_normalized,
        "start_offset":start_offset,"next_offset":provider_intake.next_offset,
        "checkpoint_advanced":advanced,"persisted_corpus":False,
        "checkpoint_path":str(checkpoint_path),
    }
    _write_json(state/"latest-remote-training-report.json",result)
    _append_jsonl(state/"training-metrics.jsonl",result)
    return json.dumps(result,sort_keys=True)



def consume_staged_dataset(state_dir,dataset_id,local_filename):
    """Interpret reviewed staged rows into provenance-linked observations.

    This is provisional acquisition only. It does not promote beliefs or
    procedures and never executes imported programming examples.
    """
    state=Path(state_dir)
    dacs=DemandActivatedSubsystems(state,warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    resource_id="staged:"+dataset_id+":"+local_filename
    stream=dacs.stream_lines(resource_id,max_bytes=50*1024*1024,max_records=5000,
        max_line_bytes=1_000_000)
    metadata_rows=list((state/"datasets"/"staged").glob("*.metadata.json"))
    source_meta=None
    for p in metadata_rows:
        try:
            row=json.loads(p.read_text(encoding="utf-8"))
            if row.get("dataset_id")==dataset_id:
                source_meta=row; break
        except (OSError,ValueError):
            continue
    if source_meta is None: raise ValueError("staged dataset provenance metadata is missing")
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    added=already=abstained=invalid=0
    for raw in stream:
        try:
            row=json.loads(raw.decode("utf-8"))
            content=row["content"]; domain=row["domain"]
            if not isinstance(content,str): raise ValueError("content must be text")
            payload={"dataset_id":dataset_id,"domain":domain,"group_id":row["group_id"],
                "experience_id":row["experience_id"],"content_fingerprint":row["content_fingerprint"]}
            kind="observation"
            if domain in ("programming","software_engineering"):
                analysis=analyze_python_source(content)
                payload.update({"language":"python","source_sha256":analysis.source_sha256,
                    "node_count":analysis.node_count,"function_count":analysis.function_count,
                    "class_count":analysis.class_count,"call_count":analysis.call_count,
                    "loop_count":analysis.loop_count,"conditional_count":analysis.conditional_count,
                    "typed_relational_facts":list(analysis.facts)})
                kind="programming_structure_observation"
            else:
                parsed=parse_controlled_utterance(content)
                if parsed.status is ParseStatus.PARSED and parsed.meaning is not None:
                    m=parsed.meaning
                    payload.update({"construction":m.construction,"speech_act":m.speech_act.value,
                        "task_family":m.task_family.value,"subject":m.subject,"relation":m.relation,
                        "object":m.object,"polarity":m.polarity,"source_text":content})
                    kind="language_observation"
                elif domain=="mathematics":
                    try: math_row=json.loads(content)
                    except (ValueError,TypeError): math_row=None
                    if isinstance(math_row,dict) and {"x","y","output"}.issubset(math_row):
                        payload["arithmetic_example"]={k:int(math_row[k]) for k in ("x","y","output")}
                        kind="mathematics_example_observation"
                    else:
                        abstained+=1; continue
                else:
                    abstained+=1; continue
            locator=row.get("source_locator") or row["experience_id"]
            provenance=Provenance(dataset_id,"huggingface_dataset",
                str(source_meta.get("revision","unknown")),str(locator))
            record_id="dataset-observation:"+hashlib.sha256(
                (dataset_id+"|"+row["experience_id"]).encode("utf-8")).hexdigest()
            if store.get(record_id) is not None:
                already+=1; continue
            store.add(CognitiveRecord(record_id,kind,payload,provenance))
            added+=1
        except Exception:
            invalid+=1
    return json.dumps({"status":"provisional_observations_acquired","dataset_id":dataset_id,
        "added":added,"already_present":already,"abstained":abstained,"invalid":invalid,
        "cognitive_record_count":len(store.records()),
        "warning":"Observations are not validated beliefs, concepts, procedures or demonstrated competence."},sort_keys=True)


def submit_external_resource_link(state_dir,url,resource_kind="unknown",title="",notes=""):
    """Queue a user-pasted HTTPS source URL; never fetch or train from it."""
    from gaifia.external_resource_intake import submit_external_resource
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    row=submit_external_resource(store,url,resource_kind=resource_kind,title=title,
        notes=notes,submitted_by="android-owner")
    return json.dumps({"status":"pending_review","submission_id":row.submission_id,
        "url":row.url,"resource_kind":row.resource_kind,
        "message":"Saved to the source inbox. Nothing was downloaded or trained."},sort_keys=True)

def list_external_resource_links(state_dir):
    """List inert external source submissions from the shared cognitive store."""
    from gaifia.external_resource_intake import list_external_resources
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    rows=list_external_resources(store)
    return json.dumps({"count":len(rows),"resources":[
        {"submission_id":x.submission_id,"url":x.url,"kind":x.resource_kind,
         "title":x.title,"notes":x.notes,"status":x.status}
        for x in rows]},sort_keys=True)



# One writer per app-private training state directory. The process lock is
# released by the Android service in finally and recovered if the process dies.
_TRAINING_PROCESS_LOCKS = {}

def acquire_training_process_lock(state_path):
    from gaifia.training_run_control import TrainingProcessLock
    key = str(Path(state_path).resolve())
    if key in _TRAINING_PROCESS_LOCKS:
        raise RuntimeError("this process already owns the training state lock")
    lock = TrainingProcessLock(Path(key) / "training-process.lock")
    lock.acquire()
    _TRAINING_PROCESS_LOCKS[key] = lock
    return json.dumps({"status": "locked", "state_path": key}, sort_keys=True)

def release_training_process_lock(state_path):
    key = str(Path(state_path).resolve())
    lock = _TRAINING_PROCESS_LOCKS.pop(key, None)
    if lock is None:
        return json.dumps({"status": "not_locked", "state_path": key}, sort_keys=True)
    lock.release()
    return json.dumps({"status": "released", "state_path": key}, sort_keys=True)
