from gaifia.core import Provenance
from gaifia.language_learning import learn_language_construction, parse_with_learned_constructions
from gaifia.persistent_store import PersistentCognitiveStore


def _examples():
    rows=[
        ("e1","g1","Birds eat seeds.",{"subject":[0,5],"relation":[6,9],"object":[10,15]}),
        ("e2","g2","Plants absorb sunlight.",{"subject":[0,6],"relation":[7,13],"object":[14,22]}),
        ("e3","g3","Children read books.",{"subject":[0,8],"relation":[9,13],"object":[14,19]}),
        ("e4","g4","Robots move objects.",{"subject":[0,6],"relation":[7,11],"object":[12,19]}),
    ]
    return [{"experience_id":eid,"group_id":group,"text":text,"spans":spans,
             "speech_act":"statement","polarity":True}
            for eid,group,text,spans in rows]


def test_group_disjoint_language_construction_learns_open_slots_and_transfers(tmp_path):
    store=PersistentCognitiveStore(tmp_path/"memory.json")
    result=learn_language_construction("simple-transitive",_examples(),store,
        Provenance("language-fixture","synthetic",revision="1"))
    assert result.status=="learned",result
    assert len(result.training_examples)>=2
    assert len(result.validation_examples)>=1
    parsed=parse_with_learned_constructions("Dolphins chase fish.",store)
    assert parsed["status"]=="parsed"
    assert parsed["meaning"]["slots"]=={
        "subject":"dolphins","relation":"chase","object":"fish"
    }


def test_language_construction_rejects_conflicting_templates(tmp_path):
    rows=_examples()
    rows[-1]["text"]="Robots move objects quickly."
    rows[-1]["spans"]={"subject":[0,6],"relation":[7,11],"object":[12,19]}
    store=PersistentCognitiveStore(tmp_path/"memory.json")
    result=learn_language_construction("simple-transitive",rows,store,
        Provenance("language-fixture","synthetic",revision="1"))
    assert result.status in {"rejected","not_learned"}
    assert not store.records()


def test_ambiguous_learned_templates_abstain_instead_of_guessing(tmp_path):
    store=PersistentCognitiveStore(tmp_path/"memory.json")
    rows=_examples()
    learn_language_construction("transitive-a",rows,store,
        Provenance("language-a","synthetic",revision="1"))
    learn_language_construction("transitive-b",rows,store,
        Provenance("language-b","synthetic",revision="1"))
    result=parse_with_learned_constructions("Dolphins chase fish.",store)
    assert result["status"]=="ambiguous"
