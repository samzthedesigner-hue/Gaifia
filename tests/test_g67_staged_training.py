"""G67 sequential D0-D5 orchestration, checkpoint and resume tests."""
from pathlib import Path
import tempfile
import unittest

from gaifia.core import GaifiaError, stable_digest
from gaifia.g55_training_contract import (
    DEFAULT_GATES, GateEvidence, GateStatus, TrainingStage,
)
from gaifia.g67_staged_training import (
    STAGE_ORDER, StageRunResult, StagedTrainingManifest,
    StagedTrainingOrchestrator, expected_stage_split_digest,
    combined_stage_split_digest,
)


def manifest():
    return StagedTrainingManifest(
        "run-d0-d5-test", "a" * 64, "learner-v1", "evaluator-v1",
        "b" * 64, {"teacher": "none", "mode": "bounded-development"},
        67,
        {"max_steps": 1000, "max_candidates": 100, "max_records": 1000,
         "max_wall_seconds": 30, "max_depth": 64},
        "c" * 64,
    )


def passing_evidence(stage):
    gate = next(item for item in DEFAULT_GATES if item.stage is stage)
    return GateEvidence(
        gate.gate_id, GateStatus.PASSED,
        {name: .95 for name in gate.required_metrics},
        max(10, gate.minimum_examples), "d" * 64, True,
        stable_digest({"gate": gate.gate_id, "stage": stage.value}),
    )


