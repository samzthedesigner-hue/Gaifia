import hashlib

from gaifia.core import Provenance
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.representation_learning import learn_representation


def test_representation_learning_keeps_final_test_sealed_and_records_digest(tmp_path):
    groups=[f"entity-group-{i}" for i in range(20)]
    ranked=sorted(groups,key=lambda key:hashlib.sha256(key.encode()).hexdigest())
    rows=[]
    for rank,group in enumerate(ranked):
        label=(rank%2)==0
        rows.append({"experience_id":f"e-{rank}","group_id":group,
            "entity_id":f"entity-{rank}","label":label,
            "features":{"score":10 if label else 0,"baseline":1},
            "source_locator":f"examples.jsonl#L{rank+1}"})
    store=PersistentCognitiveStore(tmp_path/"state.json")
    result=learn_representation("score-concept",rows,store,
        Provenance("representation-fixture","synthetic",revision="1"))
    assert result["status"]=="learned",result
    record=store.get(result["record_id"])
    assert record is not None
    assert record.payload["final_test_sealed"] is True
    assert record.payload["final_test_used_for_selection"] is False
    assert record.payload["final_test_digest"]
    assert record.payload["total"]>0
