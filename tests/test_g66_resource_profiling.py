"""G66 raw resource profiling and calibration-boundary tests."""
from pathlib import Path
import tempfile
import unittest

from gaifia.core import GaifiaError
from gaifia.g66_resource_profiling import (
    ResourceMeter, summarize_resource_observations,
)


class G66ResourceProfilingTests(unittest.TestCase):
    def test_meter_records_raw_vector_and_process_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            state_file = Path(directory) / "state.json"
            meter = ResourceMeter(
                "obs-1", "reference-suite", "bench-v1", "commit-abc",
                "linux-x86_64", tracked_paths=(state_file,),
            ).start()
            meter.record_work(7)
            meter.record_dependency_checks(3)
            meter.record_validation_checks(5)
            state_file.write_text("x" * 128, encoding="utf-8")
            observation = meter.finish()
            self.assertEqual(observation.vector.work_units, 7)
            self.assertEqual(observation.vector.dependency_checks, 3)
            self.assertEqual(observation.vector.validation_checks, 5)
            self.assertEqual(observation.vector.durable_bytes, 128)
            self.assertGreaterEqual(observation.cpu_seconds, 0)
            self.assertGreaterEqual(observation.wall_seconds, 0)
            self.assertIsInstance(observation.measurement_complete, bool)

    def test_meter_rejects_counter_updates_outside_active_window(self):
        meter = ResourceMeter("obs", "bench", "v1", "sha", "device")
        with self.assertRaisesRegex(GaifiaError, "active"):
            meter.record_work(1)
        meter.start()
        meter.finish()
        with self.assertRaisesRegex(GaifiaError, "active"):
            meter.record_validation_checks(1)
        with self.assertRaisesRegex(GaifiaError, "finish only once"):
            meter.finish()

    def test_profile_summary_uses_repeated_raw_vectors_without_ccu_conversion(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            observations = []
            for index in range(3):
                meter = ResourceMeter(
                    f"obs-{index}", "reference-suite", "bench-v1", "commit-abc",
                    "linux-x86_64", tracked_paths=(path,),
                ).start()
                meter.record_work(index + 1)
                meter.record_dependency_checks(2)
                meter.record_validation_checks(4)
                path.write_text("x" * (100 + index), encoding="utf-8")
                observations.append(meter.finish())
            summary = summarize_resource_observations(observations)
            self.assertEqual(summary.sample_count, 3)
            self.assertEqual(summary.median_vector.work_units, 2)
            self.assertEqual(summary.minimum_vector.work_units, 1)
            self.assertEqual(summary.maximum_vector.work_units, 3)
            self.assertGreaterEqual(summary.p95_wall_seconds, summary.median_wall_seconds)
            self.assertEqual(len(summary.summary_digest), 64)
            self.assertFalse(hasattr(summary, "ccu_estimate"))

    def test_profile_rejects_mixed_device_or_revision_and_too_few_samples(self):
        observations = []
        for index in range(3):
            meter = ResourceMeter(
                f"obs-{index}", "reference-suite", "bench-v1", "commit-abc",
                "linux-x86_64",
            ).start()
            meter.record_work(1)
            observations.append(meter.finish())
        with self.assertRaisesRegex(GaifiaError, "at least three"):
            summarize_resource_observations(observations[:2])
        mixed = list(observations)
        mixed[-1] = ResourceMeter(
            "obs-other", "reference-suite", "bench-v1", "commit-abc",
            "android-arm64",
        ).start().finish()
        with self.assertRaisesRegex(GaifiaError, "share benchmark"):
            summarize_resource_observations(mixed)


if __name__ == "__main__":
    unittest.main()
