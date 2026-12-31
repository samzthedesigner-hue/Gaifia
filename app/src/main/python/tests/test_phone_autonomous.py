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


def _resolved_investigation():
    from gaifia.g34_intent_frame import (
        IntentCandidate, IntentResolution, PermissionScope, ResolutionStatus,
        SpeechAct, TaskFamily, TaskIntentFrame,
    )
    candidate=IntentCandidate("candidate-1",SpeechAct.QUESTION,TaskFamily.INVESTIGATE,
        "derive the implied path relation",confidence=0.95,confidence_basis="test fixture",
        permission=PermissionScope.EXTERNAL_SIDE_EFFECT)
    frame=TaskIntentFrame("a"*64,candidate,(),PermissionScope.NONE,False)
    return IntentResolution(ResolutionStatus.RESOLVED,frame,"resolved")


def _trusted_inference_candidate():
    from gaifia.operation_catalog import InferenceRequest
    from gaifia.g35_operation_runtime import CognitiveValue,OperationGraph,OperationNode
    from gaifia.core import Atom,Term,TermKind
    from gaifia.reasoning import Rule
    a,b,c=(Term(x) for x in ("a","b","c"))
    x,y,z=(Term(n,TermKind.VARIABLE) for n in ("X","Y","Z"))
    request=InferenceRequest((Atom("edge",(a,b)),Atom("edge",(b,c))),
        (Rule("two-hop",Atom("path",(x,z)),(
            Atom("edge",(x,y)),Atom("edge",(y,z)))),))
    graph=OperationGraph("derive-path",(OperationNode("infer","g1.forward_chain",{
        "request":CognitiveValue("inference_request",request,("episode:source",))
    }),))
    from gaifia.adaptive_planning import PlanCandidate
    return PlanCandidate("trusted-forward-chain",graph)


def test_adaptive_planner_controller_workspace_and_consolidator_share_one_runtime(tmp_path):
    store=PersistentCognitiveStore(tmp_path/"cognitive-state.json")
    coordinator=PhoneCognitiveCoordinator(store)
    result=coordinator.execute_trusted_plan(
        task_id="integrated-inference",
        resolution=_resolved_investigation(),
        candidates=(_trusted_inference_candidate(),),
        budget=ResourceBudget(max_steps=1000),
        target_output_kind="inference_summary",
    )
    assert result["planner_status"]=="selected"
    assert result["selected_plan_id"]=="trusted-forward-chain"
    assert result["controller_status"]=="executed"
    assert result["strategy_record_id"]=="strategy:integrated-inference:000001"
    assert result["workspace_status"]=="closed"
    assert store.get("episode:integrated-inference").payload["status"]=="executed"
    assert store.get(result["strategy_record_id"]).kind=="strategy_observation"


def test_integrated_runtime_abstains_when_no_trusted_plan_is_feasible(tmp_path):
    store=PersistentCognitiveStore(tmp_path/"cognitive-state.json")
    coordinator=PhoneCognitiveCoordinator(store)
    result=coordinator.execute_trusted_plan(
        task_id="no-feasible-plan",
        resolution=_resolved_investigation(),
        candidates=(),
        budget=ResourceBudget(max_steps=10),
    )
    assert result["planner_status"]=="no_feasible_plan"
    assert result["selected_plan_id"] is None
    assert result["controller_status"]=="abstained"
    assert store.get("episode:no-feasible-plan") is not None
    assert result["workspace_status"]=="closed"


def test_integrated_runtime_rejects_untyped_worker_supplied_graphs(tmp_path):
    store=PersistentCognitiveStore(tmp_path/"cognitive-state.json")
    coordinator=PhoneCognitiveCoordinator(store)
    try:
        coordinator.execute_trusted_plan(
            task_id="untrusted-plan",
            resolution=_resolved_investigation(),
            candidates=({"graph":"not-a-typed-plan"},),
        )
    except ValueError as exc:
        assert "typed trusted PlanCandidate" in str(exc)
    else:
        raise AssertionError("untyped plan was accepted by the central controller")
    assert store.get("episode:untrusted-plan") is None
