import hashlib, json
from pathlib import Path
from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
from phone_training import train_staged_dataset

def _stage_rows(tmp_path, dataset_id, rows):
    state=tmp_path/"state"
    staged=state/"datasets"/"staged"
    staged.mkdir(parents=True)
    filename="sample.jsonl"
    path=staged/filename
    raw=b"".join((json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode() for row in rows)
    path.write_bytes(raw)
    (staged/"sample.metadata.json").write_text(json.dumps({
        "dataset_id":dataset_id,"revision":"test-revision","status":"eligible_staged_not_learned"
    }))
    dacs=DemandActivatedSubsystems(state)
    dacs.register(ResourceDescriptor("staged:"+dataset_id+":"+filename,
        "datasets/staged/"+filename,"test-revision",hashlib.sha256(raw).hexdigest(),
        len(raw),"application/jsonl","mathematics"))
    return state,filename

def test_staged_arithmetic_examples_train_through_registered_local_adapter(tmp_path):
    dataset="local/test-arithmetic"
    rows=[]
    for i,(x,y) in enumerate([(2,3),(4,5),(7,2),(11,9)],1):
        task={"task_type":"arithmetic","task_id":"addition-v1","x":x,"y":y,"output":x+y}
        rows.append({"experience_id":f"e{i}","dataset_id":dataset,"domain":"mathematics",
            "group_id":f"source-group-{i}","content":json.dumps(task,sort_keys=True),
            "content_fingerprint":hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest(),
            "source_locator":f"sample.jsonl#L{i}"})
    state,filename=_stage_rows(tmp_path,dataset,rows)
    result=json.loads(train_staged_dataset(str(state),dataset,filename,1))
    assert result["status"] in {"complete","paused_or_in_progress"}
    assert result["episodes_total"]==1
    assert result["execution"]=="on_device_only"

def test_unregistered_dataset_rows_are_not_claimed_as_training(tmp_path):
    dataset="local/unregistered"
    row={"experience_id":"e1","dataset_id":dataset,"domain":"programming","group_id":"g1",
        "content":json.dumps({"task_type":"unknown_task","task_id":"t1"}),
        "content_fingerprint":"0"*64,"source_locator":"x#1"}
    state,filename=_stage_rows(tmp_path,dataset,[row])
    result=json.loads(train_staged_dataset(str(state),dataset,filename,1))
    assert result["status"]=="no_trainable_records"
    assert "no_registered_adapter_for_task_type" in result["rejected"][0]

def test_dacs_catalogue_inspection_is_metadata_only_and_does_not_load_payloads(tmp_path):
    from phone_training import inspect_dacs_catalogue
    state=tmp_path/"state"
    state.mkdir()
    payload=b'{"catalogue_test":"payload remains cold"}'
    (state/"resource.json").write_bytes(payload)
    manager=DemandActivatedSubsystems(state)
    manager.register(ResourceDescriptor("resource","resource.json","r1",
        hashlib.sha256(payload).hexdigest(),len(payload),"application/json","global",
        domain_tags=("mathematics",)))
    report=json.loads(inspect_dacs_catalogue(str(state)))
    assert report["metadata_only"] is True
    assert report["payloads_opened"] is False
    assert report["catalogue_count"]==1
    assert report["resources"][0]["resource_id"]=="resource"
    assert report["resources"][0]["domain_tags"]==["mathematics"]
    assert report["residency"]["warm_entries"]==0
    assert report["residency"]["hot_entries"]==0

def test_remote_curriculum_uses_only_group_disjoint_training_split(tmp_path):
    from unittest.mock import patch
    from pathlib import Path
    import phone_training
    from gaifia.remote_dataset_stream import RemoteStreamReport

    dataset="owner/reasoning"
    revision="a"*40
    rows=[]
    for index in range(12):
        task={"task_type":"arithmetic","task_id":"addition-v1",
              "x":index+1,"y":2,"output":index+3}
        rows.append({
            "experience_id":f"remote-{index}",
            "group_id":f"group-{index}",
            "content":json.dumps(task,sort_keys=True,separators=(",",":")),
            "safety_reviewed":True,
            "contains_personal_data":False,
            "source_locator":f"train/{index}",
        })
    def fake_stream(pin, **kwargs):
        for index,row in enumerate(rows[:kwargs["max_records"]]):
            yield row, RemoteStreamReport(
                pin.dataset_id,pin.revision,pin.config,pin.split,
                index+1,1,(index+1)*128,.001,False,index+1,
            )
    captured={}
    def fake_train(state_dir,dataset_id,revision,training_rows,max_episodes,**kwargs):
        captured["ids"]=[
            json.loads(line.decode("utf-8"))["experience_id"]
            for line in training_rows
        ]
        return json.dumps({"status":"complete","episodes_total":1})
    with patch("gaifia.remote_dataset_stream.inspect_huggingface_dataset",
               return_value={"revision":revision,"license_id":"CC0-1.0"}), \
         patch("gaifia.remote_dataset_stream.stream_huggingface_rows",
               side_effect=fake_stream), \
         patch.object(phone_training,"_train_dataset_rows",side_effect=fake_train):
        result=json.loads(phone_training.train_remote_curriculum(
            str(tmp_path/"state"),dataset,revision,"default","train",
            "mathematics","Gaifia reviewers","CC0-1.0",
            "https://spdx.org/licenses/CC0-1.0.html",.95,
            "Reviewed, pinned synthetic arithmetic rows.",True,
            max_records=12,
        ))
    report=result["remote_curriculum"]
    training=set(report["training_ids"])
    validation=set(report["validation_ids"])
    test=set(report["test_ids"])
    assert training and validation and test
    assert not (training & validation or training & test or validation & test)
    assert set(captured["ids"]) == training
    assert set(captured["ids"]).isdisjoint(validation | test)
    assert report["heldout_content_sent_to_learner"] is False
    assert report["persisted_corpus"] is False
    assert Path(report["split_manifest_path"]).exists()
    jsonl_files=list((tmp_path/"state").rglob("*.jsonl"))
    assert all(path.name=="training-metrics.jsonl" for path in jsonl_files)

