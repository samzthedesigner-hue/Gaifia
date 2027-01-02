import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from phone_training import train_remote_dataset


class FakeResponse:
    def __init__(self, payload):
        self.raw = json.dumps(payload).encode("utf-8")
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, size=-1): return self.raw[:size]


def test_remote_provider_slice_trains_without_persisting_corpus(tmp_path):
    revision = "a" * 40
    calls = []
    def fake_open(request, timeout):
        url = request.full_url
        calls.append(url)
        if "/api/datasets/" in url:
            return FakeResponse({"id": "owner/sample", "sha": revision,
                                 "cardData": {"license": "cc0-1.0"}})
        query = parse_qs(urlparse(url).query)
        offset = int(query["offset"][0])
        length = int(query["length"][0])
        rows = []
        for i in range(offset, min(offset + length, 8)):
            content = json.dumps({
                "task_type": "arithmetic", "task_id": "addition-task",
                "x": i + 1, "y": 2, "output": i + 3,
            }, sort_keys=True)
            rows.append({"row": {
                "experience_id": f"exp-{i}",
                "group_id": f"group-{i}",
                "content": content,
                "source_locator": f"rows/{i}",
            }})
        return FakeResponse({"rows": rows, "num_rows_total": 8})

    with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
        result = json.loads(train_remote_dataset(
            str(tmp_path), "owner/sample", revision, "default", "train",
            "mathematics", "Test Creator", "CC0-1.0",
            "https://creativecommons.org/publicdomain/zero/1.0/",
            0.9, "Reviewed synthetic structured examples", True,
            max_records=8, page_size=4, max_episodes=10,
        ))

    assert result["remote_stream"]["persisted_corpus"] is False
    assert result["remote_stream"]["rows_received"] == 8
    assert result["remote_stream"]["review_record"]["rights_approved"] is True
    assert result["remote_stream"]["review_record"]["authentication"].startswith("explicit_device_owner")
    assert result["remote_stream"]["checkpoint_advanced"] is True, result
    assert result["remote_stream"]["next_offset"] == 8
    assert result["status"] == "complete"
    assert any("/rows?" in url for url in calls)
    assert not (tmp_path / "datasets").exists()
    checkpoint_files = list((tmp_path / "remote-stream-checkpoints").glob("*.json"))
    assert len(checkpoint_files) == 1
    checkpoint = json.loads(checkpoint_files[0].read_text(encoding="utf-8"))
    assert checkpoint["next_offset"] == 8
    assert "content" not in checkpoint and "rows" not in checkpoint


def test_remote_training_requires_explicit_review(tmp_path):
    try:
        train_remote_dataset(
            str(tmp_path), "owner/sample", "a" * 40, "default", "train",
            "mathematics", "Creator", "CC0-1.0",
            "https://creativecommons.org/publicdomain/zero/1.0/",
            0.9, "review", False,
        )
    except ValueError as exc:
        assert "explicit safety" in str(exc)
    else:
        raise AssertionError("unreviewed remote dataset must be rejected")

def test_remote_language_adapter_trains_directly_from_bounded_provider_rows(tmp_path):
    revision = "b" * 40
    utterances = ["cats are animals", "dogs are animals",
                  "birds are animals", "fish are animals"]
    def fake_open(request, timeout):
        url = request.full_url
        if "/api/datasets/" in url:
            return FakeResponse({"id": "owner/language", "sha": revision,
                                 "cardData": {"license": "cc0-1.0"}})
        rows = []
        for i, utterance in enumerate(utterances, 1):
            content = json.dumps({
                "task_type": "language_construction", "task_id": "simple-relations",
                "utterance": utterance, "construction": "relational-proposition",
                "speech_act": "statement", "task_family": "learn",
                "subject": utterance.split()[0], "relation": "are",
                "object": " ".join(utterance.split()[2:]), "polarity": True,
                "question_kind": None, "target": None, "action": None,
            }, sort_keys=True)
            rows.append({"row": {
                "experience_id": f"lang-{i}", "group_id": f"lang-group-{i}",
                "content": content, "source_locator": f"rows/{i}",
            }})
        return FakeResponse({"rows": rows, "num_rows_total": len(rows)})

    with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
        result = json.loads(train_remote_dataset(
            str(tmp_path), "owner/language", revision, "default", "train",
            "languages", "Test Creator", "CC0-1.0",
            "https://creativecommons.org/publicdomain/zero/1.0/",
            0.9, "Reviewed controlled grammar examples", True,
            max_records=4, page_size=4, max_episodes=1,
        ))
    assert result["status"] == "auxiliary_adapters_complete"
    assert result["validated_tasks"] == 1
    assert result["remote_stream"]["checkpoint_advanced"] is True
    assert result["remote_stream"]["persisted_corpus"] is False
    assert not (tmp_path / "datasets").exists()



