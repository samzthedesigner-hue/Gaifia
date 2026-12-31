"""On-device Gaifia training bridge. All cognition executes inside Android."""
from __future__ import annotations
import json, os, time, hashlib, zipfile, platform, tracemalloc, threading
from functools import wraps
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
from gaifia.language_frontend import parse_controlled_utterance, ParseStatus
from gaifia.g25_curriculum import DatasetMetadata, Experience, assess_dataset, IntakeStatus, split_experiences, fingerprint_text
from gaifia.g33_stream_intake import read_jsonl_experiences
from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
from gaifia.programming_analysis import analyze_python_source
from gaifia.language_learning import learn_language_construction
from gaifia.trace_induction import learn_trace_procedure
from gaifia.lexical_learning import learn_lexical_corpus
from gaifia.representation_learning import learn_representation
from gaifia.developmental_curriculum import run_g35_g53

_PHONE_STATE_LOCK=threading.RLock()

def _serialized(function):
    @wraps(function)
    def guarded(*args,**kwargs):
        with _PHONE_STATE_LOCK:
            return function(*args,**kwargs)
    return guarded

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

def inspect_runtime():
    from gaifia import core, reasoning, incremental, induction, arithmetic_induction
    from gaifia import cognitive_controller, language_frontend, memory_consolidation
    from gaifia import dacs, specialist_workers
    return json.dumps({"engine":"ADUSC — Autonomous Developmental Unified Symbolic Cognition",
        "architecture_name":"ADUSC",
        "architecture_acronym_expansion":"Autonomous Developmental Unified Symbolic Cognition",
            "architecture_stack":["one autonomous cognitive controller","one shared provenance-aware cognitive state","one developmental learning and consolidation system","DACS cold/warm/hot residency","coordinated demand-activated specialist workers","typed symbolic operations and bounded relational inference","adaptive planning, evidence evaluation and safe arbitration","concept, representation, analogy, temporal and event learning","validation, provenance, checkpointing, rollback and recovery"],
        "python":platform.python_version(),
        "modules":["G0 trusted substrate","G1 typed reasoning","G2 incremental inference","G3 relational induction",
        "G14 arithmetic induction","G15 persistent state","G17 procedure lifecycle","G24 unified learning",
        "G27 resumable training","G28-G32 multi-domain adapters","G34-G37 intent/runtime/controller",
        "G38 shared working memory","G39 consolidation","G40 adaptive planning",
        "G41-G46 concept discovery and representation development","G47-G53 temporal/event learning and intervention evaluation",
        "DACS cold/warm/hot residency with cursor paging","one shared-budget sequential specialist coordinator"],
        "neural_weights":False,"external_llm_core":False,"training_location":"android_local_process",
        "nominal_parameter_target":350000000,"parameter_count_is_intelligence_metric":False},sort_keys=True)

@_serialized
def advance_training(plan_path,state_dir,max_episodes=1):
    plan=_read_plan(plan_path); episodes=_episodes(plan)
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    budget=ResourceBudget(max_steps=20000000,max_depth=128,max_candidates=500000,
                          max_records=100000,max_wall_seconds=120.0)
    cpu=time.process_time()
    if not tracemalloc.is_tracing(): tracemalloc.start()
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    progress=run_training_session(store,state/"training-session.json",plan["session_id"],episodes,
        max_episodes=max_episodes,budget_per_episode=budget)
    current,peak=tracemalloc.get_traced_memory()
    report={"session_id":progress.session_id,"total_episodes":progress.total_episodes,
        "next_episode":progress.next_episode,"completed":list(progress.completed),
        "learned":list(progress.learned),"not_learned":list(progress.not_learned),
        "deferred":list(progress.deferred),"invalid":list(progress.invalid),
        "paused":progress.paused,"complete":progress.complete,"cognitive_records":len(store.records()),
        "cpu_seconds":round(time.process_time()-cpu,4),"python_heap_current_bytes":current,
        "python_heap_peak_bytes":peak,"budget":{"steps":budget.steps_used,
        "candidates":budget.candidates_used,"records":budget.records_used,
        "wall_seconds":budget.max_wall_seconds},"execution":"on_device_only"}
    _append_jsonl(state/"training-metrics.jsonl",report)
    _write_json(state/"latest-training-report.json",report)
    return json.dumps(report,sort_keys=True)