class G67StagedTrainingTests(unittest.TestCase):
    def runners(self, calls, failed_stage=None, interrupted_stage=None):
        result = {}
        for stage in STAGE_ORDER:
            def make(current):
                def run(context):
                    calls.append(("run", current))
                    if current is interrupted_stage:
                        raise RuntimeError("simulated process interruption")
                    evidence = passing_evidence(current)
                    if current is failed_stage:
                        evidence = GateEvidence(
                            evidence.gate_id, GateStatus.FAILED,
                            dict(evidence.metrics), evidence.examples_evaluated,
                            evidence.held_out_split_digest, True, evidence.report_digest,
                        )
                    candidate = stable_digest({
                        "stage": current.value,
                        "parent": context.parent_state_digest,
                        "manifest": context.manifest.digest,
                    })
                    return StageRunResult(candidate, evidence)
                return run
            result[stage] = make(stage)
        return result

    def test_manifest_binds_six_independent_immutable_stage_splits(self):
        supplied = {stage.value: stable_digest({"split": stage.value}) for stage in STAGE_ORDER}
        root_digest = combined_stage_split_digest(supplied)
        config = {"stage_split_manifest_digests": supplied, "mode": "multi-source"}
        multi = StagedTrainingManifest(
            "multi-source-run", "a" * 64, "learner-v1", "evaluator-v1",
            root_digest, config, 11,
            {"max_steps": 1000, "max_candidates": 100, "max_records": 1000,
             "max_wall_seconds": 30, "max_depth": 32},
            "c" * 64,
        )
        supplied[TrainingStage.GUIDED_COMPETENCE.value] = "f" * 64
        for stage in STAGE_ORDER:
            stage_manifest = multi.stage_manifest(stage, "c" * 64)
            self.assertEqual(
                expected_stage_split_digest(stage_manifest, stage),
                stable_digest({"split": stage.value}),
            )
        with self.assertRaises(TypeError):
            multi.configuration["stage_split_manifest_digests"][
                TrainingStage.GUIDED_COMPETENCE.value
            ] = "f" * 64

    def test_manifest_rejects_incomplete_or_mismatched_stage_split_map(self):
        incomplete = {stage.value: "d" * 64 for stage in STAGE_ORDER[:-1]}
        with self.assertRaisesRegex(GaifiaError, "complete split map"):
            combined_stage_split_digest(incomplete)
        complete = {stage.value: "d" * 64 for stage in STAGE_ORDER}
        with self.assertRaisesRegex(GaifiaError, "run split digest"):
            StagedTrainingManifest(
                "bad-multi-source-run", "a" * 64, "learner-v1", "evaluator-v1",
                "b" * 64, {"stage_split_manifest_digests": complete}, 11,
                {"max_steps": 100, "max_candidates": 10, "max_records": 100,
                 "max_wall_seconds": 5, "max_depth": 16}, "c" * 64,
            )

    def test_all_six_stages_run_sequentially_and_commit_only_after_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            commits = []
            def commit(stage, candidate, parent):
                calls.append(("commit", stage))
                commits.append((stage, candidate, parent))
                return candidate
            report = StagedTrainingOrchestrator(directory).run(
                manifest(), self.runners(calls), commit,
            )
            self.assertEqual(report.status, "complete")
            self.assertEqual(report.completed_stages, STAGE_ORDER)
            self.assertIsNone(report.next_stage)
            self.assertEqual([x[1] for x in calls if x[0] == "commit"], list(STAGE_ORDER))
            self.assertEqual(len(commits), 6)

    def test_multisource_orchestrator_rejects_gate_evidence_from_wrong_stage_split(self):
        stage_splits = {
            stage.value: stable_digest({"provider_split": stage.value})
            for stage in STAGE_ORDER
        }
        root = combined_stage_split_digest(stage_splits)
        run_manifest = StagedTrainingManifest(
            "multi-source-gate-binding", "a" * 64, "learner-v1", "evaluator-v1",
            root, {"stage_split_manifest_digests": stage_splits}, 5,
            {"max_steps": 100, "max_candidates": 10, "max_records": 100,
             "max_wall_seconds": 5, "max_depth": 16}, "c" * 64,
        )
        with tempfile.TemporaryDirectory() as directory:
            commits = []
            def wrong_runner(context):
                evidence = passing_evidence(context.stage)
                return StageRunResult(
                    stable_digest({"candidate": context.stage.value}),
                    evidence,
                )
            def commit(stage, candidate, parent):
                commits.append(stage)
                return candidate
            report = StagedTrainingOrchestrator(directory).run(
                run_manifest, {stage: wrong_runner for stage in STAGE_ORDER}, commit,
            )
            self.assertEqual(report.status, "paused")
            self.assertEqual(report.completed_stages, ())
            self.assertIn("not bound to its frozen stage-specific split", report.failure_reason)
            self.assertEqual(commits, [])

            def correct_runner(context):
                evidence = passing_evidence(context.stage)
                evidence = GateEvidence(
                    evidence.gate_id, evidence.status, dict(evidence.metrics),
                    evidence.examples_evaluated,
                    expected_stage_split_digest(context.manifest, context.stage),
                    evidence.hard_constraints_passed, evidence.report_digest,
                )
                return StageRunResult(
                    stable_digest({"candidate": context.stage.value}),
                    evidence,
                )
            resumed = StagedTrainingOrchestrator(directory).run(
                run_manifest, {stage: correct_runner for stage in STAGE_ORDER},
                commit, resume=True, max_stages=1,
            )
            self.assertEqual(resumed.status, "paused")
            self.assertEqual(resumed.completed_stages, (TrainingStage.FOUNDATIONAL_ACQUISITION,))
            self.assertEqual(commits, [TrainingStage.FOUNDATIONAL_ACQUISITION])

    def test_interrupted_pipeline_resumes_without_repeating_committed_stages(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            commits = []
            def commit(stage, candidate, parent):
                commits.append(stage)
                return candidate
            orchestrator = StagedTrainingOrchestrator(directory)
            first = orchestrator.run(
                manifest(), self.runners(calls), commit, max_stages=2,
            )
            self.assertEqual(first.status, "paused")
            self.assertEqual(first.completed_stages, STAGE_ORDER[:2])
            resumed = orchestrator.run(
                manifest(), self.runners(calls), commit, max_stages=4, resume=True,
            )
            self.assertEqual(resumed.status, "complete")
            self.assertEqual(resumed.completed_stages, STAGE_ORDER)
            self.assertEqual(commits, list(STAGE_ORDER))
            self.assertEqual(sum(1 for event, _ in calls if event == "run"), 6)

    def test_failed_gate_blocks_all_downstream_stages_and_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            commits = []
            def commit(stage, candidate, parent):
                commits.append(stage)
                return candidate
            report = StagedTrainingOrchestrator(directory).run(
                manifest(), self.runners(calls, failed_stage=TrainingStage.GUIDED_COMPETENCE),
                commit,
            )
            self.assertEqual(report.status, "failed")
            self.assertEqual(report.failed_stage, TrainingStage.GUIDED_COMPETENCE)
            self.assertEqual(report.completed_stages, (TrainingStage.FOUNDATIONAL_ACQUISITION,))
            self.assertEqual(commits, [TrainingStage.FOUNDATIONAL_ACQUISITION])
            self.assertNotIn(("run", TrainingStage.PREFERENCE_JUDGEMENT), calls)

    def test_resume_rejects_changed_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            def commit(stage, candidate, parent):
                return candidate
            orchestrator = StagedTrainingOrchestrator(directory)
            orchestrator.run(manifest(), self.runners(calls), commit, max_stages=1)
            changed = StagedTrainingManifest(
                "run-d0-d5-test", "a" * 64, "learner-v1", "evaluator-v1",
                "b" * 64, {"teacher": "none", "mode": "changed"},
                67,
                {"max_steps": 1000, "max_candidates": 100, "max_records": 1000,
                 "max_wall_seconds": 30, "max_depth": 64},
                "c" * 64,
            )
            with self.assertRaisesRegex(GaifiaError, "manifest changed"):
                orchestrator.run(changed, self.runners(calls), commit, resume=True)

    def test_interruption_does_not_advance_stage_and_can_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            commits = []
            def commit(stage, candidate, parent):
                commits.append(stage)
                return candidate
            orchestrator = StagedTrainingOrchestrator(directory)
            first = orchestrator.run(
                manifest(),
                self.runners(calls, interrupted_stage=TrainingStage.GUIDED_COMPETENCE),
                commit,
            )
            self.assertEqual(first.status, "paused")
            self.assertEqual(first.completed_stages, (TrainingStage.FOUNDATIONAL_ACQUISITION,))
            self.assertEqual(first.next_stage, TrainingStage.GUIDED_COMPETENCE)
            second = orchestrator.run(manifest(), self.runners(calls), commit, resume=True)
            self.assertEqual(second.status, "complete")
            self.assertEqual(commits, list(STAGE_ORDER))


    def test_incomplete_stage_saves_cursor_and_resumes_same_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            commits = []
            orchestrator = StagedTrainingOrchestrator(directory)
            gate = DEFAULT_GATES[0]
            not_run = GateEvidence(
                gate.gate_id, GateStatus.NOT_RUN, {}, 0, "d" * 64, False,
                stable_digest({"status": "not-run"}),
            )
            candidate = "e" * 64

            def partial(context):
                calls.append(dict(context.progress_state))
                return StageRunResult(
                    candidate, not_run, complete=False,
                    progress_state={"episode_cursor": 42, "dataset_cursor": "row-900"},
                )

            def commit(stage, digest, parent):
                commits.append(stage)
                return digest

            first = orchestrator.run(
                manifest(), {stage: partial for stage in STAGE_ORDER}, commit, max_stages=1,
            )
            self.assertEqual(first.status, "paused")
            self.assertEqual(first.next_stage, TrainingStage.FOUNDATIONAL_ACQUISITION)
            self.assertEqual(commits, [])

            resumed_runner_calls = []
            def resume_first(context):
                resumed_runner_calls.append(dict(context.progress_state))
                evidence = passing_evidence(TrainingStage.FOUNDATIONAL_ACQUISITION)
                return StageRunResult(candidate, evidence)

            runners = self.runners([], )
            runners[TrainingStage.FOUNDATIONAL_ACQUISITION] = resume_first
            second = orchestrator.run(manifest(), runners, commit, max_stages=1, resume=True)
            self.assertEqual(second.completed_stages, (TrainingStage.FOUNDATIONAL_ACQUISITION,))
            self.assertEqual(resumed_runner_calls, [{
                "episode_cursor": 42, "dataset_cursor": "row-900",
            }])
            self.assertEqual(commits, [TrainingStage.FOUNDATIONAL_ACQUISITION])

    def test_recovers_write_ahead_commit_without_repeating_the_stage_runner(self):
        with tempfile.TemporaryDirectory() as directory:
            orchestrator = StagedTrainingOrchestrator(directory)
            calls = []
            candidate = stable_digest({"candidate": "already-promoted"})
            evidence = passing_evidence(TrainingStage.FOUNDATIONAL_ACQUISITION)

            def d0(context):
                calls.append("D0")
                return StageRunResult(candidate, evidence)

            runners = {stage: d0 if stage is TrainingStage.FOUNDATIONAL_ACQUISITION
                       else self.runners([], )[stage] for stage in STAGE_ORDER}
            promoted = {"digest": None, "attempts": 0}

            def commit(stage, digest, parent):
                promoted["attempts"] += 1
                if promoted["digest"] is None:
                    promoted["digest"] = digest
                    raise RuntimeError("simulated crash after candidate promotion")
                if promoted["digest"] != digest:
                    raise GaifiaError("recovery candidate changed")
                return digest

            first = orchestrator.run(manifest(), runners, commit, max_stages=1)
            self.assertEqual(first.status, "paused")
            self.assertEqual(first.completed_stages, ())
            self.assertEqual(first.next_stage, TrainingStage.FOUNDATIONAL_ACQUISITION)
            journal = __import__("json").loads(
                (Path(directory) / "staged-training-journal.json").read_text()
            )
            self.assertEqual(journal["pending_commit"]["candidate_state_digest"], candidate)

            def must_not_repeat(context):
                raise AssertionError("stage runner repeated instead of recovering pending commit")

            resumed_runners = dict(runners)
            resumed_runners[TrainingStage.FOUNDATIONAL_ACQUISITION] = must_not_repeat
            resumed = orchestrator.run(
                manifest(), resumed_runners, commit, max_stages=1, resume=True,
            )
            self.assertEqual(resumed.completed_stages,
                             (TrainingStage.FOUNDATIONAL_ACQUISITION,))
            self.assertEqual(resumed.next_stage, TrainingStage.GUIDED_COMPETENCE)
            self.assertEqual(calls, ["D0"])
            self.assertEqual(promoted["attempts"], 2)
            saved = __import__("json").loads(
                (Path(directory) / "staged-training-journal.json").read_text()
            )
            self.assertNotIn("pending_commit", saved)

    def test_candidate_is_not_committed_when_commit_callback_digest_mismatches(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            def commit(stage, candidate, parent):
                return "f" * 64
            report = StagedTrainingOrchestrator(directory).run(
                manifest(), self.runners(calls), commit, max_stages=1,
            )
            self.assertEqual(report.status, "paused")
            self.assertEqual(report.completed_stages, ())
            self.assertEqual(report.next_stage, TrainingStage.FOUNDATIONAL_ACQUISITION)


if __name__ == "__main__":
    unittest.main()
