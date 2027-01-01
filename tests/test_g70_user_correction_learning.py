import tempfile
from pathlib import Path

import pytest

from gaifia.core import GaifiaError, Provenance, RecordStatus
from gaifia.g70_user_correction_learning import UserCorrectionMemory
from gaifia.persistent_store import PersistentCognitiveStore


def provenance(source):
    return Provenance(source, "user_correction", revision="1")


def test_correction_requires_independent_repeated_support_and_survives_restart():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "memory.json"
        store = PersistentCognitiveStore(path)
        learner = UserCorrectionMemory(store)
        for i in range(3):
            learner.learn(
                record_id=f"corr-{i}", source_text="It are cold",
                corrected_text="It is cold", context_key="subject-verb-agreement",
                provenance=provenance(f"user-{i}"),
            )
        candidate = learner.suggest("It are cold", "subject-verb-agreement")
        assert candidate is not None
        assert candidate.independent_sources == ("user-0", "user-1", "user-2")
        reopened = UserCorrectionMemory(PersistentCognitiveStore(path))
        assert reopened.suggest("It are cold", "subject-verb-agreement") == candidate


def test_duplicate_source_does_not_count_as_independent_evidence():
    with tempfile.TemporaryDirectory() as directory:
        learner = UserCorrectionMemory(PersistentCognitiveStore(Path(directory) / "m.json"))
        for i in range(3):
            learner.learn(
                record_id=f"same-{i}", source_text="x", corrected_text="y",
                context_key="k", provenance=provenance("same-user"),
            )
        assert learner.suggest("x", "k") is None


def test_conflicting_corrections_are_not_silently_selected():
    with tempfile.TemporaryDirectory() as directory:
        learner = UserCorrectionMemory(PersistentCognitiveStore(Path(directory) / "m.json"))
        for i in range(3):
            learner.learn(
                record_id=f"a-{i}", source_text="x", corrected_text="y",
                context_key="k", provenance=provenance(f"source-a-{i}"),
            )
        for i in range(3):
            learner.learn(
                record_id=f"b-{i}", source_text="x", corrected_text="z",
                context_key="k", provenance=provenance(f"source-b-{i}"),
            )
        assert learner.conflicts("x", "k") == ("y", "z")
        assert learner.suggest("x", "k") is None


def test_retraction_unlearns_correction_and_relearning_reactivates_it():
    with tempfile.TemporaryDirectory() as directory:
        store = PersistentCognitiveStore(Path(directory) / "m.json")
        learner = UserCorrectionMemory(store)
        for i in range(3):
            learner.learn(
                record_id=f"corr-{i}", source_text="x", corrected_text="y",
                context_key="k", provenance=provenance(f"source-{i}"),
            )
        assert learner.suggest("x", "k") is not None
        store.replace_status("corr-0", RecordStatus.RETRACTED)
        assert learner.suggest("x", "k") is None
        learner.learn(
            record_id="corr-relearned", source_text="x", corrected_text="y",
            context_key="k", provenance=provenance("source-new"),
        )
        assert learner.suggest("x", "k") is not None


def test_invalid_provenance_and_noop_correction_are_rejected():
    with tempfile.TemporaryDirectory() as directory:
        learner = UserCorrectionMemory(PersistentCognitiveStore(Path(directory) / "m.json"))
        with pytest.raises(GaifiaError):
            learner.learn(record_id="x", source_text="same", corrected_text="same",
                          context_key="k", provenance=provenance("u"))
        with pytest.raises(GaifiaError):
            learner.learn(record_id="y", source_text="x", corrected_text="y",
                          context_key="k", provenance=Provenance("s", "dataset"))
