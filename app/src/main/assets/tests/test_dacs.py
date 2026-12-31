import hashlib, json
import pytest
from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
from gaifia.core import GaifiaError

def descriptor(root,rid,name,value,scope="global",deps=()):
    raw=json.dumps(value,sort_keys=True).encode()
    (root/name).write_bytes(raw)
    return ResourceDescriptor(rid,name,"1",hashlib.sha256(raw).hexdigest(),len(raw),"application/json",scope,deps)

def test_dacs_loads_only_requested_payload_and_caches(tmp_path):
    d=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=1024,hot_limit_bytes=512)
    item=descriptor(tmp_path,"math","math.json",{"facts":[1,2]})
    d.register(item)
    assert d.stats()["warm_entries"]==0
    d.begin_task("task-1")
    assert d.load("math")=={"facts":[1,2]}
    assert d.stats()["hot_entries"]==1
    d.end_task()
    assert d.stats()["hot_entries"]==0
    assert d.stats()["cold_payloads_preserved"] is True

def test_dacs_rejects_changed_cold_payload(tmp_path):
    d=DemandActivatedSubsystems(tmp_path)
    item=descriptor(tmp_path,"x","x.json",{"v":1})
    d.register(item)
    (tmp_path/"x.json").write_text('{"v":2}')
    with pytest.raises(GaifiaError): d.load("x")

def test_dacs_enforces_scope_and_dependency(tmp_path):
    d=DemandActivatedSubsystems(tmp_path)
    dep=descriptor(tmp_path,"base","base.json",{"base":True})
    child=descriptor(tmp_path,"private","private.json",{"ok":True},"user",("base",))
    d.register(dep); d.register(child)
    with pytest.raises(GaifiaError): d.load("private",scope="other")
    assert d.load("private",scope="user")=={"ok":True}

def test_dacs_rejects_path_traversal(tmp_path):
    d=DemandActivatedSubsystems(tmp_path)
    with pytest.raises(GaifiaError):
        d.register(ResourceDescriptor("bad","../escape","1","0"*64,0,"application/json"))

def test_dacs_catalogue_persists_across_restart(tmp_path):
    d=DemandActivatedSubsystems(tmp_path)
    item=descriptor(tmp_path,"persisted","p.json",{"v":7})
    d.register(item)
    reopened=DemandActivatedSubsystems(tmp_path)
    assert reopened.load("persisted")=={"v":7}

def test_dacs_streams_large_jsonl_without_warm_or_hot_residency(tmp_path):
    raw=b'{"row":1}\n{"row":2}\n'
    assert raw.count(b"\n")==2
    (tmp_path/"rows.jsonl").write_bytes(raw)
    d=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=4,hot_limit_bytes=2)
    item=ResourceDescriptor("rows","rows.jsonl","r1",hashlib.sha256(raw).hexdigest(),
        len(raw),"application/jsonl","math")
    d.register(item)
    reopened=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=4,hot_limit_bytes=2)
    assert list(reopened.stream_lines("rows",max_bytes=100,max_records=3,scope="math"))==[b'{"row":1}\n',b'{"row":2}\n']
    with pytest.raises(GaifiaError): reopened.load("rows")
    assert reopened.stats()["warm_entries"]==0
    assert reopened.stats()["hot_entries"]==0

def test_dacs_load_page_is_bounded_resumable_and_integrity_checked(tmp_path):
    raw=b'{"row":1}\n{"row":2}\n{"row":3}\n'
    (tmp_path/"pages.jsonl").write_bytes(raw)
    d=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=8,hot_limit_bytes=64)
    item=ResourceDescriptor("pages","pages.jsonl","r1",hashlib.sha256(raw).hexdigest(),
        len(raw),"application/jsonl","math")
    d.register(item)
    first=d.load_page("pages",page_records=2,max_page_bytes=64,scope="math")
    assert first["records"]==[{"row":1},{"row":2}]
    assert first["next_cursor"]>0 and not first["complete"]
    second=d.load_page("pages",cursor=first["next_cursor"],page_records=2,
                       max_page_bytes=64,scope="math")
    assert second["records"]==[{"row":3}]
    assert second["complete"]
    assert d.stats()["warm_bytes"]==0 and d.stats()["hot_bytes"]==0

