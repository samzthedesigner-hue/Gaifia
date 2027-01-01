import json
import zipfile
from pathlib import Path

from phone_training import export_cognitive_package, import_cognitive_package
from gaifia.core import CognitiveRecord, Provenance
from gaifia.persistent_store import PersistentCognitiveStore


def test_portable_checkpoint_embeds_verified_state_and_excludes_dataset_corpora(tmp_path):
    state = tmp_path / "source-state"
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    store.add(CognitiveRecord(
        "fact:portable", "semantic_fact", {"claim": "portable"},
        Provenance("source-1", "test", revision="r1"),
    ))
    dataset_dir = state / "datasets" / "staged"
    dataset_dir.mkdir(parents=True)
    (dataset_dir / "corpus.jsonl").write_text('{"raw":"dataset"}\n', encoding="utf-8")
    session_dir = state / "external-sessions"
    session_dir.mkdir()
    (session_dir / "raw-session.json").write_text('{"raw_training_rows":[1,2,3]}', encoding="utf-8")
    runtime = tmp_path / "runtime"
    (runtime / "gaifia").mkdir(parents=True)
    (runtime / "tests").mkdir()
    (runtime / "phone_training.py").write_text("# verified runtime source\n", encoding="utf-8")
    (runtime / "gaifia" / "sample.py").write_text("# runtime module\n", encoding="utf-8")
    (runtime / "tests" / "sample_test.py").write_text("# runtime test\n", encoding="utf-8")
    plan = Path("app/src/main/assets/phone_full_training.json")
    package = tmp_path / "checkpoint.zip"

    report = json.loads(export_cognitive_package(
        str(state), str(package), str(plan), str(runtime)
    ))
    assert report["portable_state_included"] is True
    assert report["dataset_corpora_included"] is False
    with zipfile.ZipFile(package) as archive:
        names = set(archive.namelist())
        assert "cognitive-state/portable-state.json" in names
        assert "cognitive-state/cognitive-state.json" in names
        assert not any(name.startswith("datasets/") for name in names)
        assert not any(name.startswith("external-sessions/") for name in names)
        manifest = json.loads(archive.read("package-manifest.json"))
        assert manifest["schema"] == 3
        assert manifest["dataset_files_included"] == 0
        assert manifest["portable_state_included"] is True
        assert manifest["remote_stream_cursors_included"] is False

    target = tmp_path / "target-state"
    imported = json.loads(import_cognitive_package(str(package), str(target)))
    assert imported["status"] == "imported"
    assert imported["records_restored"] == 1
    assert imported["dataset_corpora_restored"] is False
    assert PersistentCognitiveStore(target / "cognitive-state.json").get("fact:portable") is not None
    assert not (target / "datasets").exists()
    assert not (target / "external-sessions").exists()
