import json

from gaifia.developmental_curriculum import STAGE_MODULES, run_g35_g53
from gaifia.persistent_store import PersistentCognitiveStore


def test_complete_g35_g53_developmental_curriculum_acceptance(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "cognitive-state.json")
    report = run_g35_g53(store, state_dir=tmp_path)
    expected = {f"G{number}" for number in range(35, 54)}
    assert set(STAGE_MODULES) == expected
    assert report["target"] == "G35-G53"
    assert report["stage_count"] == 19
    failed={stage:store.get("developmental-stage:"+stage).payload.get("result")
            for stage,row in report["stages"].items() if row["status"]!="passed"}
    assert report["all_stages_passed"], json.dumps(failed,default=str,sort_keys=True)
    assert report["passed_count"] == 19
    assert all(report["stages"][stage]["status"] == "passed" for stage in expected)
    assert (tmp_path / "developmental-curriculum-g35-g53.json").is_file()


def test_g35_g53_curriculum_reuses_only_passed_revision_checkpoints(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "cognitive-state.json")
    first = run_g35_g53(store, state_dir=tmp_path)
    second = run_g35_g53(store, state_dir=tmp_path)
    assert first["all_stages_passed"], first["stages"]
    assert second["all_stages_passed"], second["stages"]
    assert all(second["stages"][stage].get("reused_checkpoint") is True
               for stage in second["stages"])