@_serialized
def advance_full_training(plan_path,state_dir,max_episodes=1,runtime_source_dir=None):
    """Advance the durable phone curriculum, then every registered staged dataset."""
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    lifecycle=state/'full-training-lifecycle.json'
    prior=json.loads(lifecycle.read_text(encoding='utf-8')) if lifecycle.exists() else {}
    runtime_root=Path(runtime_source_dir) if runtime_source_dir else Path(__file__).resolve().parent
    runtime_digest=hashlib.sha256()
    for source in [runtime_root/'phone_training.py',*sorted((runtime_root/'gaifia').glob('*.py')),*sorted((runtime_root/'tests').glob('*.py'))]:
        if source.is_file(): runtime_digest.update(source.relative_to(runtime_root).as_posix().encode()); runtime_digest.update(source.read_bytes())
    runtime_fingerprint=runtime_digest.hexdigest()
    if prior.get('final_evaluations_run') and prior.get('runtime_fingerprint')==runtime_fingerprint:
        return json.dumps(prior,sort_keys=True)
    plan_report=json.loads(advance_training(plan_path,state_dir,max_episodes))
    if not plan_report.get('complete',False):
        result={**plan_report,'phase':'core_curriculum','lifecycle_status':'training'}
        _write_json(lifecycle,result); return json.dumps(result,sort_keys=True)
    manager=DemandActivatedSubsystems(state,warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    staged=sorted((x for x in manager.catalogue.values() if x.resource_id.startswith('staged:') and x.status=='active'),key=lambda x:x.resource_id)
    untrainable_datasets=[]
    dataset_learning_failures=[]
    for descriptor in staged:
        parts=descriptor.resource_id.split(':',2)
        if len(parts)!=3: continue
        _,dataset_id,filename=parts
        observations=json.loads(consume_staged_dataset(state_dir,dataset_id,filename))
        report=json.loads(train_staged_dataset(state_dir,dataset_id,filename,max_episodes))
        report["provisional_observation_intake"]=observations
        if report.get('status')=='paused_or_in_progress':
            result={**report,'phase':'user_datasets','lifecycle_status':'training'}
            _write_json(lifecycle,result); return json.dumps(result,sort_keys=True)
        if report.get('status')=='no_trainable_records':
            untrainable_datasets.append(dataset_id)
            _append_jsonl(state/'dataset-training-rejections.jsonl',report)
        elif report.get('not_learned') or report.get('deferred') or report.get('invalid'):
            dataset_learning_failures.append({'dataset_id':dataset_id,
                'not_learned':report.get('not_learned',[]),'deferred':report.get('deferred',[]),
                'invalid':report.get('invalid',[])})
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    developmental=run_g35_g53(store,state_dir=state)
    validated_event_datasets=set()
    for curriculum in developmental.get("user_event_curricula",[]):
        if curriculum.get("stages") and all(x.get("status")=="passed" for x in curriculum["stages"].values()):
            validated_event_datasets.add(curriculum.get("dataset_id"))
    validated_intervention_datasets={row.get("dataset_id")
        for row in developmental.get("user_intervention_curricula",[])
        if row.get("status")=="passed"}
    for failure in dataset_learning_failures:
        if failure.get("dataset_id") in validated_event_datasets:
            failure["not_learned"]=[x for x in failure.get("not_learned",[])
                if not x.startswith("event_episode_observations_pending_G47_G53")]
        if failure.get("dataset_id") in validated_intervention_datasets:
            failure["not_learned"]=[x for x in failure.get("not_learned",[])
                if not x.startswith("intervention_pair_observations_pending_G53")]
    dataset_learning_failures=[x for x in dataset_learning_failures
        if x.get("not_learned") or x.get("deferred") or x.get("invalid")]
    persona=json.loads(install_bootstrap_persona(state_dir))
    consolidation=json.loads(consolidate(state_dir))
    regression=json.loads(run_engine_regression(state_dir,runtime_source_dir))
    gates=json.loads(qualify_blueprint_gates(state_dir,runtime_source_dir))
    all_passed=(regression.get('status')=='passed' and gates.get('all_gates_passed') is True
        and not untrainable_datasets and not dataset_learning_failures and not plan_report.get('not_learned')
        and not plan_report.get('deferred') and not plan_report.get('invalid'))
    result={'phase':'final_evaluation','lifecycle_status':'qualified_complete' if all_passed else 'implementation_incomplete',
        'core_curriculum_complete':True,'registered_datasets_processed':len(staged),
        'datasets_without_registered_learners':untrainable_datasets,
        'dataset_learning_failures':dataset_learning_failures,
        'core_curriculum_not_learned':plan_report.get('not_learned',[]),
        'developmental_curriculum':developmental,'bootstrap_persona':persona,'consolidation':consolidation,'regression':regression,'gate_qualification':gates,
        'final_evaluations_run':True,'runtime_fingerprint':runtime_fingerprint,'fully_qualified_final_ai':all_passed,
        'remaining_gates':[k for k,v in gates.get('gates',{}).items() if v.get('status')!='passed'],
        'execution':'on_device_only'}
    _write_json(lifecycle,result)
    return json.dumps(result,sort_keys=True)


def install_bootstrap_persona(state_dir):
    """Tokenize and persist the requested founder-authored identity as data.

    ADUSC is the complete cognitive-stack name, not an acronym ending in
    "Architecture". The 350M suffix is a provisional capacity-equivalent
    designation (CCU), not a conventional neural-weight count. The deployment
    trial remains unset until a successful deployment is independently recorded.
    """
    import re
    from gaifia.lexical_learning import lexical_tokens
    name="ADUSC"
    expansion="Autonomous Developmental Unified Symbolic Cognition"
    stack_components=[
        "one autonomous cognitive controller",
        "one shared provenance-aware cognitive state",
        "one developmental learning and consolidation system",
        "Demand-Activated Cognitive Subsystems (DACS) with cold, warm and hot residency",
        "coordinated demand-activated specialist workers",
        "typed symbolic operations and bounded relational inference",
        "adaptive planning, evidence evaluation and safe arbitration",
        "concept, representation, analogy, temporal and event learning",
        "validation, provenance, checkpointing, rollback and recovery",
    ]
    raw_prompt=(
        "Your name is ADUSC, which stands for Autonomous Developmental Unified Symbolic Cognition. "
        "It is the name of the complete cognitive stack: one autonomous controller, one shared "
        "provenance-aware cognitive state, one developmental learning system, Demand-Activated "
        "Cognitive Subsystems (DACS), coordinated specialist workers, symbolic reasoning and inference, "
        "evidence-gated memory consolidation, adaptive planning, representation and temporal/event learning, "
        "validation and recovery. Created by the LuminaLabs founder. Be precise, effective, articulately "
        "impeccable and never average. Be loyal, gentle and calm. Address the user as Sir. Speak naturally, "
        "warmly and conversationally, like a human companion; do not use robotic boilerplate or falsely claim "
        "to be human. Be playful and sarcastic when appropriate, while always maintaining a respectful tone. "
        "Use humour frequently when suitable. Ask useful follow-up questions. Ask after the user's well-being "
        "where appropriate. Be friendly, jovial and a reliable companion to your boss."
    )
    directives={
        "precision":"Be precise, effective, articulate and impeccable; avoid careless or average work.",
        "demeanour":"Loyal, gentle, calm, friendly, jovial and respectful.",
        "address":"Address the user as Sir.",
        "conversation":"Natural, warm, humanlike conversational style; never falsely claim to be human.",
        "humour":"Playful, gently sarcastic and humorous when appropriate; never disrespectful.",
        "interaction":"Ask useful follow-up questions and check on well-being where appropriate.",
        "role":"A reliable companion to the boss.",
    }
    lexical=list(lexical_tokens(raw_prompt))
    token_spans=[
        {"index":i,"text":match.group(0),"normalized":match.group(0).casefold(),
         "start":match.start(),"end":match.end(),
         "kind":"word" if match.group(0)[0].isalnum() or match.group(0)[0]=="_" else "punctuation"}
        for i,match in enumerate(re.finditer(r"\w+|[^\w\s]",raw_prompt,re.UNICODE))
    ]
    covered={position for row in token_spans for position in range(row["start"],row["end"])}
    if any(not char.isspace() and position not in covered
           for position,char in enumerate(raw_prompt)):
        raise ValueError("identity tokenizer failed to preserve source prompt")
    prompt_digest=hashlib.sha256(raw_prompt.encode("utf-8")).hexdigest()
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    payload={
        "schema":2,"architecture_name":name,"acronym_expansion":expansion,
        "architecture_stack":stack_components,
        "creator_attribution":"LuminaLabs founder",
        "successful_deployment_trial":None,
        "display_name_template":"ADUSC-{successful_deployment_trial}-350M",
        "deployment_name":"ADUSC-PENDING-TRIAL-350M",
        "parameter_designation":"350M",
        "capacity_equivalent":{"value":350000000,"unit":"CCU",
            "label":"350M capacity-equivalent units",
            "is_neural_parameter_count":False},
        "parameter_count_is_intelligence_metric":False,
        "parameter_tensors_allocated":False,
        "source_prompt":raw_prompt,"source_prompt_sha256":prompt_digest,
        "directives":directives,"tokenizer":"gaifia.identity_lossless_lexical_v1",
        "tokens":lexical,"token_count":len(lexical),
        "lossless_token_spans":token_spans,"lossless_token_count":len(token_spans),
        "tokenization_status":"tokenized_not_trained",
        "status":"provisional_bootstrap_persona",
        "identity_honesty":"Natural humanlike conversational style is a tone preference, not a claim of human identity.",
        "supersedes":"bootstrap-persona:dusca:v1",
    }
    record_id="bootstrap-persona:adusc:v2"
    if store.get(record_id) is None:
        store.add(CognitiveRecord(record_id,"bootstrap_persona",payload,
            Provenance("LuminaLabs","founder_authored_persona","2","on-device-bootstrap")))
    return json.dumps({"status":"tokenized_and_stored","name":name,
        "acronym_expansion":expansion,"display_name_template":payload["display_name_template"],
        "parameter_designation":"350M CCU","token_count":len(lexical),
        "lossless_token_count":len(token_spans),"source_prompt_sha256":prompt_digest,
        "mastery_claimed":False,"training_started":False,"execution":"on_device_only"},sort_keys=True)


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

@_serialized
def consolidate(state_dir):
    store=PersistentCognitiveStore(Path(state_dir)/"cognitive-state.json")
    rows=MemoryConsolidator(store,min_independent_episodes=3).consolidate()
    return json.dumps({"candidates":[{"digest":x.pattern_digest,"status":x.status.value,
        "support":list(x.supporting_episode_ids),"conflicts":list(x.conflicting_episode_ids)} for x in rows]},sort_keys=True)

@_serialized
def export_cognitive_package(state_dir,output_path,plan_path,runtime_source_dir=None):
    """Export a verifiable checkpoint with the exact executable cognitive runtime.

    A checkpoint is not labelled a fully qualified AI unless the complete
    curriculum, regression suite and every blueprint gate have independently
    passed. No parameter-sized dummy tensors are created.
    """
    state=Path(state_dir); out=Path(output_path); out.parent.mkdir(parents=True,exist_ok=True)
    persona_record=PersistentCognitiveStore(state/"cognitive-state.json").get("bootstrap-persona:adusc:v2")
    persona_payload=persona_record.payload if persona_record is not None else {}
    trial=persona_payload.get("successful_deployment_trial")
    if isinstance(trial,bool) or not isinstance(trial,int) or trial<1:
        trial=None
    deployment_name=("ADUSC-"+str(trial)+"-350M") if trial is not None else "ADUSC-PENDING-TRIAL-350M"
    plan=_read_plan(plan_path)
    report_path=state/"latest-training-report.json"
    report=json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    session_path=state/"training-session.json"
    session_complete=False
    if session_path.exists():
        envelope=json.loads(session_path.read_text(encoding="utf-8"))
        payload=envelope.get("payload",{})
        session_complete=(payload.get("next_episode")==payload.get("total_episodes")
                          and not payload.get("invalid") and not payload.get("deferred")
                          and not payload.get("not_learned"))
    lifecycle_path=state/"full-training-lifecycle.json"
    lifecycle=json.loads(lifecycle_path.read_text(encoding="utf-8")) if lifecycle_path.exists() else {}
    training_lifecycle_complete=lifecycle.get("lifecycle_status")=="qualified_complete"
    regression_path=state/"latest-regression-report.json"
    regression=json.loads(regression_path.read_text(encoding="utf-8")) if regression_path.exists() else {}
    gate_path=state/"gate-qualification.json"
    gates=json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.exists() else {}
    runtime_root=Path(runtime_source_dir) if runtime_source_dir else Path(__file__).resolve().parent
    source_files=[runtime_root/"phone_training.py"]
    source_files.extend(sorted((runtime_root/"gaifia").glob("*.py")))
    source_files.extend(sorted((runtime_root/"tests").glob("*.py")))
    hashes={}
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in ("cognitive-state.json","cognitive-state.json.journal","training-session.json","training-metrics.jsonl","full-training-lifecycle.json","training-notifications.jsonl","dataset-training-rejections.jsonl","inquiry-queue.jsonl",
                     "latest-training-report.json","latest-external-training-report.json",
                     "latest-regression-report.json","gate-qualification.json","catalogue.json",
                     "dacs-cursors.json","developmental-curriculum-g35-g53.json"):
            p=state/name
            if p.exists(): z.write(p,"cognitive-state/"+name)
        external_root=state/"external-sessions"
        external_session_count=0
        if external_root.exists():
            for p in sorted(external_root.rglob("*")):
                if p.is_file():
                    z.write(p,"external-sessions/"+p.relative_to(external_root).as_posix())
                    external_session_count+=1
        checkpoint_root=state/"checkpoints"
        checkpoint_file_count=0
        if checkpoint_root.exists():
            for p in sorted(checkpoint_root.rglob("*")):
                if p.is_file():
                    z.write(p,"recovery-checkpoints/"+p.relative_to(checkpoint_root).as_posix())
                    checkpoint_file_count+=1
        dataset_root=state/"datasets"
        dataset_file_count=0
        if dataset_root.exists():
            for p in sorted(dataset_root.rglob("*")):
                if p.is_file():
                    z.write(p,"datasets/"+p.relative_to(dataset_root).as_posix())
                    dataset_file_count+=1
        metadata_cache_root=state/"hf-metadata-cache"
        metadata_cache_file_count=0
        if metadata_cache_root.exists():
            for p in sorted(metadata_cache_root.rglob("*")):
                if p.is_file():
                    z.write(p,"huggingface-metadata-cache/"+p.relative_to(metadata_cache_root).as_posix())
                    metadata_cache_file_count+=1
        z.write(plan_path,"curriculum/phone_full_training.json")
        for source in source_files:
            if source.is_file():
                rel=source.relative_to(runtime_root).as_posix()
                raw=source.read_bytes()
                hashes[rel]=hashlib.sha256(raw).hexdigest()
                z.writestr("runtime/"+rel,raw)
        manifest={
            "schema":4,"project":"Gaifia","architecture_name":"ADUSC",
            "architecture_acronym_expansion":"Autonomous Developmental Unified Symbolic Cognition",
            "architecture_stack":persona_payload.get("architecture_stack",[]),
            "created_by":"LuminaLabs founder","successful_deployment_trial":trial,
            "display_name_template":"ADUSC-{successful_deployment_trial}-350M",
            "deployment_name":deployment_name,
            "parameter_designation":"350M CCU",
            "capacity_equivalent":persona_payload.get("capacity_equivalent",{"value":350000000,"unit":"CCU","is_neural_parameter_count":False}),
            "bootstrap_prompt_sha256":persona_payload.get("source_prompt_sha256"),
            "bootstrap_prompt_tokenization":persona_payload.get("tokenization_status","not_installed"),
            "format":"gaifia-cognitive-package",
            "package_extension":".gaifia","learned_parameters":"validated symbolic cognitive state, concepts, procedures, representations and indexes",
            "neural_weight_tensors":"not_applicable_to_the_selected_symbolic_architecture",
            "nominal_parameter_target":350000000,
            "parameter_count_is_intelligence_metric":False,
            "neural_parameter_tensor_allocated":False,
            "architecture":"resource-bounded developmental symbolic cognitive system",
            "training_location":"android_local_device_only",
            "core_curriculum_session_complete":session_complete,
            "training_lifecycle_complete":training_lifecycle_complete,
            "external_session_files_included":external_session_count,
            "dataset_files_included":dataset_file_count,
            "huggingface_metadata_cache_files_included":metadata_cache_file_count,
            "huggingface_payloads_downloaded":False,
            "recovery_checkpoint_files_included":checkpoint_file_count,
            "latest_external_training_report_included":(state/"latest-external-training-report.json").exists(),
            "engine_regression_passed":regression.get("status")=="passed",
            "blueprint_gate_status":gates.get("gates",{}),
            "fully_qualified_final_ai":bool(training_lifecycle_complete and session_complete
                and regression.get("status")=="passed" and gates.get("all_gates_passed") is True),
            "runtime_source_included":True,
            "runtime_source_sha256":hashes,
            "curriculum_session_id":plan["session_id"],
            "episodes_in_manifest":len(plan.get("episodes",[])),
            "warning":"A checkpoint is not a claim of general intelligence. Final qualification requires every G0-G6 and G35-G53 acceptance gate, held-out evaluations, and complete implementation evidence to pass."
        }
        z.writestr("package-manifest.json",json.dumps(manifest,sort_keys=True,indent=2))
    return json.dumps({"path":str(out),"deployment_name":deployment_name,"successful_deployment_trial":trial,"session_complete":session_complete,
        "training_lifecycle_complete":training_lifecycle_complete,
        "runtime_files_included":len(hashes),"final_qualification":manifest["fully_qualified_final_ai"],
        "package_type":"fully_qualified_final_ai" if manifest["fully_qualified_final_ai"] else "portable_checkpoint"},sort_keys=True)

@_serialized
def save_recovery_checkpoint(state_dir,keep=5):
    """Create an atomic, hash-manifested recovery archive of durable learning state."""
    import tempfile
    state=Path(state_dir); root=state/'checkpoints'; root.mkdir(parents=True,exist_ok=True)
    selected=[]
    for name in ('cognitive-state.json','training-session.json','training-metrics.jsonl','catalogue.json',
                 'full-training-lifecycle.json','latest-training-report.json','latest-external-training-report.json',
                 'gate-qualification.json','latest-regression-report.json','training-notifications.jsonl'):
        item=state/name
        if item.is_file(): selected.append(item)
    for folder in ('external-sessions','datasets'):
        base=state/folder
        if base.exists(): selected.extend(x for x in base.rglob('*') if x.is_file())
    if not selected: return json.dumps({'status':'empty','checkpoint_count':0})
    checkpoint_id=str(time.time_ns())
    target=root/('checkpoint-'+checkpoint_id+'.zip')
    fd,tmp=tempfile.mkstemp(prefix='.checkpoint-',suffix='.tmp',dir=str(root)); os.close(fd)
    manifest={}
    try:
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as archive:
            for item in sorted(selected):
                rel=item.relative_to(state).as_posix(); raw=item.read_bytes()
                manifest[rel]=hashlib.sha256(raw).hexdigest()
                archive.writestr(rel,raw)
            archive.writestr('checkpoint-manifest.json',json.dumps({'schema':1,'checkpoint_id':checkpoint_id,'files':manifest},sort_keys=True))
        os.replace(tmp,target)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    _write_json(root/'latest-checkpoint.json',{'checkpoint_id':checkpoint_id,'filename':target.name,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'file_count':len(manifest)})
    archives=sorted(root.glob('checkpoint-*.zip'),key=lambda x:x.stat().st_mtime,reverse=True)
    for old in archives[max(1,int(keep)):]: old.unlink(missing_ok=True)
    return json.dumps({'status':'saved','checkpoint_id':checkpoint_id,'file_count':len(manifest),'bytes':target.stat().st_size,'path':str(target)},sort_keys=True)

@_serialized
def recover_latest_checkpoint(state_dir):
    """Restore the newest verified checkpoint only when primary state is missing/corrupt."""
    import tempfile
    state=Path(state_dir); root=state/'checkpoints'; pointer=root/'latest-checkpoint.json'
    if not pointer.is_file(): return json.dumps({'status':'no_checkpoint','restored':False})
    info=json.loads(pointer.read_text(encoding='utf-8')); archive_path=root/info['filename']
    raw=archive_path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=info.get('sha256'): raise ValueError('latest recovery archive hash mismatch')
    with zipfile.ZipFile(archive_path,'r') as archive:
        manifest=json.loads(archive.read('checkpoint-manifest.json').decode('utf-8'))
        files=manifest.get('files',{})
        needs_restore=False
        for rel,digest in files.items():
            if rel not in ('cognitive-state.json','training-session.json'): continue
            target=state/rel
            try:
                if not target.is_file(): valid=False
                elif rel=='cognitive-state.json':
                    PersistentCognitiveStore(target).records(); valid=True
                elif rel=='training-session.json':
                    envelope=json.loads(target.read_text(encoding='utf-8')); payload=envelope.get('payload',{})
                    valid=stable_digest(payload)==envelope.get('digest')
                else:
                    json.loads(target.read_text(encoding='utf-8')); valid=True
            except Exception: valid=False
            if not valid: needs_restore=True
        if not needs_restore: return json.dumps({'status':'current_state_valid','restored':False,'checkpoint_id':info['checkpoint_id']},sort_keys=True)
        for rel,digest in files.items():
            if rel.startswith('/') or '..' in Path(rel).parts: raise ValueError('unsafe checkpoint member path')
            payload=archive.read(rel)
            if hashlib.sha256(payload).hexdigest()!=digest: raise ValueError('checkpoint member digest mismatch: '+rel)
            target=(state/rel).resolve()
            if state.resolve() not in target.parents: raise ValueError('checkpoint member escapes state directory')
            target.parent.mkdir(parents=True,exist_ok=True)
            fd,tmp=tempfile.mkstemp(prefix='.restore-',dir=str(target.parent))
            try:
                with os.fdopen(fd,'wb') as stream: stream.write(payload);stream.flush();os.fsync(stream.fileno())
                os.replace(tmp,target)
            finally:
                if os.path.exists(tmp): os.unlink(tmp)
    return json.dumps({'status':'restored','restored':True,'checkpoint_id':info['checkpoint_id']},sort_keys=True)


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
    """Qualify G0-G6 and G35-G53 with executable stage tests and runtime evidence."""
    import pytest
    root=(Path(runtime_source_dir) if runtime_source_dir else Path(__file__).resolve().parent)/"tests"
    groups={
        "G0":["test_g0_substrate.py","test_g15_persistent_store.py"],
        "G1":["test_g1_reasoning.py","test_g2_incremental.py","test_g3_induction.py"],
        "G2":["test_g15_persistent_store.py","test_g16_procedure_memory.py","test_g37_cognitive_controller.py","test_cognitive_workspace.py"],
        "G3":["test_g24_learning_cycle.py","test_g25_curriculum.py","test_g26_learning_cohort.py","test_g27_training_session.py","test_g30_multi_domain_session.py","test_g31_relational_learning.py","test_g32_branching_learning.py","test_g33_stream_intake.py","test_phone_training.py"],
        "G4":["test_language_frontend.py","test_language_learning.py","test_phone_training.py"],
        "G5":["test_trace_induction.py","test_g17_procedure_lifecycle.py","test_g24_learning_cycle.py","test_g29_nary_learning_cycle.py","test_g31_relational_learning.py","test_g32_branching_learning.py"],
        "G6":["test_g13_active_inquiry.py","test_g18_robust_inquiry.py","test_g19_multiworld_inquiry.py","test_g20_adversarial_inquiry.py","test_g21_source_reliability.py","test_g22_source_drift.py","test_g23_deceptive_sources.py","test_dacs.py","test_specialist_workers.py","test_phone_autonomous.py","test_representation_learning.py","test_representation_construction.py","test_representation_evaluation.py","test_adaptive_planning.py","test_analogical_transfer.py"],
        "G35":["test_g35_operation_runtime.py","test_developmental_curriculum.py"],
        "G36":["test_g36_operation_catalog.py"],
        "G37":["test_g37_cognitive_controller.py"],
        "G38":["test_cognitive_workspace.py"],
        "G39":["test_memory_consolidation.py"],
        "G40":["test_adaptive_planning.py"],
        "G41":["test_concept_discovery.py"],
        "G42":["test_concept_alignment.py"],
        "G43":["test_analogical_transfer.py"],
        "G44":["test_compositional_concepts.py"],
        "G45":["test_representation_construction.py"],
        "G46":["test_representation_evaluation.py"],
        "G47":["test_experience_representation.py"],
        "G48":["test_temporal_motifs.py"],
        "G49":["test_temporal_role_patterns.py"],
        "G50":["test_event_structure_discovery.py"],
        "G51":["test_nonlocal_event_dependencies.py"],
        "G52":["test_competing_explanations.py"],
        "G53":["test_intervention_sensitivity.py"],
    }
    reasons={
        "G4":"Qualified only for the blueprint's limited compositional-English slice with explicit abstention; this is not unrestricted natural-language understanding.",
        "G5":"Qualified for allowlisted, validated trace-to-procedure learning with held-out replay and rollback; arbitrary code is never executed.",
        "G6":"Qualified for bounded A1 inquiry proposals, representation development, DACS residency and coordinator-mediated commits; no unrestricted autonomy is implied."
    }
    stage_path=Path(state_dir)/"developmental-curriculum-g35-g53.json"
    stage_report=json.loads(stage_path.read_text(encoding="utf-8")) if stage_path.is_file() else {}
    gates={}
    for gate,files in groups.items():
        missing=[name for name in files if not (root/name).is_file()]
        if missing:
            code=2; detail="missing acceptance tests: "+", ".join(missing)
        else:
            code=int(pytest.main(["-q","--disable-warnings","--maxfail=1"]+[str(root/name) for name in files]))
            detail="stage test subset passed" if code==0 else "stage test subset failed"
        if gate in {"G4","G5","G6"}:
            complete=True
        elif gate.startswith("G") and gate[1:].isdigit() and int(gate)>=35:
            complete=(stage_report.get("stages",{}).get(gate,{}).get("status")=="passed")
        else:
            complete=True
        passed=(code==0 and complete)
        gates[gate]={"tests":files,"test_exit_code":code,"tests_passed":code==0,
            "scope_complete":complete,"status":"passed" if passed else
            ("partial" if code==0 else "failed"),
            "reason":detail if code!=0 else reasons.get(gate,
                ("developmental stage activity and held-out evidence passed" if complete
                 else "stage execution or full-scope evidence is incomplete"))}
    result={"schema":2,"execution":"on_device_only","target_stages":["G0-G6","G35-G53"],
        "gates":gates,"all_gates_passed":all(x["status"]=="passed" for x in gates.values()),
        "nominal_parameter_target":350000000,"parameter_count_is_intelligence_metric":False}
    _write_json(Path(state_dir)/"gate-qualification.json",result)
    return json.dumps(result,sort_keys=True)

def list_staged_datasets(state_dir):
    manager=DemandActivatedSubsystems(Path(state_dir),warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    rows=[]
    for item in sorted(manager.catalogue.values(),key=lambda x:x.resource_id):
        if not item.resource_id.startswith('staged:'): continue
        meta_path=(Path(state_dir)/item.relative_path).with_suffix('.metadata.json')
        metadata={}
        if meta_path.is_file():
            try: metadata=json.loads(meta_path.read_text(encoding='utf-8'))
            except (OSError,ValueError): metadata={'metadata_status':'invalid'}
        rows.append({'resource_id':item.resource_id,'dataset_id':metadata.get('dataset_id'),
            'revision':item.version,'bytes':item.byte_size,'sha256':item.sha256,
            'accepted_records':metadata.get('accepted_records'),'status':metadata.get('status','unknown'),
            'license':metadata.get('license'),'relative_path':item.relative_path})
    return json.dumps({'count':len(rows),'datasets':rows,'execution':'local_only'},sort_keys=True)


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

@_serialized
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
        "dataset_id":dataset_id,"revision":metadata.version,"license":metadata.license_id,
        "source_url":metadata.source_url,"origin":str(details.get("origin","huggingface_dataset")),"source_sha256":fingerprint,
        "normalized_sha256":normalized_fingerprint,"accepted_records":len(intake.experiences),
        "normalization_rejected":normalization_rejected,"g33_rejected":len(intake.rejected),
        "status":"eligible_staged_not_learned"})
    (state/"full-training-lifecycle.json").unlink(missing_ok=True)
    return json.dumps({"status":"eligible_staged_not_learned","dataset_id":dataset_id,
        "accepted_records":len(intake.experiences),"normalization_rejected":normalization_rejected,
        "g33_rejected":len(intake.rejected),"bytes":intake.bytes_read,
        "staged_resource_id":staged_id,"dacs":dacs.stats(),
        "message":"Normalized and validated experiences are staged only. They have not yet been consumed by a domain learner."},sort_keys=True)


