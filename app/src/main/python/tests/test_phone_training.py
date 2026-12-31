"""Phone training integration: reviewed staged data reaches only registered learners."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
from gaifia.g25_curriculum import fingerprint_text
from phone_training import train_staged_dataset


class PhoneStagedTrainingTests(unittest.TestCase):
    def test_group_disjoint_arithmetic_dataset_trains_on_shared_phone_store(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            staged = state / "datasets" / "staged"
            staged.mkdir(parents=True)
            dataset_id = "fixture/arithmetic"
            filename = "arithmetic.jsonl"
            rows = []
            examples = [(2, 3), (4, 7), (8, 5), (11, 9),
                        (13, 17), (21, 34), (100, 37), (203, 19)]
            for index, (x, y) in enumerate(examples):
                content = json.dumps({"task_type": "arithmetic", "task_id": "addition",
                                      "x": x, "y": y, "output": x + y},
                                     sort_keys=True, separators=(",", ":"))
                rows.append(json.dumps({
                    "experience_id": f"example-{index}",
                    "dataset_id": dataset_id,
                    "domain": "mathematics",
                    "group_id": f"independent-problem-family-{index}",
                    "content": content,
                    "content_fingerprint": fingerprint_text(content),
                    "source_locator": f"fixture.jsonl#L{index + 1}",
                }, sort_keys=True, separators=(",", ":")))
            raw = ("\n".join(rows) + "\n").encode()
            target = staged / filename
            target.write_bytes(raw)
            (staged / "arithmetic.metadata.json").write_text(json.dumps({
                "dataset_id": dataset_id, "revision": "fixture-r1",
                "license": "CC0-1.0", "status": "eligible_staged_not_learned"
            }), encoding="utf-8")
            dacs = DemandActivatedSubsystems(state)
            dacs.register(ResourceDescriptor(
                "staged:" + dataset_id + ":" + filename,
                "datasets/staged/" + filename, "fixture-r1",
                hashlib.sha256(raw).hexdigest(), len(raw),
                "application/jsonl", "mathematics"
            ))
            result = json.loads(train_staged_dataset(
                str(state), dataset_id, filename, max_episodes=1
            ))
            self.assertEqual(result["status"], "complete", result)
            self.assertEqual(result["learned"], ["addition"])
            self.assertTrue((state / "cognitive-state.json").is_file())
            self.assertTrue((state / "external-sessions").is_dir())


if __name__ == "__main__":
    unittest.main()
