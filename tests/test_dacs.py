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