def test_remote_python_structure_adapter_uses_static_ast_without_execution(tmp_path):
    revision = "c" * 40
    def fake_open(request, timeout):
        url = request.full_url
        if "/api/datasets/" in url:
            return FakeResponse({"id": "owner/python-shapes", "sha": revision,
                                 "cardData": {"license": "cc0-1.0"}})
        rows = []
        for i in range(1, 5):
            content = json.dumps({
                "task_type": "python_structure", "task_id": "function-shape",
                "source": f"def f{i}():\n    return {i}\n",
                "expected": {"node_count": 5, "function_count": 1,
                    "class_count": 0, "call_count": 0,
                    "loop_count": 0, "conditional_count": 0},
            }, sort_keys=True)
            rows.append({"row": {
                "experience_id": f"py-{i}", "group_id": f"py-group-{i}",
                "content": content, "source_locator": f"rows/{i}",
            }})
        return FakeResponse({"rows": rows, "num_rows_total": len(rows)})

    with patch("gaifia.remote_dataset_stream.urlopen", side_effect=fake_open):
        result = json.loads(train_remote_dataset(
            str(tmp_path), "owner/python-shapes", revision, "default", "train",
            "programming", "Test Creator", "CC0-1.0",
            "https://creativecommons.org/publicdomain/zero/1.0/",
            0.9, "Reviewed static Python syntax examples", True,
            max_records=4, page_size=4, max_episodes=1,
        ))
    assert result["status"] == "auxiliary_adapters_complete"
    assert result["validated_tasks"] == 1
    assert result["remote_stream"]["checkpoint_advanced"] is True
    assert result["remote_stream"]["persisted_corpus"] is False
    assert not (tmp_path / "datasets").exists()




def test_remote_source_adapter_rejects_raw_stream_over_16_mib_before_conversion(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import gaifia.remote_dataset_stream as remote

    revision = "d" * 40
    monkeypatch.setattr(remote,"inspect_huggingface_dataset",lambda *_args,**_kwargs:{
        "revision":revision,"license_id":"cc0-1.0","gated":False,"private":False,
    })
    def stream(_pin, **_kwargs):
        oversized_source = "x" * 900_000
        for index in range(19):
            yield {"row":{
                "task_id":f"large-{index}","text":"Oversized source task",
                "code":oversized_source,
                "test_list":["assert f(1) == 1"],
            }},SimpleNamespace(next_offset=index+1)
    monkeypatch.setattr(remote,"stream_huggingface_rows",stream)

    try:
        train_remote_dataset(
            str(tmp_path),"owner/large-programming",revision,"default","train",
            "programming","Dataset owner","CC0-1.0",
            "https://creativecommons.org/publicdomain/zero/1.0/",
            0.9,"Reviewed bounded test.",True,max_records=20,page_size=1,
            max_episodes=1,source_format="mbpp_programming_task",
        )
    except ValueError as exc:
        assert "16 MiB intake budget" in str(exc)
    else:
        raise AssertionError("raw provider intake above 16 MiB must be rejected")
    checkpoint_dir = tmp_path/"remote-stream-checkpoints"
    assert not checkpoint_dir.exists() or not list(checkpoint_dir.glob("*.json"))
