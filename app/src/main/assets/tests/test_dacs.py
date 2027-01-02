import hashlib, json
from concurrent.futures import ThreadPoolExecutor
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


def test_dacs_stream_rejects_oversized_line_with_bounded_read(tmp_path):
    raw=b'{"ok":true}\n' + b'x'*4096 + b'\n'
    (tmp_path/"bounded.jsonl").write_bytes(raw)
    d=DemandActivatedSubsystems(tmp_path)
    d.register(ResourceDescriptor("bounded","bounded.jsonl","1",
        hashlib.sha256(raw).hexdigest(),len(raw),"application/jsonl"))
    stream=d.stream_lines("bounded",max_bytes=8192,max_records=10,max_line_bytes=128)
    assert next(stream)==b'{"ok":true}\n'
    with pytest.raises(GaifiaError,match="line budget"):
        next(stream)


def test_dacs_task_scope_releases_hot_resources_after_exception(tmp_path):
    d = DemandActivatedSubsystems(tmp_path, warm_limit_bytes=1024, hot_limit_bytes=512)
    d.register(descriptor(tmp_path, "math", "math.json", {"facts": [1, 2]}))
    with pytest.raises(RuntimeError, match="cancelled"):
        with d.task_scope("cancelled-task"):
            assert d.load("math") == {"facts": [1, 2]}
            assert d.stats()["active_task"] == "cancelled-task"
            raise RuntimeError("cancelled")
    stats = d.stats()
    assert stats["active_task"] is None
    assert stats["hot_entries"] == 0
    assert stats["hot_bytes"] == 0
    assert stats["task_loaded_resources"] == 0
    assert stats["cold_payloads_preserved"] is True


def test_dacs_serializes_concurrent_load_and_preserves_residency_accounting(tmp_path):
    d = DemandActivatedSubsystems(tmp_path, warm_limit_bytes=4096, hot_limit_bytes=2048)
    d.register(descriptor(tmp_path, "shared", "shared.json", {"items": list(range(50))}))
    with d.task_scope("parallel-read"):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: d.load("shared"), range(64)))
        assert all(row == {"items": list(range(50))} for row in results)
        stats = d.stats()
        assert stats["hot_entries"] == 1
        assert stats["task_loaded_resources"] == 1
        assert stats["task_bytes"] == d.catalogue["shared"].byte_size
    assert d.stats()["active_task"] is None
    assert d.stats()["hot_entries"] == 0


def test_dacs_only_one_concurrent_task_can_own_residency(tmp_path):
    from threading import Barrier
    d = DemandActivatedSubsystems(tmp_path)
    barrier = Barrier(2)
    def begin(task_id):
        barrier.wait()
        try:
            d.begin_task(task_id)
            return "started"
        except GaifiaError:
            return "rejected"
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(begin, ("task-a", "task-b")))
    assert sorted(outcomes) == ["rejected", "started"]
    d.end_task()


def test_dacs_eviction_and_cold_reload_do_not_remove_durable_learned_memory(tmp_path):
    from gaifia.native_memory import NativeCognitiveMemory
    from gaifia.persistent_store import PersistentCognitiveStore

    resource_root = tmp_path / "resources"
    resource_root.mkdir()
    resource = {
        "concept": "water_cycle",
        "content": "Water evaporates, condenses into clouds, and returns as precipitation.",
    }
    dacs = DemandActivatedSubsystems(resource_root, warm_limit_bytes=4096, hot_limit_bytes=2048)
    dacs.register(descriptor(resource_root, "water-cycle", "water.json", resource))
    memory_path = tmp_path / "cognitive-state.json"
    store = PersistentCognitiveStore(memory_path)
    memory = NativeCognitiveMemory(store)

    with dacs.task_scope("learn-water-cycle"):
        loaded = dacs.load("water-cycle")
        memory.learn(
            loaded["content"], source_id="water-cycle", source_kind="reviewed_resource",
            record_id="memory:water-cycle",
            tags=("science", "water_cycle"),
        )
        assert dacs.stats()["hot_entries"] == 1

    assert dacs.stats()["hot_entries"] == 0
    assert dacs.stats()["cold_payloads_preserved"] is True

    reopened_dacs = DemandActivatedSubsystems(
        resource_root, warm_limit_bytes=4096, hot_limit_bytes=2048,
    )
    with reopened_dacs.task_scope("reload-water-cycle"):
        assert reopened_dacs.load("water-cycle") == resource
    reopened_memory = NativeCognitiveMemory(PersistentCognitiveStore(memory_path))
    recalled = reopened_memory.recall("water evaporates condensation precipitation")
    assert [row.record_id for row in recalled] == ["memory:water-cycle"]
