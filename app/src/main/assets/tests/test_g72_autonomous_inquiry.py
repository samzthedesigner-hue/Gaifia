import pytest

from gaifia.core import GaifiaError
from gaifia.g35_operation_runtime import CognitiveValue, OperationRegistry, OperationSpec
from gaifia.g72_autonomous_inquiry import run_typed_inquiry_loop


def registry():
    result = OperationRegistry()
    result.register(OperationSpec(
        "add", "1", "arithmetic", {"left": "number", "right": "number"},
        "number",
    ), lambda values: CognitiveValue("number", 0))
    return result


def test_loop_asks_only_missing_types_then_reports_ready_without_execution():
    calls = []
    def answer(question):
        calls.append(question)
        return CognitiveValue("number", len(calls), ("user:reviewer-1",))
    report = run_typed_inquiry_loop(registry(), "arithmetic", {}, answer)
    assert report.status == "ready"
    assert len(report.questions_asked) == 2
    assert len(report.answers_accepted) == 2
    assert report.candidate_operations == ("add",)


def test_loop_stops_when_user_declines_to_answer():
    report = run_typed_inquiry_loop(registry(), "arithmetic", {}, lambda question: None)
    assert report.status == "awaiting_user"
    assert len(report.questions_asked) == 1


def test_wrong_type_is_rejected_without_becoming_a_binding():
    report = run_typed_inquiry_loop(
        registry(), "arithmetic", {},
        lambda question: CognitiveValue("text", "not a number"),
    )
    assert report.status == "invalid_answer"
    assert report.bindings == {}


def test_question_budget_is_hard_bounded():
    report = run_typed_inquiry_loop(
        registry(), "arithmetic", {},
        lambda question: CognitiveValue("number", 1),
        max_questions=0,
    )
    assert report.status == "budget_exhausted"
    assert report.questions_asked == ()

def test_unprovenanced_answer_is_not_admitted():
    report = run_typed_inquiry_loop(
        registry(), "arithmetic", {},
        lambda question: CognitiveValue("number", 1),
    )
    assert report.status == "invalid_answer"
    assert report.bindings == {}


def test_initial_binding_kind_mismatch_is_rejected():
    with pytest.raises(GaifiaError):
        run_typed_inquiry_loop(
            registry(), "arithmetic", {"number": (CognitiveValue("text", "x"),)},
            lambda question: None,
        )
