import tempfile
from pathlib import Path

from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.phone_autonomous import PhoneCognitiveCoordinator
from gaifia.core import ResourceBudget


def test_language_specialist_proposes_and_controller_commits_to_shared_state():
    with tempfile.TemporaryDirectory() as folder:
        store=PersistentCognitiveStore(Path(folder)/"cognitive-state.json")
        coordinator=PhoneCognitiveCoordinator(store)
        result=coordinator.ingest(dataset_id="user/biology",domain="natural_sciences",
            experience_id="e1",content="Water contains hydrogen.",
            source_locator="pasted.txt#L1",revision="user-import-1",
            source_kind="user_supplied_local",budget=ResourceBudget(max_steps=100))
        assert result["status"]=="committed"
        records=store.records()
        kinds={row.kind for row in records}
        assert "source_observation" in kinds
        assert "language_observation" in kinds
        assert "learning_route" in kinds
        assert "reasoning_snapshot" in kinds
        assert "memory_context" in kinds
        assert "critic_audit" in kinds
        audit=next(row for row in records if row.kind=="coordinator_audit")
        assert audit.payload["durable_state_mutated_by_workers"] is False
        assert audit.payload["controller_committed"] is True


def test_programming_specialist_parses_ast_without_executing_imported_code():
    with tempfile.TemporaryDirectory() as folder:
        store=PersistentCognitiveStore(Path(folder)/"cognitive-state.json")
        coordinator=PhoneCognitiveCoordinator(store)
        source="def add(a, b):\n    return a + b\n"
        result=coordinator.ingest(dataset_id="user/code",domain="programming",
            experience_id="sample-1",content=source,source_locator="code.txt#L1",
            revision="user-import-1",source_kind="user_supplied_local")
        assert result["status"]=="committed"
        records=store.records()
        code=next(row for row in records if row.kind=="programming_structure_observation")
        assert code.payload["function_count"]==1
        assert code.payload["node_count"]>0
        assert "execution" not in code.payload


def test_unsupported_language_is_not_promoted_as_a_parsed_meaning():
    with tempfile.TemporaryDirectory() as folder:
        store=PersistentCognitiveStore(Path(folder)/"cognitive-state.json")
        coordinator=PhoneCognitiveCoordinator(store)
        coordinator.ingest(dataset_id="user/lang",domain="languages",
            experience_id="e2",content="The quick brown fox jumps.",
            source_locator="corpus.txt#L2",revision="r1")
        assert not any(row.kind=="language_observation" for row in store.records())
        assert any(row.kind=="source_observation" for row in store.records())
        queue=Path(folder)/"inquiry-queue.jsonl"
        assert queue.is_file()
        candidate=__import__("json").loads(queue.read_text(encoding="utf-8").splitlines()[0])
        assert candidate["status"]=="open"
        assert candidate["execution_permission"]=="none"


def test_specialists_use_only_the_matching_dataset_dacs_page(tmp_path):
    import hashlib
    import json
    from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
    from gaifia.g25_curriculum import fingerprint_text

    store=PersistentCognitiveStore(tmp_path/"cognitive-state.json")
    content="Water contains hydrogen."
    row={"experience_id":"e1","dataset_id":"user/biology","domain":"natural_sciences",
         "content":content,"content_fingerprint":fingerprint_text(content),
         "source_locator":"biology.jsonl#L1"}
    raw=(json.dumps(row,sort_keys=True)+"\n").encode("utf-8")
    staged=tmp_path/"datasets"/"staged"/"biology.jsonl"
    staged.parent.mkdir(parents=True)
    staged.write_bytes(raw)
    dacs=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=1024*1024,hot_limit_bytes=512*1024)
    dacs.register(ResourceDescriptor("staged:user/biology:biology.jsonl",
        "datasets/staged/biology.jsonl","r1",hashlib.sha256(raw).hexdigest(),
        len(raw),"application/jsonl","natural_sciences"))

    coordinator=PhoneCognitiveCoordinator(store)
    result=coordinator.ingest(dataset_id="user/biology",domain="natural_sciences",
        experience_id="e1",content=content,source_locator="biology.jsonl#L1",
        revision="r1",source_kind="user_supplied_local",budget=ResourceBudget(max_steps=100))
    assert result["status"]=="committed"
    observation=next(row for row in store.records() if row.kind=="source_observation")
    context=observation.payload["dacs_context"]
    assert context["records_available"]==1
    assert context["matching_record_ids"]==["e1"]
    assert context["pages"]["staged:user/biology:biology.jsonl"]["complete"] is True
