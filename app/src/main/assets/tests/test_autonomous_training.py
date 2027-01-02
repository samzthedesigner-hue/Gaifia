"""G86 autonomous training campaign orchestration tests."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import tempfile
import unittest

from gaifia.autonomous_training import (
    AutonomousTrainingCampaign, CampaignError, CampaignPolicy, StageOutcome, TrainingWindow,
)
from gaifia.g55_training_contract import GateEvidence, GateStatus, gate_by_id


def outcome(stage, seconds=600, passed=True, progress_state=None):
    gate_ids = {"D0": "D0_FOUNDATION", "D1": "D1_GUIDED", "D2": "D2_PREFERENCE",
                "D3": "D3_POST", "D4": "D4_CONTINUAL", "D5": "D5_QUALIFICATION"}
    gate = gate_by_id(gate_ids[stage])
    metrics = {name: .8 for name in gate.required_metrics}
    metrics["active_seconds"] = seconds
    evidence = GateEvidence(
        gate.gate_id, GateStatus.PASSED if passed else GateStatus.FAILED,
        metrics, max(10, gate.minimum_examples), "c" * 64, True, "b" * 64,
    )
    return StageOutcome(stage, "a" * 64, evidence, {"active_seconds": seconds},
                        {"stage": stage}, "" if passed else "held-out gate blocked",
                        progress_state or {})


class G86Tests(unittest.TestCase):
    def policy(self, **kw):
        return CampaignPolicy("g86-test", "Africa/Lagos",
                              (TrainingWindow(0, 1440 - 1),), **kw)

    def test_40_20_cycle_survives_restart_and_blocks_training_during_rest(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "campaign.json"
            p = self.policy()
            c = AutonomousTrainingCampaign(p, path, ("D0", "D1", "D2", "D3", "D4", "D5"))
            now = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
            for _ in range(3):
                self.assertEqual(c.advance(lambda s, r, st: outcome(s), lambda _: True, now=now), "ready")
            self.assertEqual(c.advance(lambda s, r, st: outcome(s), lambda _: True, now=now), "resting")
            resumed = AutonomousTrainingCampaign(p, path, ("D0", "D1", "D2", "D3", "D4", "D5"))
            calls = []
            self.assertEqual(resumed.advance(lambda *args: calls.append(args), lambda _: True,
                                             now=now + timedelta(minutes=10)), "resting")
            self.assertEqual(calls, [])
            self.assertEqual(resumed.advance(lambda s, r, st: outcome(s), lambda _: True,
                                             now=now + timedelta(minutes=20)), "ready")


    def test_thermal_event_enforces_25_minute_recovery_then_repeats_45_20(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "campaign.json"
            p = self.policy(max_stage_attempts=8)
            c = AutonomousTrainingCampaign(p, path, ("D0", "D1"))
            start = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
            self.assertEqual(c.advance(
                lambda s, r, st: outcome(s, seconds=600, passed=False,
                                         progress_state={"episode_cursor": 7}),
                lambda _: True, now=start), "ready")
            self.assertEqual(c.notify_thermal_throttle(now=start + timedelta(minutes=10)), "thermal_recovery")
            resumed = AutonomousTrainingCampaign(p, path, ("D0", "D1"))
            calls = []
            def runner(stage, remaining, state):
                calls.append((remaining, state.get("__gaifia_stage_progress__")))
                return outcome(stage, seconds=2700, passed=False,
                               progress_state={"episode_cursor": 8})
            self.assertEqual(resumed.advance(runner, lambda _: True,
                now=start + timedelta(minutes=34, seconds=59)), "thermal_recovery")
            self.assertEqual(calls, [])
            self.assertEqual(resumed.advance(runner, lambda _: True,
                now=start + timedelta(minutes=35)), "resting")
            self.assertEqual(calls[0][0], 2700)
            self.assertEqual(calls[0][1], {"episode_cursor": 7})
            self.assertEqual(resumed.snapshot()["thermal_mode"], True)
            self.assertEqual(resumed.advance(runner, lambda _: True,
                now=start + timedelta(minutes=54, seconds=59)), "resting")
            self.assertEqual(resumed.advance(runner, lambda _: True,
                now=start + timedelta(minutes=55)), "resting")
            self.assertEqual(calls[1][0], 2700)
            self.assertEqual(calls[1][1], {"episode_cursor": 8})

    def test_thermal_policy_cannot_be_shortened(self):
        with self.assertRaisesRegex(CampaignError, "thermal policy"):
            CampaignPolicy("bad-thermal", "Africa/Lagos",
                (TrainingWindow(0, 1439),), thermal_recovery_seconds=1200)

    def test_window_enforcement_and_overnight_windows(self):
        with tempfile.TemporaryDirectory() as d:
            p = CampaignPolicy("night", "Africa/Lagos",
                               (TrainingWindow(22 * 60, 2 * 60, (4,)),))
            c = AutonomousTrainingCampaign(p, Path(d) / "state.json", ("D0", "D1", "D2"))
            self.assertEqual(c.advance(lambda s, r, st: outcome(s), lambda _: True,
                                       now=datetime(2027, 1, 1, 22, 0, tzinfo=timezone.utc)), "ready")
            self.assertEqual(c.advance(lambda s, r, st: outcome(s), lambda _: True,
                                       now=datetime(2027, 1, 2, 0, 0, tzinfo=timezone.utc)), "ready")
            self.assertEqual(c.advance(lambda s, r, st: outcome(s), lambda _: True,
                                       now=datetime(2027, 1, 2, 3, 0, tzinfo=timezone.utc)), "scheduled_pause")


    def test_training_window_closure_preserves_exact_stage_progress(self):
        with tempfile.TemporaryDirectory() as d:
            p = CampaignPolicy("window-resume", "Africa/Lagos", (
                TrainingWindow(600, 610), TrainingWindow(620, 630)))
            path = Path(d) / "campaign.json"
            c = AutonomousTrainingCampaign(p, path, ("D0",))
            first = datetime(2027, 1, 1, 9, 0, tzinfo=timezone.utc)
            self.assertEqual(c.advance(
                lambda stage, remaining, state: outcome(stage, seconds=300,
                    passed=False, progress_state={"record_cursor": 19}),
                lambda _: True, now=first), "ready")
            self.assertEqual(c.advance(lambda *args: self.fail("must not train outside window"),
                lambda _: True, now=first + timedelta(minutes=11)), "scheduled_pause")
            resumed = AutonomousTrainingCampaign(p, path, ("D0",))
            seen = []
            self.assertEqual(resumed.advance(
                lambda stage, remaining, state: (
                    seen.append(state["__gaifia_stage_progress__"]) or
                    outcome(stage, seconds=300, passed=False,
                            progress_state={"record_cursor": 20})),
                lambda _: True, now=first + timedelta(minutes=20)), "ready")
            self.assertEqual(seen, [{"record_cursor": 19}])

    def test_corrupt_checkpoint_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.json"
            c = AutonomousTrainingCampaign(self.policy(), path, ("D0",))
            path.write_text('{"schema":1,"payload":{"broken":true},"digest":"bad"}')
            with self.assertRaisesRegex(CampaignError, "integrity"):
                AutonomousTrainingCampaign(self.policy(), path, ("D0",))

    def test_policy_change_rejected_on_resume(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.json"
            AutonomousTrainingCampaign(self.policy(), path, ("D0",))
            changed = CampaignPolicy("g86-test", "Africa/Lagos",
                                     (TrainingWindow(60, 1439),))
            with self.assertRaisesRegex(CampaignError, "policy changed"):
                AutonomousTrainingCampaign(changed, path, ("D0",))

    def test_tuning_is_bounded_and_canary_gated(self):
        with tempfile.TemporaryDirectory() as d:
            c = AutonomousTrainingCampaign(self.policy(), Path(d) / "state.json", ("D0",))
            self.assertFalse(c.propose_tuning("candidate_width", 4, 5, 1, 8, lambda _: False))
            self.assertTrue(c.propose_tuning("candidate_width", 4, 6, 1, 8, lambda _: True))
            with self.assertRaisesRegex(CampaignError, "bounds"):
                c.propose_tuning("candidate_width", 4, 9, 1, 8, lambda _: True)

    def test_stage_failure_retries_then_fails_safe(self):
        with tempfile.TemporaryDirectory() as d:
            c = AutonomousTrainingCampaign(self.policy(max_stage_attempts=2),
                                           Path(d) / "state.json", ("D0",))
            run = lambda s, r, st: outcome(s, passed=False)
            self.assertEqual(c.advance(run, lambda _: True,
                                       now=datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)), "ready")
            self.assertEqual(c.snapshot()["candidate_state"], {})
            self.assertEqual(c.advance(run, lambda _: True,
                                       now=datetime(2027, 1, 1, 10, 1, tzinfo=timezone.utc)), "failed_safe")

    def test_production_qualification_is_required(self):
        with tempfile.TemporaryDirectory() as d:
            c = AutonomousTrainingCampaign(self.policy(), Path(d) / "state.json", ("D0",))
            c.advance(lambda s, r, st: outcome(s), lambda _: False,
                      now=datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc))
            self.assertEqual(c.advance(lambda s, r, st: outcome(s), lambda _: False,
                                       now=datetime(2027, 1, 1, 10, 1, tzinfo=timezone.utc)), "failed_safe")


if __name__ == "__main__":
    unittest.main()
