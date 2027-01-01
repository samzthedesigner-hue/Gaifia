import json
from phone_training import inspect_runtime


def test_runtime_inventory_reports_native_plan_generation_scope():
    report = json.loads(inspect_runtime())
    assert report["unified_runtime"]["module_available"] is True
    assert report["unified_runtime"]["trusted_operation_catalog_available"] is True
    assert report["unified_runtime"]["autonomous_plan_generation"] is True
    assert report["unified_runtime"]["native_typed_synthesis"] is True
    assert report["unified_runtime"]["host_supplied_plan_candidates_required"] is False
    assert report["unified_runtime"]["typed_bindings_required"] is True
    assert report["unified_runtime"]["raw_language_to_typed_bindings"] is False
    assert report["unified_runtime"]["native_inquiry_available"] is True
    assert report["unified_runtime"]["shared_memory_views_available"] is True
    assert set(report["unified_runtime"]["binding_sources"]) == {
        "active_shared_memory", "activated_dacs_resources", "explicit_typed_inputs"
    }
    assert report["neural_weights"] is False
    assert report["external_llm_core"] is False