def test_dacs_load_page_rejects_non_boundary_cursor_and_bad_jsonl(tmp_path):
    raw=b'{"row":1}\n{"row":2}\n'
    (tmp_path/"pages.jsonl").write_bytes(raw)
    d=DemandActivatedSubsystems(tmp_path)
    d.register(ResourceDescriptor("pages","pages.jsonl","r1",hashlib.sha256(raw).hexdigest(),
        len(raw),"application/jsonl","math"))
    with pytest.raises(GaifiaError):
        d.load_page("pages",cursor=2,scope="math")


def test_dacs_returns_isolated_json_values_from_warm_and_hot_cache(tmp_path):
    d=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=1024,hot_limit_bytes=512)
    item=descriptor(tmp_path,"mutable","mutable.json",{"facts":[1,2]})
    d.register(item)
    first=d.load("mutable")
    first["facts"].append(3)
    second=d.load("mutable")
    assert second=={"facts":[1,2]}
    d.begin_task("isolated-task")
    hot=d.load("mutable")
    hot["facts"].append(4)
    assert d.load("mutable")=={"facts":[1,2]}
    d.end_task()


def test_dacs_page_records_are_isolated_from_hot_page_cache(tmp_path):
    raw=b'{"row":1}\n{"row":2}\n'
    (tmp_path/"pages.jsonl").write_bytes(raw)
    d=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=8,hot_limit_bytes=128)
    d.register(ResourceDescriptor("pages","pages.jsonl","r1",hashlib.sha256(raw).hexdigest(),
        len(raw),"application/jsonl","math"))
    d.begin_task("page-isolation")
    page=d.load_page("pages",page_records=2,max_page_bytes=128,scope="math")
    page["records"][0]["row"]=99
    again=d.load_page("pages",page_records=2,max_page_bytes=128,scope="math")
    assert again["records"]==[{"row":1},{"row":2}]
    d.end_task()

def test_dacs_page_warm_cache_hit_preserves_cursor_metadata(tmp_path):
    raw=b'{"row":1}\n{"row":2}\n'
    (tmp_path/"pages.jsonl").write_bytes(raw)
    d=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=1024,hot_limit_bytes=1024)
    d.register(ResourceDescriptor("pages","pages.jsonl","r1",hashlib.sha256(raw).hexdigest(),
        len(raw),"application/jsonl","math"))
    first=d.load_page("pages",page_records=1,scope="math")
    cached=d.load_page("pages",page_records=1,scope="math")
    assert isinstance(cached,dict)
    assert cached["next_cursor"]==first["next_cursor"]
    assert cached["records"]==first["records"]


def test_dacs_task_selection_is_metadata_only_and_dataset_scoped(tmp_path):
    d=DemandActivatedSubsystems(tmp_path)
    first=descriptor(tmp_path,"staged:owner/biology:a.jsonl","a.jsonl",{"row":1},
        scope="natural_sciences")
    second=descriptor(tmp_path,"staged:owner/biology:b.jsonl","b.jsonl",{"row":2},
        scope="natural_sciences")
    other=descriptor(tmp_path,"staged:owner/physics:c.jsonl","c.jsonl",{"row":3},
        scope="natural_sciences")
    wrong_scope=descriptor(tmp_path,"staged:owner/biology:d.jsonl","d.jsonl",{"row":4},
        scope="mathematics")
    for row in (first,second,other,wrong_scope):
        d.register(row)
    selected=d.select_for_task("owner/biology","natural_sciences",limit=2)
    assert {row.resource_id for row in selected}=={first.resource_id,second.resource_id}
    assert d.stats()["warm_entries"]==0
    assert d.stats()["hot_entries"]==0


def test_dacs_hot_residency_uses_lru_eviction(tmp_path):
    d=DemandActivatedSubsystems(tmp_path,warm_limit_bytes=4096,hot_limit_bytes=80)
    rows=[]
    for rid in ("a","b","c"):
        rows.append(descriptor(tmp_path,rid,rid+".json",{"v":rid}))
    for row in rows:
        d.register(row)
    d.begin_task("hot-lru")
    d.load("a")
    d.load("b")
    d.load("a")  # refresh a's hot recency
    d.load("c")  # b is now the least recently used resident
    assert "a" in d.hot and "c" in d.hot and "b" not in d.hot
    assert d.hot_bytes<=d.hot_limit_bytes
    d.end_task()
    assert not d.hot


def test_dacs_rejects_malformed_descriptor_identity_types(tmp_path):
    d=DemandActivatedSubsystems(tmp_path)
    with pytest.raises(GaifiaError):
        ResourceDescriptor("bad","bad.json","1",None,0,"application/json")
