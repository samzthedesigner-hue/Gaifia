import hashlib, json
from pathlib import Path
from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
from phone_training import train_staged_dataset

def _stage_rows(tmp_path, dataset_id, rows, metadata=None):
    state=tmp_path/"state"
    staged=state/"datasets"/"staged"
    staged.mkdir(parents=True)
    filename="sample.jsonl"
    path=staged/filename
    raw=b"".join((json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode() for row in rows)
    path.write_bytes(raw)
    sidecar = {
        "dataset_id":dataset_id,"revision":"test-revision",
        "status":"eligible_staged_not_learned",
    }
    sidecar.update(metadata or {})
    (staged/"sample.metadata.json").write_text(json.dumps(sidecar))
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
    for key in ("memory_sha256", "session_sha256", "checkpoint_sha256"):
        assert len(result[key]) == 64
        assert all(char in "0123456789abcdef" for char in result[key])
    assert result["checkpoint_sha256"] == hashlib.sha256(
        (result["memory_sha256"] + "|" + result["session_sha256"]).encode()
    ).hexdigest()
    assert hashlib.sha256((state / "cognitive-state.json").read_bytes()).hexdigest() == result["memory_sha256"]
    assert hashlib.sha256((state / "external-sessions" / f"{result['session_id']}.json").read_bytes()).hexdigest() == result["session_sha256"]

def test_phone_local_training_reports_a_bound_durable_checkpoint_digest(tmp_path):
    from phone_training import advance_training
    plan = Path("app/src/main/assets/phone_full_training.json")
    state = tmp_path / "local-training"
    result = json.loads(advance_training(str(plan), str(state), 1))
    assert result["execution"] == "on_device_only"
    assert len(result["memory_sha256"]) == 64
    assert len(result["session_sha256"]) == 64
    assert result["checkpoint_sha256"] == hashlib.sha256(
        (result["memory_sha256"] + "|" + result["session_sha256"]).encode()
    ).hexdigest()
    assert hashlib.sha256(
        (state / "cognitive-state.json").read_text(encoding="utf-8").encode()
    ).hexdigest() == result["memory_sha256"]
    assert hashlib.sha256(
        (state / "training-session.json").read_bytes()
    ).hexdigest() == result["session_sha256"]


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


def test_native_memory_phone_bridge_remembers_recalls_and_relearns(tmp_path):
    from phone_training import remember_native_memory, recall_native_memory, relearn_native_memory
    state = tmp_path / "phone-state"
    saved = json.loads(remember_native_memory(
        state, "The original answer is incorrect.", '["test","memory"]'))
    assert saved["status"] == "remembered"
    assert saved["external_database_required"] is False
    recalled = json.loads(recall_native_memory(state, "original answer"))
    assert recalled["count"] == 1
    old_id = recalled["memories"][0]["record_id"]
    revised = json.loads(relearn_native_memory(
        state, old_id, "The corrected answer is verified."))
    assert revised["status"] == "relearned"
    after = json.loads(recall_native_memory(state, "corrected answer"))
    assert after["count"] == 1
    assert after["memories"][0]["record_id"] == revised["new_record_id"]
    assert json.loads(recall_native_memory(state, "original"))["count"] == 0


def test_phone_codevault_import_persists_review_only_candidate_and_cursor(tmp_path):
    from unittest.mock import patch
    from gaifia.codevault_read_api import (
        CodeVaultPage, CodeVaultSourceMetadata, CodeVaultSourceContent,
    )
    from phone_training import import_codevault_source_page

    source = "print('candidate')\\n"
    file_id = "12345678-1234-1234-1234-123456789abc"
    metadata = CodeVaultSourceMetadata(
        file_id,"github","owner/repo","main.py","main.py","Python",
        len(source.encode()),hashlib.sha256(source.encode()).hexdigest(),
        "https://github.com/owner/repo/blob/a/main.py",
        "https://raw.githubusercontent.com/owner/repo/a/main.py")
    content = CodeVaultSourceContent(
        file_id,"github","owner/repo","main.py","main.py","Python",
        len(source.encode()),hashlib.sha256(source.encode()).hexdigest(),
        "https://github.com/owner/repo/blob/a/main.py",
        "https://raw.githubusercontent.com/owner/repo/a/main.py",
        source,"utf-8",len(source.encode()),len(source.encode()),False,"neon_postgresql")

    class FakeAPI:
        def list_source_files(self, **kwargs):
            assert kwargs["offset"] == 0
            assert kwargs["limit"] == 10
            return CodeVaultPage((metadata,),0,10)
        def fetch_source_file(self, source_file_id):
            assert source_file_id == file_id
            return content

    state = tmp_path / "state"
    with patch("gaifia.codevault_read_api.CodeVaultAPI", return_value=FakeAPI()):
        result = json.loads(import_codevault_source_page(str(state), "neon", "owner/repo"))

    assert result["status"] == "imported_to_review_inbox"
    assert result["training_eligible"] is False
    imported = Path(result["file"])
    row = json.loads(imported.read_text(encoding="utf-8").splitlines()[0])
    assert row["content"]["task_type"] == "code_artifact_candidate"
    assert row["content"]["provider"] == "codevault"
    assert row["content"]["review_status"] == "pending"
    assert not (state / "datasets" / "staged").exists()
    cursor = json.loads((state / "datasets" / "codevault_candidates" / "neon.cursor.json").read_text())
    assert cursor["next_offset"] == 10
    assert cursor["completed"] is False
    assert cursor["query_digest"] == hashlib.sha256("owner/repo".encode()).hexdigest()


def test_phone_codevault_import_rejects_invalid_database(tmp_path):
    from phone_training import import_codevault_source_page
    import pytest
    with pytest.raises(ValueError):
        import_codevault_source_page(str(tmp_path), "invalid")


def test_phone_codevault_d1_import_is_explicitly_review_only(tmp_path):
    from unittest.mock import patch
    from gaifia.codevault_read_api import (
        CodeVaultPage, CodeVaultSourceMetadata, CodeVaultSourceContent,
    )
    from phone_training import import_codevault_source_page

    source = "print('preview')"
    file_id = "12345678-1234-1234-1234-123456789abc"
    metadata = CodeVaultSourceMetadata(
        file_id,"github","owner/repo","main.py","main.py","Python",
        9000,"a"*40,"https://github.com/owner/repo/blob/a/main.py",
        "https://raw.githubusercontent.com/owner/repo/a/main.py")
    content = CodeVaultSourceContent(
        file_id,"github","owner/repo","main.py","main.py","Python",
        9000,"a"*40,"https://github.com/owner/repo/blob/a/main.py",
        "https://raw.githubusercontent.com/owner/repo/a/main.py",
        source,"utf-8",9000,len(source.encode()),True,"cloudflare_d1")

    class FakeAPI:
        def list_source_files(self, **kwargs):
            return CodeVaultPage((metadata,),0,None)
        def fetch_mirror_content(self, source_file_id):
            return content

    with patch("gaifia.codevault_read_api.CodeVaultAPI", return_value=FakeAPI()):
        result=json.loads(import_codevault_source_page(str(tmp_path/"state"),"d1"))
    assert result["status"] == "imported_to_review_inbox"
    row=json.loads(Path(result["file"]).read_text().splitlines()[0])
    assert row["content"]["codevault_database"] == "cloudflare_d1"
    assert row["content"]["content_truncated"] is True
    assert row["content"]["training_eligible"] is False
    assert row["content"]["review_only"] is True
    cursor=json.loads((tmp_path/"state"/"datasets"/"codevault_candidates"/"d1.cursor.json").read_text())
    assert cursor["completed"] is True


def test_staged_programming_tasks_use_group_disjoint_reference_verification_and_atomic_promotion(tmp_path):
    from gaifia.g25_curriculum import fingerprint_text
    from gaifia.persistent_store import PersistentCognitiveStore

    dataset = "owner/programming"
    rows = []
    for index in range(6):
        task = {
            "task_type":"programming_task", "task_id":f"add-{index}",
            "prompt":"Write a function that adds two integers.",
            "language":"python",
            "reference_solution":"def add(a, b):\n    return a + b",
            "tests":[{"args":[index, 2], "kwargs":{}, "expected":index + 2}],
        }
        content = json.dumps(task, sort_keys=True, separators=(",",":"))
        rows.append({
            "experience_id":f"programming-example-{index}",
            "dataset_id":dataset,"domain":"programming",
            "group_id":f"source-family-{index}",
            "content":content,"content_fingerprint":fingerprint_text(content),
            "source_locator":f"dataset/revision/row/{index}",
        })
    raw = b"".join(
        (json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode()
        for row in rows
    )
    metadata = {
        "title":"Reviewed Python task sample","domain":"programming",
        "source_url":"https://huggingface.co/datasets/owner/programming",
        "creator":"Dataset owner","license_id":"MIT",
        "license_url":"https://opensource.org/license/mit/",
        "provenance_note":"Pinned and reviewed source examples.",
        "quality_score":0.95,"content_fingerprint":hashlib.sha256(raw).hexdigest(),
        "record_count":len(rows),"safety_reviewed":True,
        "contains_personal_data":False,"known_benchmark_contamination":False,
        "executable_payloads":False,
    }
    state, filename = _stage_rows(tmp_path,dataset,rows,metadata)
    result = json.loads(train_staged_dataset(str(state),dataset,filename,1))
    report = result["programming"]
    assert result["status"] == "programming_reference_procedures_acquired"
    assert report["status"] == "acquired"
    assert report["training_tasks"] >= 1
    assert report["validation_tasks"] >= 1
    assert report["sealed_test_tasks"] >= 1
    assert report["promoted_procedures"] == report["training_tasks"]
    assert report["validation_reference_solutions_verified"] == report["validation_tasks"]
    assert report["sealed_reference_solutions_verified"] == report["sealed_test_tasks"]
    records = PersistentCognitiveStore(state/"cognitive-state.json").records()
    learned = [row for row in records if row.kind == "programming_procedure"]
    assert len(learned) == report["training_tasks"]
    learned_ids = {row.payload["claim_key"].split(":")[-1] for row in learned}
    assert learned_ids == {row["task_id"] for row in report["procedures"]}
    assert report["scope_note"].startswith("Only provider reference procedures")


def test_remote_mbpp_adapter_streams_into_on_device_programming_learner(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import gaifia.remote_dataset_stream as remote
    from phone_training import train_remote_dataset

    dataset = "owner/mbpp-sample"
    revision = "a" * 40
    provider_rows = []
    for index in range(6):
        provider_rows.append({
            "row": {
                "task_id":f"mbpp-{index}",
                "text":"Write a function that adds two integers.",
                "code":"def add(a, b):\n    return a + b",
                "test_list":[f"assert add({index}, 2) == {index + 2}"],
            }
        })

    monkeypatch.setattr(remote,"inspect_huggingface_dataset",lambda *_args,**_kwargs:{
        "revision":revision,"license_id":"MIT","gated":False,"private":False,
    })
    def stream(_pin, **kwargs):
        assert kwargs["start_offset"] == 0
        for index,row in enumerate(provider_rows,1):
            yield row,SimpleNamespace(next_offset=index)
    monkeypatch.setattr(remote,"stream_huggingface_rows",stream)

    state = tmp_path / "remote-programming"
    result = json.loads(train_remote_dataset(
        str(state),dataset,revision,"default","train","programming",
        "Dataset owner","MIT","https://opensource.org/license/mit/",
        0.95,"Pinned MBPP sample; owner reviewed.",True,
        max_records=6,page_size=6,max_episodes=1,token=None,
        source_format="mbpp_programming_task",
    ))
    assert result["status"] == "programming_reference_procedures_acquired"
    assert result["programming"]["promoted_procedures"] >= 1
    assert result["remote_stream"]["source_format"] == "mbpp_programming_task"
    assert result["remote_stream"]["rows_received"] == 6
    assert result["remote_stream"]["source_adapter_accepted"] == 6
    assert result["remote_stream"]["checkpoint_advanced"] is True
    pin_key = hashlib.sha256(
        (dataset+"|"+revision+"|default|train|mbpp_programming_task").encode()
    ).hexdigest()[:24]
    checkpoint = json.loads(
        (state/"remote-stream-checkpoints"/(pin_key+".json")).read_text()
    )
    assert checkpoint["next_offset"] == 6
    assert result["remote_stream"]["persisted_corpus"] is False
