import json
from phone_training import inspect_runtime


def test_runtime_inventory_discloses_autonomy_gap_without_overclaiming():
    report = json.loads(inspect_runtime())
    assert report["unified_runtime"]["module_available"] is True
    assert report["unified_runtime"]["trusted_operation_catalog_available"] is True
    assert report["unified_runtime"]["autonomous_plan_generation"] is True
    assert report["unified_runtime"]["native_typed_synthesis"] is True
    assert report["unified_runtime"]["host_supplied_plan_candidates_required"] is False
    assert report["unified_runtime"]["typed_bindings_required"] is True
    assert report["unified_runtime"]["raw_language_to_typed_bindings"] is False
    assert report["neural_weights"] is False
    assert report["external_llm_core"] is False
