import json
import zipfile
from pathlib import Path

import pytest

from phone_training import export_cognitive_package, import_cognitive_package
from gaifia.core import CognitiveRecord, Provenance
from gaifia.persistent_store import PersistentCognitiveStore


def _package(tmp_path):
    state = tmp_path / "source-state"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    store.add(CognitiveRecord(
        "fact:one", "semantic_fact", {"claim_key": "earth", "polarity": True},
        Provenance("lesson", "human_teaching", revision="1"),
    ))
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({
        "schema": 1, "status": "approved", "session_id": "portable-test",
        "source": {"source_id": "synthetic", "source_kind": "synthetic_generated",
                   "revision": "1", "license": "CC0-1.0"},
        "episodes": [],
    }), encoding="utf-8")
    runtime = tmp_path / "runtime"
    (runtime / "gaifia").mkdir(parents=True)
    (runtime / "tests").mkdir()
    (runtime / "phone_training.py").write_text("# bridge\n", encoding="utf-8")
    (runtime / "gaifia" / "core.py").write_text("# runtime\n", encoding="utf-8")
    (runtime / "tests" / "test_core.py").write_text("# tests\n", encoding="utf-8")
    (runtime / "identity_bootstrap.json").write_text('{"identity":"Gaifia"}', encoding="utf-8")
    (runtime / "identity_bootstrap.tokens.json").write_text('{"tokens":[]}', encoding="utf-8")
    package = tmp_path / "Gaifia.gaf"
    report = json.loads(export_cognitive_package(str(state), str(package), str(plan), str(runtime)))
    assert report["artifact_format"] == "gaf"
    assert report["package_type"] == "gaf_model_artifact"
    return package


def test_portable_checkpoint_import_restores_verified_cognitive_state(tmp_path):
    package = _package(tmp_path)
    target = tmp_path / "restored"
    report = json.loads(import_cognitive_package(str(package), str(target)))
    assert report["status"] == "imported"
    assert report["records_restored"] == 1
    assert report["runtime_files_verified"] == 3
    assert report["runtime_code_installed"] is False
    assert report["dataset_corpora_restored"] is False
    restored = PersistentCognitiveStore(target / "cognitive-state.json")
    assert restored.get("fact:one").payload["claim_key"] == "earth"


def test_portable_checkpoint_rejects_tampered_runtime_without_state_write(tmp_path):
    package = _package(tmp_path)
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(package, "r") as source, zipfile.ZipFile(tampered, "w") as target:
        for item in source.infolist():
            raw = source.read(item.filename)
            if item.filename == "runtime/gaifia/core.py":
                raw = b"# changed after export\n"
            target.writestr(item.filename, raw)
    destination = tmp_path / "must-stay-empty"
    with pytest.raises(ValueError, match="runtime integrity"):
        import_cognitive_package(str(tampered), str(destination))
    assert not (destination / "cognitive-state.json").exists()


def test_portable_checkpoint_rejects_archive_path_traversal(tmp_path):
    package = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("../escape.txt", "unsafe")
    with pytest.raises(ValueError, match="unsafe archive path"):
        import_cognitive_package(str(package), str(tmp_path / "target"))

def test_gaf_rejects_tampered_architecture_and_learned_state_before_restore(tmp_path):
    package = _package(tmp_path)
    for target_entry, replacement, label in (
        ("architecture/gaifia-architecture.json", b'{"schema":1,"neural_core":true}', "architecture"),
        ("cognitive-state/cognitive-state.json", b'{"records":[]}', "state"),
    ):
        tampered = tmp_path / f"tampered-{label}.gaf"
        with zipfile.ZipFile(package, "r") as source, zipfile.ZipFile(tampered, "w") as target:
            for item in source.infolist():
                raw = source.read(item.filename)
                if item.filename == target_entry:
                    raw = replacement
                target.writestr(item.filename, raw)
        destination = tmp_path / f"restore-{label}"
        with pytest.raises(ValueError, match="integrity|digest"):
            import_cognitive_package(str(tampered), str(destination))
        assert not (destination / "cognitive-state.json").exists()

def test_gaf_rejects_runtime_mismatch_when_device_requires_exact_compatibility(tmp_path):
    package = _package(tmp_path)
    destination = tmp_path / "runtime-mismatch"
    with pytest.raises(ValueError, match="does not match this installed app runtime"):
        import_cognitive_package(
            str(package), str(destination), require_runtime_match=True,
        )
    assert not (destination / "cognitive-state.json").exists()

