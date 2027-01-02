import json
from pathlib import Path

import pytest

from gaifia.core import CognitiveRecord, GaifiaError, Provenance
from gaifia.identity_seed import install_identity_self_model, tokenize_identity_seed, tokenize_text, write_tokenized_seed
from gaifia.memory_views import SharedCognitiveMemory
from gaifia.persistent_store import PersistentCognitiveStore


def _seed_path():
    for candidate in (Path("curriculum/identity_bootstrap.json"),
                      Path("identity_bootstrap.json")):
        if candidate.is_file():
            return candidate
    raise AssertionError("identity bootstrap seed was not bundled")


def test_identity_seed_is_tokenized_losslessly_without_training():
    result = tokenize_identity_seed(_seed_path())
    assert result["status"] == "tokenized_seed_not_trained"
    assert result["training_started"] is False
    assert result["token_count"] == len(result["tokens"])
    assert result["source_sha256"]
    assert "ADUSC" in result["source_text"]
    assert "SUCCESSFUL_DEPLOYMENT_TRIAL" in result["source_text"]
    assert "350M" in result["source_text"]


def test_tokenizer_preserves_every_non_whitespace_character():
    source = "ADUSC-{trial}-350M: Sir!"
    tokens = tokenize_text(source)
    covered = {i for row in tokens for i in range(row["start"], row["end"])}
    assert all(ch.isspace() or i in covered for i, ch in enumerate(source))
    assert "".join(source[row["start"]:row["end"]] for row in tokens) == "ADUSC-{trial}-350M:Sir!"


def test_tokenized_seed_cannot_assign_deployment_trial_or_neural_parameter_count(tmp_path):
    seed = json.loads(_seed_path().read_text(encoding="utf-8"))
    seed["identity"]["successful_deployment_trial"] = 53
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(seed), encoding="utf-8")
    with pytest.raises(GaifiaError):
        tokenize_identity_seed(path)



def test_identity_seed_is_installed_as_persistent_untrained_self_model(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "cognitive-state.json")
    first = install_identity_self_model(store, _seed_path())
    assert first["status"] == "installed"
    assert first["token_count"] == 271
    assert first["training_started"] is False
    record = store.get("identity-self-model:ADUSC:v1")
    assert record is not None
    assert record.kind == "identity_self_model"
    assert record.payload["status"] == "persistent_seed_not_trained"
    assert record.payload["training_started"] is False
    memory = SharedCognitiveMemory(store)
    assert record in memory.view("semantic")
    assert "semantic" in memory.memberships(record.record_id)
    second = install_identity_self_model(store, _seed_path())
    assert second["status"] == "already_installed"
    assert len([row for row in store.records() if row.kind == "identity_self_model"]) == 1


def test_founder_identity_seed_is_protected_from_ordinary_forgetting_and_revision(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "cognitive-state.json")
    install_identity_self_model(store, _seed_path())
    memory = SharedCognitiveMemory(store)
    record_id = "identity-self-model:ADUSC:v1"
    with pytest.raises(GaifiaError, match="protected from ordinary forgetting"):
        memory.retract(record_id)
    replacement = CognitiveRecord(
        "identity-self-model:ADUSC:v2", "identity_self_model",
        {"schema": 1, "status": "changed"},
        Provenance("unapproved", "test"),
    )
    with pytest.raises(GaifiaError, match="approved seed migration"):
        memory.revise(record_id, replacement)


def test_identity_self_model_rejects_silent_seed_replacement(tmp_path):
    seed = json.loads(_seed_path().read_text(encoding="utf-8"))
    store = PersistentCognitiveStore(tmp_path / "cognitive-state.json")
    install_identity_self_model(store, _seed_path())
    seed["identity"]["expansion"] = "Changed identity"
    changed = tmp_path / "changed-seed.json"
    changed.write_text(json.dumps(seed), encoding="utf-8")
    with pytest.raises(GaifiaError, match="differs from the approved identity seed"):
        install_identity_self_model(store, changed)

def test_writer_emits_hashed_tokenized_artifact(tmp_path):
    output = tmp_path / "tokens.json"
    result = write_tokenized_seed(_seed_path(), output)
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["source_sha256"] == result["source_sha256"]
    assert saved["token_count"] == len(saved["tokens"])
    assert saved["training_started"] is False
