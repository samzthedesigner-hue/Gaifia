import json

import pytest

from gaifia.core import CognitiveRecord, GaifiaError, Provenance
from gaifia.persistent_store import PersistentCognitiveStore, _decode_snapshot
from gaifia.core import stable_digest


def _record(record_id, value):
    return CognitiveRecord(record_id, "proposition", {"value": value},
                           Provenance("snapshot-test", "unit_test", revision="1"))


def test_first_append_compacts_to_a_valid_snapshot_and_reopens(tmp_path):
    path=tmp_path/"memory.json"
    store=PersistentCognitiveStore(path)
    store.add(_record("first", 1))
    assert path.is_file()
    assert path.with_suffix(".json.journal").stat().st_size==0
    envelope=json.loads(path.read_text(encoding="utf-8"))
    assert envelope["digest"]==stable_digest(envelope["records"])
    assert envelope["journal_digest"]==stable_digest({
        "records":envelope["records"],
        "journal_sequence":envelope["journal_sequence"],
    })
    reopened=PersistentCognitiveStore(path)
    assert reopened.get("first").payload["value"]==1


def test_snapshot_restore_and_incremental_journal_replay(tmp_path):
    source=PersistentCognitiveStore(tmp_path/"source.json")
    source.add(_record("one", 1))
    snapshot=source.snapshot()
    target=PersistentCognitiveStore(tmp_path/"target.json")
    target.restore(snapshot)
    target.add(_record("two", 2))
    reopened=PersistentCognitiveStore(tmp_path/"target.json")
    assert reopened.get("one").payload["value"]==1
    assert reopened.get("two").payload["value"]==2


def test_snapshot_rejects_tampered_journal_sequence_digest(tmp_path):
    store=PersistentCognitiveStore(tmp_path/"memory.json")
    store.add(_record("one", 1))
    envelope=json.loads(store.snapshot())
    envelope["journal_sequence"]+=1
    with pytest.raises(GaifiaError):
        _decode_snapshot(json.dumps(envelope))


def test_snapshot_serializer_rejects_negative_journal_sequence(tmp_path):
    from gaifia.core import CognitiveStore
    from gaifia.persistent_store import _snapshot_for_store
    with pytest.raises(GaifiaError):
        _snapshot_for_store(CognitiveStore(), -1)
