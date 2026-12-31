import hashlib
import json

import pytest

from gaifia.core import GaifiaError
from gaifia.dacs import (
    ActivationRequirements,
    DemandActivatedSubsystems,
    ResourceDescriptor,
)


def add_resource(root, resource_id, filename, payload, *, domains=(), families=(),
                 deps=(), scope="global", priority=0):
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    (root / filename).write_bytes(raw)
    row = ResourceDescriptor(
        resource_id, filename, "1", hashlib.sha256(raw).hexdigest(), len(raw),
        "application/json", scope, tuple(deps), "active", tuple(domains),
        tuple(families), priority,
    )
    return row


def test_find_is_metadata_only_and_prefers_task_relevance(tmp_path):
    dacs = DemandActivatedSubsystems(tmp_path, warm_limit_bytes=4096)
    math = add_resource(tmp_path, "math-core", "math.json", {"facts": [1]},
                        domains=("mathematics",), families=("compute",), priority=1)
    language = add_resource(tmp_path, "language-core", "language.json", {"facts": [2]},
                            domains=("language",), families=("explain",), priority=9)
    dacs.register(math)
    dacs.register(language)
    rows = dacs.find(ActivationRequirements(domain_tags=("mathematics",)))
    assert [x.resource_id for x in rows] == ["math-core"]
    assert dacs.stats()["warm_entries"] == 0
    assert dacs.stats()["hot_entries"] == 0


def test_activate_loads_only_bounded_matching_dependency_closure(tmp_path):
    dacs = DemandActivatedSubsystems(tmp_path, warm_limit_bytes=4096, hot_limit_bytes=2048)
    base = add_resource(tmp_path, "base", "base.json", {"base": True},
                        domains=("mathematics",))
    math = add_resource(tmp_path, "math", "math.json", {"rule": "add"},
                        domains=("mathematics",), families=("compute",), deps=("base",))
    other = add_resource(tmp_path, "biology", "biology.json", {"cell": True},
                         domains=("biology",))
    for row in (base, math, other):
        dacs.register(row)
    report = dacs.activate(
        "task-1", ActivationRequirements(domain_tags=("mathematics",),
                                         task_families=("compute",)),
        max_resources=2, max_bytes=2048,
    )
    assert report.status == "complete"
    assert report.selected_ids == ("math",)
    assert set(report.loaded_ids) == {"base", "math"}
    assert "biology" not in report.loaded_ids
    assert dacs.stats()["task_loaded_resources"] == 2
    dacs.record_use("math", outcome="validated")
    assert "used" in (tmp_path / "access-log.jsonl").read_text()
    dacs.end_task()
    assert dacs.stats()["hot_entries"] == 0


def test_activation_defers_when_dependency_closure_exceeds_budget(tmp_path):
    dacs = DemandActivatedSubsystems(tmp_path)
    base = add_resource(tmp_path, "base", "base.json", {"large": "x" * 100})
    item = add_resource(tmp_path, "item", "item.json", {"v": 1},
                        domains=("science",), deps=("base",))
    dacs.register(base)
    dacs.register(item)
    report = dacs.activate("task", ActivationRequirements(domain_tags=("science",)),
                           max_resources=2, max_bytes=2)
    assert report.status == "deferred"
    assert not report.loaded_ids


def test_required_ids_are_enforced_and_missing_metadata_is_not_negative_knowledge(tmp_path):
    dacs = DemandActivatedSubsystems(tmp_path)
    report = dacs.activate("task", ActivationRequirements(required_ids=("missing",)))
    assert report.status == "incomplete"
    assert "not proof" in report.reason


def test_dacs_activation_rejects_scope_mismatch(tmp_path):
    dacs = DemandActivatedSubsystems(tmp_path)
    private = add_resource(tmp_path, "private", "private.json", {"v": 1},
                           domains=("programming",), scope="owner")
    dacs.register(private)
    report = dacs.activate("task", ActivationRequirements(
        domain_tags=("programming",), scope="another-user"))
    assert report.status == "incomplete"


def test_catalogue_round_trip_keeps_domain_and_task_metadata(tmp_path):
    dacs = DemandActivatedSubsystems(tmp_path)
    row = add_resource(tmp_path, "physics", "physics.json", {"v": 1},
                       domains=("physics", "science"), families=("explain",))
    dacs.register(row)
    reopened = DemandActivatedSubsystems(tmp_path)
    found = reopened.find(ActivationRequirements(domain_tags=("physics",)))
    assert found[0].task_families == ("explain",)
    assert found[0].domain_tags == ("physics", "science")


def test_use_cannot_be_recorded_for_unloaded_resource(tmp_path):
    dacs = DemandActivatedSubsystems(tmp_path)
    with pytest.raises(GaifiaError):
        dacs.record_use("unknown", outcome="used")
