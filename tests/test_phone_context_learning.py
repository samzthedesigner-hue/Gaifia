import json

from phone_training import run_cognitive_text
from gaifia.core import RecordStatus
from gaifia.persistent_store import PersistentCognitiveStore


def test_phone_runtime_resolves_contextual_pronoun_across_restart(tmp_path):
    state = tmp_path / "state"
    run_cognitive_text(state, "Water is cold.")
    result = json.loads(run_cognitive_text(state, "It is not warm."))
    assert result["status"] in {"abstained", "needs_information", "executed"}
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    turns = sorted(
        (row for row in store.records(status=RecordStatus.ACTIVE)
         if row.kind == "discourse_turn"),
        key=lambda row: row.payload["turn_index"],
    )
    assert turns[-1].payload["resolved_text"] == "Water is not warm."


def test_phone_runtime_clarifies_ambiguous_context_without_persisting_guess(tmp_path):
    state = tmp_path / "state"
    run_cognitive_text(state, "What is photosynthesis?")
    run_cognitive_text(state, "What is respiration?")
    before = len(PersistentCognitiveStore(state / "cognitive-state.json").records())
    result = json.loads(run_cognitive_text(state, "It is important."))
    assert result["status"] == "needs_information"
    assert result["inquiry_questions"]
    after = len(PersistentCognitiveStore(state / "cognitive-state.json").records())
    assert after == before


def test_phone_runtime_records_explicit_correction_as_learning_evidence(tmp_path):
    state = tmp_path / "state"
    run_cognitive_text(state, "Water is cold.")
    run_cognitive_text(state, "No, water is not cold.")
    store = PersistentCognitiveStore(state / "cognitive-state.json")
    corrections = [row for row in store.records() if row.kind == "language_correction"]
    assert len(corrections) == 1
    assert corrections[0].provenance.source_kind == "user_correction"
    assert corrections[0].payload["source_text"] == "Water is cold."
    assert corrections[0].payload["corrected_text"] == "water is not cold."
