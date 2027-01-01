import tempfile
from pathlib import Path

from gaifia.core import CognitiveRecord, Provenance
from gaifia.g35_operation_runtime import CognitiveValue, OperationRegistry, OperationSpec
from gaifia.g76_offline_qualification import qualify_imported_state_offline
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.portable_state import export_portable_state


def test_imported_state_executes_local_plan_without_external_runtime(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    source.add(CognitiveRecord(
        "portable:topic", "semantic_fact",
        {"cognitive_value": {"kind": "topic", "data": {"name": "Gaifia"}}},
        Provenance("human-source", "test", revision="1"),
    ))
    package = tmp_path / "state.json"
    export_portable_state(source, package)
    destination = PersistentCognitiveStore(tmp_path / "destination.json")
    registry = OperationRegistry()
    registry.register(OperationSpec(
        "describe.topic", "1", "explain", {"subject": "topic"}, "description",
    ), lambda inputs, budget: CognitiveValue(
        "description", "Topic: " + inputs["subject"].data["name"],
    ))
    result = qualify_imported_state_offline(
        package_path=package, destination_store=destination,
        registry=registry, task_family="explain",
        expected_output_kind="description",
    )
    assert result.status == "passed"
    assert result.restored_records == 1
    assert result.candidate_count == 1
    assert result.execution_status == "completed"
    assert len(result.output_digest) == 64


def test_missing_operation_plan_is_reported_not_fabricated(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    package = tmp_path / "state.json"
    export_portable_state(source, package)
    registry = OperationRegistry()
    result = qualify_imported_state_offline(
        package_path=package,
        destination_store=PersistentCognitiveStore(tmp_path / "destination.json"),
        registry=registry, task_family="explain",
        expected_output_kind="description",
    )
    assert result.status == "no_plan"
    assert result.execution_status == "not_run"
