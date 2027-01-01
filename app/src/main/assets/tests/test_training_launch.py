"""Tests for the first-training launch contract and safe checkpoint resume."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gaifia.core import GaifiaError
from gaifia.training_launch import load_launch_profile, load_manifest, run_launch


class TrainingLaunchTests(unittest.TestCase):
    def manifest(self, folder: Path) -> Path:
        source = Path("curriculum/first_training_pilot.json").read_text(encoding="utf-8")
        path = folder / "manifest.json"
        path.write_text(source, encoding="utf-8")
        return path

    def test_approved_launch_profile_is_digest_pinned_and_bounded(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "profile.json"
            path.write_text(json.dumps({"schema": 1, "status": "approved", "profile_id": "cpu-pilot",
                "manifest": "curriculum/first_training_pilot.json", "expected_source": {"kind": "synthetic_generated", "license": "CC0-1.0", "revision": "1"}, "runtime": {"execution": "cpu", "pretrained_weights": False, "external_llm_core": False, "full_dataset_download": False}, "budgets": {
                    "max_episodes": 1, "max_steps": 500000, "max_candidates": 10000,
                    "max_records": 10000, "max_wall_seconds": 240, "max_memory_mb": 384}}))
            raw, digest = load_launch_profile(path)
            self.assertEqual(raw["profile_id"], "cpu-pilot")
            self.assertEqual(len(digest), 64)

    def test_launch_profile_rejects_path_traversal_and_missing_budgets(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "profile.json"
            path.write_text(json.dumps({"schema": 1, "status": "approved", "profile_id": "unsafe",
                "manifest": "../outside.json", "budgets": {}}))
            with self.assertRaisesRegex(GaifiaError, "repository-relative"):
                load_launch_profile(path)
    def test_manifest_has_provenance_license_and_disjoint_episodes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.manifest(Path(temp))
            raw, episodes, digest = load_manifest(path)
            self.assertEqual(raw["source"]["license"], "CC0-1.0")
            self.assertEqual(len(episodes), 3)
            self.assertEqual(len(digest), 64)
            for episode in episodes:
                train = {(x.x, x.y) for x in episode.training}
                valid = {(x.x, x.y) for x in episode.validation}
                self.assertTrue(train.isdisjoint(valid))

    def test_unapproved_or_unlicensed_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.manifest(Path(temp))
            raw = json.loads(path.read_text())
            raw["source"]["license"] = "unknown"
            path.write_text(json.dumps(raw))
            with self.assertRaises(GaifiaError):
                load_manifest(path)

    def test_bounded_run_resumes_and_records_checkpoint_digests(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = self.manifest(root)
            state = root / "state"
            first = run_launch(manifest, state, max_episodes=1, code_revision="test-sha")
            self.assertTrue(first["paused"])
            self.assertEqual(first["next_episode"], 1)
            self.assertEqual(len(first["memory_sha256"]), 64)
            run_checkpoint = json.loads((state / "run-checkpoint.json").read_text())
            self.assertEqual(run_checkpoint["cursor"], 1)
            self.assertEqual(run_checkpoint["status"], "paused")
            self.assertFalse((state / "training-process.lock").exists())
            self.assertIn("process_cpu_seconds", first["resource_metrics"])
            self.assertIn("peak_rss_bytes", first["resource_metrics"])
            second = run_launch(manifest, state, max_episodes=2, code_revision="test-sha")
            self.assertTrue(second["complete"])
            self.assertEqual(second["next_episode"], 3)
            self.assertEqual(len(second["learned"]), 3)
            metrics = (state / "training-metrics.jsonl").read_text().splitlines()
            self.assertEqual(len(metrics), 2)

    def test_cli_enforces_memory_ceiling_without_advancing_training(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = Path("curriculum/first_training_pilot.json").resolve()
            state = root / "state"
            completed = subprocess.run(
                [sys.executable, "-m", "gaifia.training_launch",
                 "--manifest", str(manifest), "--state-dir", str(state),
                 "--max-episodes", "0", "--max-memory-mb", "2048"],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            report = json.loads((state / "latest-training-report.json").read_text())
            self.assertTrue(report["paused"])
            self.assertEqual(report["next_episode"], 0)
            self.assertEqual(report["resource_metrics"]["memory_limit_mb"], 2048)

    def test_checkpoint_refuses_changed_source_revision(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = self.manifest(root)
            state = root / "state"
            run_launch(manifest, state, max_episodes=1, code_revision="revision-A")
            with self.assertRaisesRegex(GaifiaError, "lock mismatch"):
                run_launch(manifest, state, max_episodes=1, code_revision="revision-B")


if __name__ == "__main__":
    unittest.main()
