import hashlib, json
from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
from phone_training_adapters import train_auxiliary_dataset_adapters
from gaifia.g25_curriculum import fingerprint_text

def _stage(tmp_path, rows):
    state=tmp_path/"state"; staged=state/"datasets"/"staged"; staged.mkdir(parents=True)
    filename="aux.jsonl"; raw=b"".join((json.dumps(x,sort_keys=True,separators=(",",":"))+"\n").encode() for x in rows)
    (staged/filename).write_bytes(raw)
    (staged/"aux.metadata.json").write_text(json.dumps({"dataset_id":"test/aux","revision":"rev-1"}))
    dacs=DemandActivatedSubsystems(state)
    dacs.register(ResourceDescriptor("staged:test/aux:"+filename,"datasets/staged/"+filename,
        "rev-1",hashlib.sha256(raw).hexdigest(),len(raw),"application/jsonl","mixed"))
    return state,filename

def _row(i, obj, domain):
    content=json.dumps(obj,sort_keys=True)
    return {"experience_id":f"e{i}","dataset_id":"test/aux","domain":domain,
        "group_id":f"g{i}","content":content,
        "content_fingerprint":fingerprint_text(content),
        "source_locator":f"aux.jsonl#{i}"}

def test_language_rows_are_consumed_and_promoted_only_after_heldout_parser_check(tmp_path):
    utterances=["cats are animals","dogs are animals","birds are animals","fish are animals"]
    rows=[]
    for i,utterance in enumerate(utterances,1):
        rows.append(_row(i,{"task_type":"language_construction","task_id":"simple-relations",
            "utterance":utterance,"construction":"relational-proposition","speech_act":"statement",
            "task_family":"learn","subject":utterance.split()[0],"relation":"are",
            "object":" ".join(utterance.split()[2:]),"polarity":True,
            "question_kind":None,"target":None,"action":None},"language"))
    state,name=_stage(tmp_path,rows)
    result=train_auxiliary_dataset_adapters(state,"test/aux",name)
    assert result["validated_tasks"]==1
    assert result["adapter_reports"][0]["status"]=="validated"

def test_bad_program_structure_labels_do_not_promote(tmp_path):
    rows=[]
    for i in range(1,9):
        rows.append(_row(i,{"task_type":"python_structure","task_id":"function-count",
            "source":f"def f{i}():\n    return {i}\n",
            "expected":{"node_count":1,"function_count":99,"class_count":0,
                "call_count":0,"loop_count":0,"conditional_count":0}},"programming"))
    state,name=_stage(tmp_path,rows)
    result=train_auxiliary_dataset_adapters(state,"test/aux",name)
    assert result["validated_tasks"]==0
    assert result["adapter_reports"][0]["status"]=="held_out_mismatch"


def test_language_adapter_learns_new_relation_from_training_and_reloads_it(tmp_path):
    from gaifia.core import RecordStatus
    from gaifia.language_frontend import load_language_lexicon, parse_controlled_utterance, ParseStatus
    from gaifia.persistent_store import PersistentCognitiveStore
    examples = [
        ("A scheduler orchestrates worker tasks", "A scheduler", "worker tasks"),
        ("A controller orchestrates cognitive workers", "A controller", "cognitive workers"),
        ("A planner orchestrates task execution", "A planner", "task execution"),
        ("A coordinator orchestrates agent actions", "A coordinator", "agent actions"),
    ]
    rows = []
    for i, (utterance, subject, obj) in enumerate(examples, 1):
        rows.append(_row(i, {
            "task_type": "language_construction", "task_id": "orchestration-relation",
            "utterance": utterance, "construction": "relational-proposition",
            "speech_act": "statement", "task_family": "learn",
            "subject": subject, "relation": "orchestrates", "object": obj,
            "polarity": True, "question_kind": None, "target": None, "action": None,
        }, "language"))
    state, name = _stage(tmp_path, rows)
    result = train_auxiliary_dataset_adapters(state, "test/aux", name)
    assert result["validated_tasks"] == 1
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    records = store.records(status=RecordStatus.ACTIVE)
    learned = load_language_lexicon(records)
    parsed = parse_controlled_utterance(
        "A conductor orchestrates delivery tasks.", lexicon=learned,
    )
    assert parsed.status is ParseStatus.PARSED
    assert parsed.meaning.relation == "orchestrates"
    assert any(record.kind == "learned_language_lexicon" for record in records)
