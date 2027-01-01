def run_d0_foundational_stage(
    store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    tasks: Iterable[FoundationalTask],
    test_evidence: Mapping[str, Iterable[FoundationalEvidence]],
    *,
    thresholds: EvaluationThresholds | None = None,
    budget: ResourceBudget | None = None,
) -> D0FoundationalReport:
    """Execute real G58 learning and G59 sealed tests, without synthetic passes.

    A separate, validated calibration evaluator is still required by the D0
    contract. Since G59 currently identifies its deterministic adapter's
    calibration as not estimable, this bridge fails closed rather than inventing
    a calibration score or promoting a candidate on accuracy alone.
    """
    if not isinstance(store, PersistentCognitiveStore):
        raise GaifiaError("D0 requires Gaifia's persistent cognitive store")
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("D0 requires a verified three-way split manifest")
    task_rows = tuple(tasks)
    test_rows = {key: tuple(value) for key, value in test_evidence.items()}
    if not task_rows:
        raise GaifiaError("D0 requires reviewed learning tasks")
    if len(test_rows) != len(task_rows):
        raise GaifiaError("each D0 task must have exactly one sealed test evidence set")
    if not test_rows:
        raise GaifiaError("D0 requires sealed test evidence")
    task_by_procedure = {task.procedure_id: task for task in task_rows}
    if len(task_by_procedure) != len(task_rows) or set(test_rows) != set(task_by_procedure):
        raise GaifiaError("D0 test evidence keys must exactly match unique task procedure IDs")
    _preflight_sealed_inputs(split_manifest, task_rows, test_rows)

    # Learn/evaluate against an isolated candidate snapshot. A blocked or failed
    # gate must never leave an unqualified procedure in durable user memory.
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="gaifia-d0-candidate-") as candidate_dir:
        candidate_store = PersistentCognitiveStore(Path(candidate_dir) / "candidate.json")
        candidate_store.restore_snapshot(store.snapshot(), allow_replace=True)
        return _run_d0_candidate(
            candidate_store, split_manifest, task_rows, test_rows,
            thresholds=thresholds, budget=budget,
        )


def _run_d0_candidate(
    candidate_store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    task_rows: tuple[FoundationalTask, ...],
    test_rows: Mapping[str, tuple[FoundationalEvidence, ...]],
    *,
    thresholds: EvaluationThresholds | None,
    budget: ResourceBudget | None,
) -> D0FoundationalReport:
    """Run acquisition/evaluation in an isolated candidate store."""
    acquisition = run_foundational_acquisition(
        candidate_store, split_manifest, task_rows, budget=budget,
    )
    evaluations = []
    blockers: list[str] = []
    for task in task_rows:
        acquired = next(row for row in acquisition.task_results if row.task_id == task.task_id)
        if acquired.status != "learned" or not acquired.procedure_id:
            blockers.append(f"{task.task_id}:native learner did not promote a validated procedure")
            continue
        if acquired.procedure_id != task.procedure_id:
            blockers.append(f"{task.task_id}:learner promoted an unexpected procedure identity")
            continue
        try:
            evaluation = evaluate_foundational_procedure(
                candidate_store, split_manifest, task.procedure_id, task.target_predicate,
                test_rows[task.procedure_id], thresholds=thresholds, budget=budget,
            )
        except GaifiaError as exc:
            blockers.append(f"{task.task_id}:sealed evaluation failed: {exc}")
            continue
        evaluations.append(evaluation)
        if not evaluation.passed:
            blockers.append(f"{task.task_id}:sealed test thresholds failed")
        if evaluation.calibration_status != "calibrated":
            blockers.append(
                f"{task.task_id}:calibration is not estimable by the current deterministic evaluator"
            )

    complete_evaluation = len(evaluations) == len(task_rows)
    acquisition_rate = len(acquisition.learned) / len(task_rows)
    sealed_accuracy = (
        sum(item.accuracy for item in evaluations) / len(evaluations)
        if evaluations else 0.0
    )
    calibrated = bool(evaluations) and all(
        item.calibration_status == "calibrated" for item in evaluations
    )
    gate = gate_by_id("D0_FOUNDATION")
    # These are descriptive diagnostics, not substitutes for the gate's
    # required held-out acquisition, compositional-transfer or calibration
    # measurements. Sealed accuracy is not transfer evidence.
    metrics = {
        "acquisition_task_success": acquisition_rate,
        "sealed_test_accuracy": sealed_accuracy,
    }
    passed = False  # D0 cannot pass until every required metric is measured.
    if not any("calibration" in item for item in blockers):
        blockers.append("D0 requires an independently validated calibration evaluator")
    blockers.append(
        "D0 compositional transfer has not been measured on a dedicated transfer split"
    )
    blockers.append(
        "D0 held-out acquisition has not been measured independently of training acquisition"
    )
    report_payload = {
        "dataset_id": split_manifest.dataset_pin.dataset_id,
        "dataset_version": split_manifest.dataset_pin.version,
        "split_manifest_digest": split_manifest.digest,
        "acquisition": [
            {"task_id": row.task_id, "status": row.status,
             "procedure_id": row.procedure_id, "reason": row.reason}
            for row in acquisition.task_results
        ],
        "evaluations": [row.report_digest for row in evaluations],
        "metrics": metrics,
        "blockers": blockers,
    }
    evidence = GateEvidence(
        gate.gate_id, GateStatus.PASSED if passed else GateStatus.BLOCKED,
        metrics, sum(row.examples_evaluated for row in evaluations),
        split_manifest.digest, passed, stable_digest(report_payload),
    )
    return D0FoundationalReport(
        split_manifest.dataset_pin.dataset_id,
        split_manifest.dataset_pin.version,
        split_manifest.digest,
        acquisition, tuple(evaluations), evidence,
        stable_digest(candidate_store.snapshot()), passed, tuple(blockers),
    )


__all__ = ["D0FoundationalReport", "run_d0_foundational_stage"]