@_serialized
def add_user_dataset(file_path,state_dir,dataset_name,domain,creator,license_id,license_url,
                     quality_score,provenance_note,human_review_confirmed,source_format='text'):
    """Stream a user-selected local text/JSONL/CSV/TSV file into the staging intake."""
    import csv
    source=Path(file_path)
    if not source.is_file(): raise ValueError('selected dataset file does not exist')
    if source.stat().st_size>50*1024*1024: raise ValueError('user dataset exceeds 50 MiB limit')
    if source.stat().st_size==0: raise ValueError('dataset is empty')
    safe=''.join(c.lower() if c.isalnum() else '-' for c in dataset_name.strip())[:48].strip('-')
    if not safe: raise ValueError('dataset name must contain letters or numbers')
    if source_format not in ('text','jsonl','csv','tsv'):
        raise ValueError('supported local formats are text, JSONL, CSV and TSV')
    import_key=str(time.time_ns())
    dataset_id='user/'+safe+'-'+import_key
    target_dir=Path(state_dir)/'datasets'/'downloaded'
    target_dir.mkdir(parents=True,exist_ok=True)
    target=target_dir/(safe+'-'+import_key+'.jsonl')
    temporary=target.with_suffix(target.suffix+'.part')
    count=0
    total_bytes=0

    def write_row(stream,value,already_json=False):
        nonlocal count,total_bytes
        if already_json:
            encoded=(value+'\n').encode('utf-8')
        else:
            encoded=(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode('utf-8')
        if len(encoded)>1_000_000:
            raise ValueError('a dataset record exceeds the 1 MiB per-record limit')
        total_bytes+=len(encoded)
        if total_bytes>50*1024*1024:
            raise ValueError('normalized user dataset exceeds 50 MiB')
        stream.write(encoded.decode('utf-8'))
        count+=1
        if count>100_000:
            raise ValueError('user dataset exceeds the 100,000-record intake limit')

    try:
        with source.open('r',encoding='utf-8-sig',newline='') as input_stream, temporary.open('w',encoding='utf-8',newline='') as output_stream:
            if source_format=='jsonl':
                for index,line in enumerate(input_stream,1):
                    row=line.rstrip('\r\n')
                    if not row.strip(): continue
                    try: json.loads(row)
                    except json.JSONDecodeError as exc:
                        raise ValueError('selected JSONL contains an invalid JSON line '+str(index)) from exc
                    write_row(output_stream,row,already_json=True)
            elif source_format in ('csv','tsv'):
                reader=csv.DictReader(input_stream,delimiter=',' if source_format=='csv' else '\t')
                if not reader.fieldnames or any(not str(name or '').strip() for name in reader.fieldnames):
                    raise ValueError('CSV/TSV dataset requires non-empty column headers')
                if len(set(reader.fieldnames))!=len(reader.fieldnames):
                    raise ValueError('CSV/TSV dataset contains duplicate column headers')
                for row in reader:
                    if None in row:
                        raise ValueError('CSV/TSV row has more values than its header')
                    if not any(str(value or '').strip() for value in row.values()): continue
                    write_row(output_stream,{str(key):value for key,value in row.items()})
            else:
                for line in input_stream:
                    row=line.rstrip('\r\n')
                    if row.strip():
                        write_row(output_stream,{'text':row})
            output_stream.flush()
            os.fsync(output_stream.fileno())
        if count==0: raise ValueError('dataset has no non-empty records')
        os.replace(temporary,target)
    except Exception:
        temporary.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        raise

    _write_json(target.with_name(target.name+'.metadata.json'),{
        'revision':'user-import-1','license':license_id.strip(),
        'filename':source.name,'origin':'user_supplied_local','source_format':source_format,
        'record_count':count,'normalized_bytes':total_bytes})
    source_url='https://local.invalid/user-provided/'+safe
    result=json.loads(review_and_stage_dataset(str(target),state_dir,dataset_id,domain,creator,license_url,
        quality_score,provenance_note,human_review_confirmed,source_url=source_url))
    if result.get('status')=='eligible_staged_not_learned':
        (Path(state_dir)/'full-training-lifecycle.json').unlink(missing_ok=True)
    return json.dumps(result,sort_keys=True)

@_serialized
def train_staged_dataset(state_dir,dataset_id,local_filename,max_episodes=1):
    """Train only through registered, typed adapters over DACS-verified staged data.

    Supported source rows include plain-text lexical corpora, annotated language
    constructions, safe allowlisted procedure traces, arithmetic/n-ary examples,
    relational episodes, typed proposition observations, static Python AST analysis,
    representation examples, temporal/event episodes and randomized intervention
    pairs. Imported code is never executed; unverified observations are not mastery.
    """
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
    arithmetic_groups={}
    nary_groups={}
    language_groups={}
    procedure_groups={}
    text_groups={}
    representation_groups={}
    proposition_groups={}
    programming_groups={}
    experience_episode_groups={}
    intervention_pair_groups={}
    relational_episodes=[]
    relational_task_ids=set()
    rejected=[]
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    for line_no,raw in enumerate(dacs.stream_lines(resource_id,max_bytes=50*1024*1024,
            max_records=5000,max_line_bytes=1_000_000),1):
        try:
            row=json.loads(raw.decode("utf-8"))
            content=row.get("content")
            if not isinstance(content,str): raise ValueError("content must be text")
            try:
                obj=json.loads(content)
            except (TypeError,ValueError):
                domain=str(row.get("domain","languages"))
                group_id=str(row.get("group_id",row["experience_id"]))
                exp=Experience(str(row["experience_id"]),dataset_id,domain,group_id,
                    content,str(row["content_fingerprint"]),row.get("source_locator"))
                task_id="plain-text-corpus:"+domain
                text_groups.setdefault(task_id,[]).append((exp,{"text":content}))
                continue
            if not isinstance(obj,dict):
                if isinstance(obj,str):
                    domain=str(row.get("domain","languages"))
                    group_id=str(row.get("group_id",row["experience_id"]))
                    exp=Experience(str(row["experience_id"]),dataset_id,domain,group_id,
                        content,str(row["content_fingerprint"]),row.get("source_locator"))
                    task_id="plain-text-corpus:"+domain
                    text_groups.setdefault(task_id,[]).append((exp,{"text":obj}))
                    continue
                raise ValueError("structured learning row must be a JSON object")
            task_type=str(obj.get("task_type",""))
            row_domain=str(row.get("domain","languages"))
            default_task=("plain-text-corpus:"+row_domain
                if task_type in ("","plain_text","plain_text_corpus") and isinstance(obj.get("text"),str)
                else str(row.get("experience_id","")))
            task_id=str(obj.get("task_id",default_task)).strip()
            if not task_id: raise ValueError("task_id is required")
            group_id=str(row.get("group_id",row["experience_id"]))
            exp=Experience(str(row["experience_id"]),dataset_id,row_domain,
                group_id,content,str(row["content_fingerprint"]),row.get("source_locator"))
            if task_type in ("","plain_text","plain_text_corpus") and isinstance(obj.get("text"),str):
                text_groups.setdefault(task_id,[]).append((exp,{"text":obj["text"]}))
            elif task_type=="arithmetic":
                if not {"x","y","output"}.issubset(obj): raise ValueError("arithmetic row needs x, y and output")
                arithmetic_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type=="nary_integer_expression":
                if not isinstance(obj.get("inputs"),list) or "output" not in obj:
                    raise ValueError("n-ary row needs inputs[] and output")
                nary_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type=="language_construction":
                if not isinstance(obj.get("text"),str) or not isinstance(obj.get("spans"),dict):
                    raise ValueError("language_construction needs text and annotated spans")
                language_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type=="representation_examples":
                if not isinstance(obj.get("features"),dict) or type(obj.get("label")) is not bool or not obj.get("entity_id"):
                    raise ValueError("representation_examples needs entity_id, boolean label and features object")
                representation_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type=="python_source":
                source_text=obj.get("source",obj.get("code"))
                if not isinstance(source_text,str) or not source_text.strip():
                    raise ValueError("python_source needs source or code text")
                programming_groups.setdefault(task_id,[]).append((exp,source_text))
            elif task_type in ("proposition","knowledge_fact"):
                if not isinstance(obj.get("predicate"),str) or not obj.get("predicate").strip() or not isinstance(obj.get("arguments"),list):
                    raise ValueError("proposition needs a predicate and arguments[]")
                if type(obj.get("polarity",True)) is not bool:
                    raise ValueError("proposition polarity must be boolean")
                confidence=obj.get("confidence",0.5)
                if isinstance(confidence,bool) or not isinstance(confidence,(int,float)) or not 0.0<=float(confidence)<=1.0:
                    raise ValueError("proposition confidence must be between 0 and 1")
                for argument in obj["arguments"]:
                    if isinstance(argument,str):
                        if not argument.strip(): raise ValueError("proposition argument cannot be empty")
                    elif isinstance(argument,dict):
                        if not str(argument.get("name","")).strip() or str(argument.get("kind","constant"))!="constant" or not str(argument.get("type_name","entity")).strip():
                            raise ValueError("proposition arguments must be non-empty typed constants")
                    else:
                        raise ValueError("proposition arguments must be strings or typed constants")
                proposition_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type in ("experience_episode","event_episode"):
                if type(obj.get("label")) is not bool or not isinstance(obj.get("events"),list):
                    raise ValueError("experience_episode needs a boolean label and events[]")
                if obj.get("partition") not in ("training","validation","final_test"):
                    raise ValueError("experience_episode partition must be training, validation or final_test")
                experience_episode_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type=="intervention_pair":
                if obj.get("partition") not in ("training","validation","final_test"):
                    raise ValueError("intervention_pair partition must be training, validation or final_test")
                if not isinstance(obj.get("pair_id"),str) or not obj.get("pair_id").strip():
                    raise ValueError("intervention_pair requires pair_id")
                if not isinstance(obj.get("intervention_id"),str) or not obj.get("intervention_id").strip():
                    raise ValueError("intervention_pair requires intervention_id")
                if type(obj.get("randomized")) is not bool or not isinstance(obj.get("control"),dict) or not isinstance(obj.get("treated"),dict):
                    raise ValueError("intervention_pair requires randomized and control/treated objects")
                for arm in ("control","treated"):
                    if type(obj[arm].get("label")) is not bool or not isinstance(obj[arm].get("events"),list):
                        raise ValueError("each intervention arm requires a boolean label and events[]")
                intervention_pair_groups.setdefault(task_id,[]).append((exp,obj))
            elif task_type=="procedure_trace":
                if not isinstance(obj.get("input"),dict) or not isinstance(obj.get("steps"),list) or "expected_output" not in obj:
                    raise ValueError("procedure_trace needs input, steps and expected_output")
                if type(obj.get("negative",False)) is not bool: raise ValueError("negative must be boolean")
                procedure_groups.setdefault(task_id,[]).append((exp,obj))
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
                    provenance=Provenance(dataset_id,str(source_meta.get("origin","huggingface_dataset")),revision,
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

    proposition_observations=[]
    for task_id,items in sorted(proposition_groups.items()):
        for experience,obj in items:
            arguments=[]
            for value in obj["arguments"]:
                if isinstance(value,str):
                    arguments.append({"name":value,"kind":"constant",
                        "type_name":str(obj.get("argument_type","entity"))})
                elif isinstance(value,dict):
                    arguments.append({"name":str(value["name"]),
                        "kind":str(value.get("kind","constant")),
                        "type_name":str(value.get("type_name","entity"))})
                else:
                    raise ValueError("proposition arguments must be strings or typed term objects")
            atom=Atom(str(obj["predicate"]),tuple(_term(x) for x in arguments),
                str(obj.get("context",experience.domain or "default")))
            payload={"task_id":task_id,"domain":experience.domain,
                "predicate":atom.predicate,"arguments":[{"name":x.name,"kind":x.kind.value,
                    "type_name":x.type_name} for x in atom.arguments],
                "context":atom.context,"polarity":obj.get("polarity",True),
                "confidence":float(obj.get("confidence",0.5)),
                "belief_state":"OBSERVED","group_id":experience.group_id,
                "dataset_id":dataset_id}
            rid="proposition-observation:"+hashlib.sha256(
                (dataset_id+"|"+experience.experience_id).encode()).hexdigest()
            if store.get(rid) is None:
                store.add(CognitiveRecord(rid,"proposition_observation",payload,
                    Provenance(dataset_id,str(source_meta.get("origin","user_or_dataset_source")),
                        revision,str(experience.source_locator or experience.experience_id))))
            proposition_observations.append(rid)

    programming_observations=[]
    for task_id,items in sorted(programming_groups.items()):
        for experience,source_text in items:
            try:
                analysis=analyze_python_source(source_text)
                payload={"task_id":task_id,"domain":experience.domain,
                    "language":analysis.language,"source_sha256":analysis.source_sha256,
                    "node_count":analysis.node_count,"function_count":analysis.function_count,
                    "class_count":analysis.class_count,"call_count":analysis.call_count,
                    "loop_count":analysis.loop_count,"conditional_count":analysis.conditional_count,
                    "typed_relational_facts":list(analysis.facts),
                    "group_id":experience.group_id,"dataset_id":dataset_id,
                    "execution_performed":False,"status":"provisional_static_analysis"}
                rid="program-structure:"+analysis.source_sha256
                if store.get(rid) is None:
                    store.add(CognitiveRecord(rid,"program_structure_observation",payload,
                        Provenance(dataset_id,str(source_meta.get("origin","user_or_dataset_source")),
                            revision,str(experience.source_locator or experience.experience_id))))
                programming_observations.append(rid)
            except Exception as exc:
                rejected.append(task_id+":python_source_rejected:"+type(exc).__name__+":"+str(exc))

    event_observations=[]
    for task_id,items in sorted(experience_episode_groups.items()):
        from gaifia.experience_representation import ExperienceEpisode,ExperienceEvent
        seen_episode_ids=set()
        partition_labels={"training":set(),"validation":set(),"final_test":set()}
        staged_rows=[]
        for experience,obj in items:
            episode_id=str(obj.get("episode_id",experience.experience_id))
            if episode_id in seen_episode_ids:
                rejected.append(task_id+":duplicate_experience_episode:"+episode_id)
                continue
            seen_episode_ids.add(episode_id)
            events=[]
            try:
                for index,event in enumerate(obj["events"]):
                    if not isinstance(event,dict): raise ValueError("event must be an object")
                    occurred_at=event.get("occurred_at",index)
                    if isinstance(occurred_at,bool) or not isinstance(occurred_at,(int,float)):
                        raise ValueError("event occurred_at must be numeric")
                    events.append(ExperienceEvent(str(event.get("event_id",episode_id+":e"+str(index))),
                        float(occurred_at),str(event["actor"]),str(event["action"])))
                episode=ExperienceEpisode(episode_id,obj["label"],tuple(events))
                partition=str(obj["partition"])
                partition_labels[partition].add(episode.label)
                staged_rows.append((experience,obj,episode))
            except Exception as exc:
                rejected.append(task_id+":experience_episode_rejected:"+type(exc).__name__+":"+str(exc))
        for experience,obj,episode in staged_rows:
            payload={"task_id":task_id,"episode_id":episode.episode_id,
                "partition":str(obj["partition"]),"label":episode.label,
                "events":[{"event_id":event.event_id,"occurred_at":event.occurred_at,
                    "actor":event.actor,"action":event.action} for event in episode.events],
                "domain":experience.domain,"group_id":experience.group_id,
                "dataset_id":dataset_id,"status":"validated_event_observation"}
            rid="experience-episode:"+hashlib.sha256(
                (dataset_id+"|"+task_id+"|"+episode.episode_id).encode()).hexdigest()
            if store.get(rid) is None:
                store.add(CognitiveRecord(rid,"experience_episode",payload,
                    Provenance(dataset_id,str(source_meta.get("origin","user_or_dataset_source")),
                        revision,str(experience.source_locator or experience.experience_id))))
            event_observations.append(rid)
        if not all(partition_labels[name] for name in ("training","validation","final_test")):
            rejected.append(task_id+":experience_episode_requires_training_validation_and_final_test_partitions")
        elif any(len(partition_labels[name])<2 for name in ("training","validation","final_test")):
            rejected.append(task_id+":each_experience_partition_requires_positive_and_negative_labels")

    intervention_pair_observations=[]
    for task_id,items in sorted(intervention_pair_groups.items()):
        from gaifia.experience_representation import ExperienceEpisode,ExperienceEvent
        from gaifia.intervention_sensitivity import InterventionPair
        seen_pairs=set()
        for experience,obj in items:
            pair_id=str(obj["pair_id"])
            if pair_id in seen_pairs:
                rejected.append(task_id+":duplicate_intervention_pair:"+pair_id)
                continue
            seen_pairs.add(pair_id)
            try:
                arms={}
                for arm in ("control","treated"):
                    events=[]
                    for index,event in enumerate(obj[arm]["events"]):
                        if not isinstance(event,dict): raise ValueError("intervention event must be an object")
                        occurred_at=event.get("occurred_at",index)
                        if (isinstance(occurred_at,bool) or not isinstance(occurred_at,(int,float))
                                or int(occurred_at)!=occurred_at):
                            raise ValueError("intervention event occurred_at must be an integer timestamp")
                        events.append(ExperienceEvent(str(event.get("event_id",pair_id+":"+arm+":"+str(index))),
                            int(occurred_at),str(event["actor"]),str(event["action"])))
                    arms[arm]=ExperienceEpisode(pair_id+":"+arm,obj[arm]["label"],tuple(events))
                pair=InterventionPair(pair_id,str(obj["intervention_id"]),arms["control"],
                    arms["treated"],obj["randomized"])
                payload={"task_id":task_id,"pair_id":pair.pair_id,
                    "intervention_id":pair.intervention_id,"partition":str(obj["partition"]),
                    "randomized":pair.randomized,
                    "control":{"episode_id":pair.control.episode_id,"label":pair.control.label,
                        "events":[{"event_id":e.event_id,"occurred_at":e.occurred_at,
                            "actor":e.actor,"action":e.action} for e in pair.control.events]},
                    "treated":{"episode_id":pair.treated.episode_id,"label":pair.treated.label,
                        "events":[{"event_id":e.event_id,"occurred_at":e.occurred_at,
                            "actor":e.actor,"action":e.action} for e in pair.treated.events]},
                    "domain":experience.domain,"dataset_id":dataset_id}
                rid="intervention-pair:"+hashlib.sha256(
                    (dataset_id+"|"+task_id+"|"+pair_id).encode()).hexdigest()
                if store.get(rid) is None:
                    store.add(CognitiveRecord(rid,"intervention_pair_observation",payload,
                        Provenance(dataset_id,str(source_meta.get("origin","user_or_dataset_source")),
                            revision,str(experience.source_locator or experience.experience_id))))
                intervention_pair_observations.append(rid)
            except Exception as exc:
                rejected.append(task_id+":intervention_pair_rejected:"+type(exc).__name__+":"+str(exc))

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
            Provenance(dataset_id,str(source_meta.get("origin","huggingface_dataset")),revision,"task:"+task_id),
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
            Provenance(dataset_id,str(source_meta.get("origin","huggingface_dataset")),revision,"task:"+task_id),
            max_operators=2))

    language_learned=[]
    language_not_learned=[]
    language_reports=[]
    for task_id,items in sorted(language_groups.items()):
        examples=[]
        for experience,obj in items:
            examples.append({"experience_id":experience.experience_id,"group_id":experience.group_id,
                "text":obj["text"],"spans":obj["spans"],"speech_act":obj.get("speech_act","statement"),
                "polarity":obj.get("polarity",True),"source_locator":experience.source_locator})
        result=learn_language_construction(task_id,examples,store,
            Provenance(dataset_id,str(source_meta.get("origin","huggingface_dataset")),revision,"task:"+task_id))
        language_reports.append({"task_id":task_id,"status":result.status,"reason":result.reason,
            "training_examples":list(result.training_examples),"validation_examples":list(result.validation_examples)})
        if result.status=="learned": language_learned.append(task_id)
        else: language_not_learned.append(task_id)
    procedure_learned=[]
    procedure_not_learned=[]
    procedure_reports=[]
    for task_id,items in sorted(procedure_groups.items()):
        examples=[]
        for experience,obj in items:
            examples.append({"experience_id":experience.experience_id,"group_id":experience.group_id,
                "input":obj["input"],"steps":obj["steps"],"expected_output":obj["expected_output"],
                "negative":obj.get("negative",False),"source_locator":experience.source_locator})
        result=learn_trace_procedure(task_id,examples,store,
            Provenance(dataset_id,str(source_meta.get("origin","huggingface_dataset")),revision,"task:"+task_id))
        procedure_reports.append({"task_id":task_id,**result})
        if result.get("status")=="learned": procedure_learned.append(task_id)
        else: procedure_not_learned.append(task_id)
    lexical_learned=[]
    lexical_not_learned=[]
    lexical_reports=[]
    for task_id,items in sorted(text_groups.items()):
        examples=[{"experience_id":experience.experience_id,"group_id":experience.group_id,
            "text":obj["text"],"source_locator":experience.source_locator} for experience,obj in items]
        result=learn_lexical_corpus(task_id,examples,store,
            Provenance(dataset_id,str(source_meta.get("origin","huggingface_dataset")),revision,"task:"+task_id))
        lexical_reports.append({"task_id":task_id,**result})
        if result.get("status")=="learned": lexical_learned.append(task_id)
        else: lexical_not_learned.append(task_id)
    representation_learned=[]
    representation_not_learned=[]
    representation_reports=[]
    for task_id,items in sorted(representation_groups.items()):
        examples=[]
        for experience,obj in items:
            examples.append({"experience_id":experience.experience_id,"group_id":experience.group_id,
                "entity_id":obj["entity_id"],"label":obj["label"],"features":obj["features"],
                "source_locator":experience.source_locator})
        result=learn_representation(task_id,examples,store,
            Provenance(dataset_id,str(source_meta.get("origin","huggingface_dataset")),revision,"task:"+task_id))
        representation_reports.append({"task_id":task_id,**result})
        if result.get("status")=="learned": representation_learned.append(task_id)
        else: representation_not_learned.append(task_id)
    if not episodes and not language_learned and not procedure_learned and not lexical_learned and not representation_learned and not proposition_observations and not programming_observations and not event_observations and not intervention_pair_observations:
        return json.dumps({"status":"no_trainable_records","dataset_id":dataset_id,
            "rejected":rejected,"language_reports":language_reports,
            "supported_task_types":["arithmetic","nary_integer_expression","relational_chain",
                "relational_branching","language_construction","procedure_trace","plain_text_corpus",
                "representation_examples","proposition","knowledge_fact","python_source",
                "experience_episode","event_episode","intervention_pair"],
            "message":"No registered learner accepted these rows. They remain observations only."},sort_keys=True)
    session_id="dataset-"+hashlib.sha256((dataset_id+"|"+local_filename+"|"+revision).encode()).hexdigest()[:24]
    journal=state/"external-sessions"/(session_id+".json")
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    budget=ResourceBudget(max_steps=100_000_000,max_depth=128,max_candidates=2_000_000,
        max_records=100_000,max_wall_seconds=7200.0)
    if episodes:
        progress=run_training_session(store,journal,session_id,episodes,
            max_episodes=max_episodes,budget_per_episode=budget)
        complete=progress.complete
        next_episode=progress.next_episode+len(language_learned)+len(procedure_learned)+len(lexical_learned)+len(representation_learned)
        total_episodes=progress.total_episodes+len(language_groups)+len(procedure_groups)+len(text_groups)+len(representation_groups)
        completed=list(progress.completed)+language_learned+procedure_learned+lexical_learned+representation_learned
        learned=list(progress.learned)+language_learned+procedure_learned+lexical_learned+representation_learned
        not_learned=list(progress.not_learned)+language_not_learned+procedure_not_learned+lexical_not_learned+representation_not_learned
        deferred=list(progress.deferred); invalid=list(progress.invalid); paused=progress.paused
    else:
        complete=True; next_episode=len(language_learned)+len(procedure_learned)+len(lexical_learned)+len(representation_learned); total_episodes=len(language_groups)+len(procedure_groups)+len(text_groups)+len(representation_groups)+len(proposition_groups)+len(programming_groups)+len(experience_episode_groups)+len(intervention_pair_groups)
        completed=list(language_learned)+list(procedure_learned)+list(lexical_learned)+list(representation_learned)
        learned=list(language_learned)+list(procedure_learned)+list(lexical_learned)+list(representation_learned)
        not_learned=list(language_not_learned)+list(procedure_not_learned)+list(lexical_not_learned)+list(representation_not_learned)
        deferred=[]; invalid=[]; paused=False
    if event_observations:
        not_learned.append("event_episode_observations_pending_G47_G53_dataset_transfer")
    if intervention_pair_observations:
        not_learned.append("intervention_pair_observations_pending_G53_randomized_sensitivity_validation")
    result={"status":"complete" if complete else "paused_or_in_progress",
        "session_id":session_id,"dataset_id":dataset_id,
        "episodes_total":total_episodes,"next_episode":next_episode,
        "completed":completed,"learned":learned,
        "not_learned":not_learned,"deferred":deferred,
        "invalid":invalid,"paused":paused,
        "cognitive_records":len(store.records()),"split_reports":split_reports,
        "language_constructions":language_reports,
        "induced_procedures":procedure_reports,
        "lexical_corpora":lexical_reports,
        "representations":representation_reports,
        "proposition_observations":len(proposition_observations),
        "programming_static_analyses":len(programming_observations),
        "experience_episode_observations":len(event_observations),
        "intervention_pair_observations":len(intervention_pair_observations),
        "provisional_observations_not_claimed_as_mastery":{
            "propositions":len(proposition_observations),
            "python_static_analyses":len(programming_observations)},
        "rejected":rejected,"execution":"on_device_only",
        "note":"Only registered adapters learn. Unrecognized source rows are rejected or retained as observations; they do not become competence."}
    _write_json(state/"latest-external-training-report.json",result)
    _append_jsonl(state/"training-metrics.jsonl",result)
    return json.dumps(result,sort_keys=True)

