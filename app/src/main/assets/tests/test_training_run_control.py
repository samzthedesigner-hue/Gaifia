import json, os
import pytest
from gaifia.training_run_control import RunControlError, TrainingProcessLock, RunCheckpoint

def test_process_lock_excludes_second_process_and_releases(tmp_path):
    path=tmp_path/"training.lock"
    with TrainingProcessLock(path):
        with pytest.raises(RunControlError,match="another training process"):
            TrainingProcessLock(path).acquire()
    # Keep the inode stable: unlinking after unlock can split concurrent lockers.
    assert path.exists()
    with TrainingProcessLock(path):
        assert json.loads(path.read_text())["pid"] == os.getpid()

def test_process_lock_recovers_after_dead_owner_metadata(tmp_path):
    path=tmp_path/"training.lock"
    path.write_text(json.dumps({"pid":99999999,"token":"stale"}))
    with TrainingProcessLock(path):
        current=json.loads(path.read_text())
        assert current["pid"]==os.getpid()
        assert current["token"]!="stale"
    # Kernel flock ownership is released at process exit even if metadata remains.
    assert path.exists()

def test_checkpoint_is_manifest_bound_and_monotonic(tmp_path):
    checkpoint=RunCheckpoint(tmp_path/"checkpoint.json",{"revision":"abc","seed":7})
    first=checkpoint.save(cursor=1,phase="acquisition",status="paused")
    second=checkpoint.save(cursor=2,phase="guided",status="running")
    assert second["sequence"]==first["sequence"]+1
    with pytest.raises(RunControlError,match="backwards"):
        checkpoint.save(cursor=1,phase="guided",status="running")
    with pytest.raises(RunControlError,match="different run manifest"):
        RunCheckpoint(tmp_path/"checkpoint.json",{"revision":"changed","seed":7}).load()

def test_checkpoint_rejects_tampering(tmp_path):
    path=tmp_path/"checkpoint.json"
    cp=RunCheckpoint(path,{"revision":"abc"})
    cp.save(cursor=1,phase="acquisition",status="paused")
    raw=json.loads(path.read_text()); raw["cursor"]=99
    path.write_text(json.dumps(raw))
    with pytest.raises(RunControlError,match="digest mismatch"):
        cp.load()

def test_checkpoint_rejects_invalid_phase_status_and_cursor(tmp_path):
    cp=RunCheckpoint(tmp_path/"checkpoint.json",{"revision":"abc"})
    with pytest.raises(RunControlError): cp.save(cursor=-1,phase="acquisition",status="paused")
    with pytest.raises(RunControlError): cp.save(cursor=0,phase="unknown",status="paused")
    with pytest.raises(RunControlError): cp.save(cursor=0,phase="acquisition",status="unknown")
