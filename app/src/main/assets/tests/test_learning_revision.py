import pytest

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, RecordStatus
from gaifia.learning_revision import LearningRevisionManager, seal_transfer_report
from gaifia.persistent_store import PersistentCognitiveStore


def rec(record_id, kind, payload=None, dependencies=()):
    return CognitiveRecord(
        record_id, kind, payload or {},
        Provenance("source-" + record_id, "test", revision="r1"),
        dependencies=tuple(dependencies),
    )


def setup_revision(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    store.add(rec("procedure:v1", "procedure", {
        "procedure_id": "proc-v1", "revision": 1, "domain": "mathematics",
    }))
    store.add(rec("evidence:transfer", "semantic_fact", {"claim": "validated evidence"}))
    store.add(rec("derived:old", "semantic_fact", {"claim": "derived"},
                  dependencies=("procedure:v1",)))
    replacement = rec("procedure:v2", "procedure", {
        "procedure_id": "proc-v2", "revision": 2, "domain": "programming",
        "validated": True,
    }, dependencies=("evidence:transfer",))
    report = seal_transfer_report({
        "status": "passed",
        "candidate_record_id": "procedure:v2",
        "source_procedure_id": "proc-v1",
        "source_domain": "mathematics",
        "target_domain": "programming",
        "heldout_examples": 12,
        "transfer_score": 0.84,
        "anti_forgetting_status": "passed",
        "leakage_free": True,
        "evidence_record_ids": ["evidence:transfer"],
    })
    return store, replacement, report


def test_promote_revision_unlearns_old_and_atomically_relearns_new(tmp_path):
    store, replacement, report = setup_revision(tmp_path)
    result = LearningRevisionManager(store).promote("procedure:v1", replacement, report)
    assert result.status == "promoted"
    assert result.invalidated_record_ids == ("derived:old",)
    assert store.get("procedure:v1").status is RecordStatus.RETRACTED
    assert store.get("derived:old").status is RecordStatus.DISPUTED
    assert store.get("procedure:v2").status is RecordStatus.ACTIVE
    assert store.get("procedure:v2").dependencies == ("evidence:transfer",)


@pytest.mark.parametrize("change", [
    {"status": "failed"},
    {"anti_forgetting_status": "failed"},
    {"leakage_free": False},
    {"heldout_examples": 2},
    {"transfer_score": 0.2},
    {"source_domain": "programming"},
])
def test_failed_transfer_qualification_leaves_memory_unchanged(tmp_path, change):
    store, replacement, report = setup_revision(tmp_path)
    report = seal_transfer_report({**report, **change})
    before = store.snapshot()
    with pytest.raises(GaifiaError):
        LearningRevisionManager(store).promote("procedure:v1", replacement, report)
    assert store.snapshot() == before


def test_tampered_transfer_report_is_rejected_without_mutation(tmp_path):
    store, replacement, report = setup_revision(tmp_path)
    report["transfer_score"] = 0.99
    before = store.snapshot()
    with pytest.raises(GaifiaError, match="integrity"):
        LearningRevisionManager(store).promote("procedure:v1", replacement, report)
    assert store.snapshot() == before


def test_replacement_requires_active_evidence_and_new_revision(tmp_path):
    store, replacement, report = setup_revision(tmp_path)
    store.replace_status("evidence:transfer", RecordStatus.RETRACTED)
    before = store.snapshot()
    with pytest.raises(GaifiaError, match="active"):
        LearningRevisionManager(store).promote("procedure:v1", replacement, report)
    assert store.snapshot() == before


def test_replacement_revision_must_increase(tmp_path):
    store, replacement, report = setup_revision(tmp_path)
    replacement = rec("procedure:v2", "procedure", {
        "procedure_id": "proc-v2", "revision": 1, "domain": "programming",
        "validated": True,
    }, dependencies=("evidence:transfer",))
    before = store.snapshot()
    with pytest.raises(GaifiaError, match="increase monotonically"):
        LearningRevisionManager(store).promote("procedure:v1", replacement, report)
    assert store.snapshot() == before