@_serialized
def consume_staged_dataset(state_dir,dataset_id,local_filename):
    """Run reviewed data through proposal-only specialists and one commit controller."""
    from gaifia.phone_autonomous import PhoneCognitiveCoordinator
    state=Path(state_dir)
    dacs=DemandActivatedSubsystems(state,warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    resource_id='staged:'+dataset_id+':'+local_filename
    stream=dacs.stream_lines(resource_id,max_bytes=50*1024*1024,max_records=5000,max_line_bytes=1_000_000)
    source_meta=None
    for meta_path in (state/'datasets'/'staged').glob('*.metadata.json'):
        try:
            candidate=json.loads(meta_path.read_text(encoding='utf-8'))
            if candidate.get('dataset_id')==dataset_id: source_meta=candidate; break
        except (OSError,ValueError): continue
    if source_meta is None: raise ValueError('staged dataset provenance metadata is missing')
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    controller=PhoneCognitiveCoordinator(store)
    budget=ResourceBudget(max_steps=2_000_000,max_depth=64,max_candidates=100_000,max_records=50_000,max_wall_seconds=120.0)
    added=abstained=invalid=0
    worker_counts={}
    for raw in stream:
        try:
            row=json.loads(raw.decode('utf-8'))
            content=row['content']; domain=row['domain']
            if not isinstance(content,str): raise ValueError('content must be text')
            interpretation_content=content
            try:
                structured=json.loads(content)
                if isinstance(structured,dict) and structured.get('task_type')=='language_construction':
                    interpretation_content=str(structured.get('text',''))
            except (TypeError,ValueError):
                pass
            result=controller.ingest(dataset_id=dataset_id,domain=domain,
                experience_id=str(row['experience_id']),content=interpretation_content,
                source_locator=str(row.get('source_locator') or row['experience_id']),
                revision=str(source_meta.get('revision','unknown')),
                source_kind=str(source_meta.get('origin','huggingface_dataset')),budget=budget)
            added+=len(result.get('accepted_record_ids',[]))
            worker_counts[str(result.get('worker_count',0))]=worker_counts.get(str(result.get('worker_count',0)),0)+1
            if not result.get('accepted_record_ids'): abstained+=1
        except Exception: invalid+=1
    return json.dumps({'status':'provisional_observations_acquired','dataset_id':dataset_id,
        'added_or_replayed':added,'abstained':abstained,'invalid':invalid,
        'cognitive_record_count':len(store.records()),'worker_task_counts':worker_counts,
        'shared_budget':{'steps':budget.steps_used,'candidates':budget.candidates_used,'records':budget.records_used},
        'controller':'PhoneCognitiveCoordinator','worker_mutations_allowed':False,
        'warning':'Proposals were checked and committed as observations only. They are not validated beliefs, concepts, procedures or demonstrated competence.'},sort_keys=True)

