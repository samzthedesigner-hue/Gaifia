import json
import pytest

from gaifia.core import CognitiveRecord, GaifiaError, Provenance, RecordStatus, stable_digest
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.portable_state import (
    ENGINE_COMPATIBILITY, export_portable_state, import_portable_state,
)


def record(record_id, kind="semantic_fact", payload=None, status=RecordStatus.ACTIVE):
    return CognitiveRecord(
        record_id, kind, payload or {},
        Provenance("source-1", "test", revision="r1"),
        status=status,
    )


def test_portable_state_round_trip_preserves_records_and_statuses(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    source.add(record("fact:1", payload={"claim": "earth-orbits-sun"}))
    source.add(record("fact:2", payload={"claim": "disputed"}, status=RecordStatus.DISPUTED))
    package = tmp_path / "portable.gaifia.json"
    exported = export_portable_state(source, package)
    target = PersistentCognitiveStore(tmp_path / "target.json")
    imported = import_portable_state(target, package)
    assert exported["record_count"] == 2
    assert imported["record_count"] == 2
    assert imported["status_counts"]["active"] == 1
    assert imported["status_counts"]["disputed"] == 1
    assert target.snapshot() == source.snapshot()
    assert exported["includes_provider_credentials"] is False
    assert imported["provider_credentials_imported"] is False


def test_import_refuses_to_overwrite_nonempty_store_without_approval(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    source.add(record("source:1"))
    package = tmp_path / "portable.json"
    export_portable_state(source, package)
    target = PersistentCognitiveStore(tmp_path / "target.json")
    target.add(record("target:1"))
    before = target.snapshot()
    with pytest.raises(GaifiaError, match="refusing to replace"):
        import_portable_state(target, package)
    assert target.snapshot() == before
    imported = import_portable_state(target, package, allow_replace=True)
    assert imported["record_count"] == 1
    assert target.get("source:1") is not None
    assert target.get("target:1") is None


def test_portable_package_detects_tampering(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    source.add(record("fact:1"))
    package = tmp_path / "portable.json"
    export_portable_state(source, package)
    data = json.loads(package.read_text(encoding="utf-8"))
    data["package"]["state"]["records"][0]["kind"] = "altered"
    package.write_text(json.dumps(data), encoding="utf-8")
    target = PersistentCognitiveStore(tmp_path / "target.json")
    with pytest.raises(GaifiaError, match="integrity"):
        import_portable_state(target, package)
    assert target.records() == ()


def test_portable_package_rejects_incompatible_engine_version(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    source.add(record("fact:1"))
    package = tmp_path / "portable.json"
    export_portable_state(source, package)
    data = json.loads(package.read_text(encoding="utf-8"))
    data["package"]["engine_compatibility"] = "incompatible"
    data["package_digest"] = stable_digest(data["package"])
    package.write_text(json.dumps(data), encoding="utf-8")
    target = PersistentCognitiveStore(tmp_path / "target.json")
    with pytest.raises(GaifiaError, match="compatibility mismatch"):
        import_portable_state(target, package)


def test_export_refuses_to_serialize_credential_fields(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    source.add(record("credential:1", payload={"access_token": "must-not-export"}))
    with pytest.raises(GaifiaError, match="prohibited credential field"):
        export_portable_state(source, tmp_path / "portable.json")
    assert not (tmp_path / "portable.json").exists()


def test_portable_export_obeys_byte_limit(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    source.add(record("fact:1", payload={"claim": "x" * 1000}))
    with pytest.raises(GaifiaError, match="byte limit"):
        export_portable_state(source, tmp_path / "portable.json", max_bytes=100)


def test_portable_import_obeys_byte_limit(tmp_path):
    package = tmp_path / "portable.json"
    package.write_text(" " * 200, encoding="utf-8")
    target = PersistentCognitiveStore(tmp_path / "target.json")
    with pytest.raises(GaifiaError, match="byte limit"):
        import_portable_state(target, package, max_bytes=100)


def test_export_cannot_replace_live_store(tmp_path):
    source = PersistentCognitiveStore(tmp_path / "source.json")
    with pytest.raises(GaifiaError, match="cannot replace the live store"):
        export_portable_state(source, source.path)
