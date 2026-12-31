"""On-device Gaifia training bridge. All cognition executes inside Android."""
from __future__ import annotations
import json, os, time, hashlib, zipfile, platform, tracemalloc
from pathlib import Path
from gaifia.core import Provenance, ResourceBudget, Atom, Term, TermKind, CognitiveRecord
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
    return json.dumps({"engine":"Gaifia symbolic developmental runtime","python":platform.python_version(),
        "modules":["G0 trusted substrate","G1 typed reasoning","G2 incremental inference","G3 relational induction",
        "G14 arithmetic induction","G15 persistent state","G17 procedure lifecycle","G24 unified learning",
        "G27 resumable training","G28-G32 multi-domain adapters","G34-G37 intent/runtime/controller","G39 consolidation","DACS cold/warm/hot residency",
        "shared-budget sequential specialist workers"],
        "neural_weights":False,"external_llm_core":False,"training_location":"android_local_process"},sort_keys=True)

def advance_training(plan_path,state_dir,max_episodes=1):
    plan=_read_plan(plan_path); episodes=_episodes(plan)
    state=Path(state_dir); state.mkdir(parents=True,exist_ok=True)
    store=PersistentCognitiveStore(state/"cognitive-state.json")
    budget=ResourceBudget(max_steps=20000000,max_depth=128,max_candidates=500000,
                          max_records=100000,max_wall_seconds=120.0)
    cpu=time.process_time()
    if not tracemalloc.is_tracing(): tracemalloc.start()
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

def export_cognitive_package(state_dir,output_path,plan_path):
    state=Path(state_dir); out=Path(output_path); out.parent.mkdir(parents=True,exist_ok=True)
    names=["cognitive-state.json","training-session.json","training-metrics.jsonl","latest-training-report.json"]
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in names:
            p=state/name
            if p.exists(): z.write(p,"cognitive-state/"+name)
        z.write(plan_path,"curriculum/phone_full_training.json")
        z.writestr("package-manifest.json",json.dumps({"schema":1,"project":"Gaifia",
            "format":"portable-cognitive-state","includes_runtime":False,
            "note":"Runtime source is distributed separately in the Android application."},sort_keys=True,indent=2))
    return str(out)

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

def run_engine_regression():
    """Run the repository's executable cognitive regression suite on-device."""
    import pytest
    from pathlib import Path
    test_root = Path(__file__).resolve().parent / "tests"
    if not test_root.is_dir():
        return json.dumps({"status":"unavailable","reason":"bundled engine tests are missing"})
    started = time.monotonic()
    code = int(pytest.main(["-q","--disable-warnings","--maxfail=1",str(test_root)]))
    result = {"status":"passed" if code == 0 else "failed",
              "pytest_exit_code":code,"elapsed_seconds":round(time.monotonic()-started,3),
              "suite":"bundled Gaifia engine regression","execution":"on_device"}
    return json.dumps(result,sort_keys=True)

def dacs_status(state_dir):
    from gaifia.dacs import DemandActivatedSubsystems
    manager=DemandActivatedSubsystems(Path(state_dir)/"resources",
        warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
    return json.dumps(manager.stats(),sort_keys=True)

def inspect_training_plan(plan_path):
    plan=_read_plan(plan_path)
    return json.dumps({"session_id":plan["session_id"],"gates":plan.get("gates",[]),
        "phases":plan.get("phases",[]),"training_tracks":plan.get("training_tracks",[]),
        "executable_episode_count":len(plan.get("episodes",[])),
        "episode_domains":sorted(set(x["domain"] for x in plan.get("episodes",[])))},sort_keys=True)
