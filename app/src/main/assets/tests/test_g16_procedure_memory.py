"""G16: validated procedures persist and remain usable after restart."""
import tempfile
import unittest
from pathlib import Path

from gaifia.arithmetic_induction import ArithmeticExample
from gaifia.core import GaifiaError, Provenance, RecordStatus, ResourceBudget
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.procedure_memory import (
    apply_persistent_arithmetic_procedure, promote_arithmetic_procedure,
)


class G16ProcedureMemoryTests(unittest.TestCase):
    def _examples(self):
        train = (
            ArithmeticExample(1, 2, 3),
            ArithmeticExample(2, 4, 6),
            ArithmeticExample(3, 1, 4),
            ArithmeticExample(4, 3, 7),
        )
        validation = (
            ArithmeticExample(11, 17, 28),
            ArithmeticExample(19, 23, 42),
        )
        return train, validation

    def test_validated_procedure_survives_restart_and_transfers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            store = PersistentCognitiveStore(path)
            train, validation = self._examples()
            result = promote_arithmetic_procedure(
                store, "procedure:addition:v1", train, validation,
                Provenance("g16-trial-1", "generated_training"),
                budget=ResourceBudget(max_candidates=10_000, max_steps=1_000_000),
            )
            self.assertTrue(result.promoted, result.reason)
            reopened = PersistentCognitiveStore(path)
            self.assertEqual(
                apply_persistent_arithmetic_procedure(
                    reopened, "procedure:addition:v1", 101, 203
                ), 304
            )
            record = reopened.get("procedure:addition:v1")
            self.assertEqual(record.provenance.source_id, "g16-trial-1")
            self.assertEqual(record.payload["validation_count"], 2)

    def test_validation_failure_never_promotes_candidate(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            train, _ = self._examples()
            bad_validation = (ArithmeticExample(11, 17, 999),)
            result = promote_arithmetic_procedure(
                store, "bad:addition", train, bad_validation,
                Provenance("bad-trial", "generated_training"),
            )
            self.assertFalse(result.promoted)
            self.assertEqual(result.reason, "held-out validation failed")
            self.assertIsNone(store.get("bad:addition"))
            self.assertEqual(store.records(), ())

    def test_training_validation_leakage_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            train, _ = self._examples()
            with self.assertRaisesRegex(GaifiaError, "disjoint"):
                promote_arithmetic_procedure(
                    store, "leaky", train,
                    (train[0],), Provenance("trial", "generated_training"),
                )

    def test_ambiguous_training_evidence_is_not_promoted(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            result = promote_arithmetic_procedure(
                store, "ambiguous",
                (ArithmeticExample(2, 2, 4),),
                (ArithmeticExample(5, 7, 12),),
                Provenance("ambiguous-trial", "generated_training"),
                max_operators=1, constants=(-1, 0, 1),
            )
            self.assertFalse(result.promoted)
            self.assertEqual(result.reason, "training evidence is ambiguous")
            self.assertIsNone(store.get("ambiguous"))

    def test_retracted_procedure_cannot_be_executed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            store = PersistentCognitiveStore(path)
            train, validation = self._examples()
            result = promote_arithmetic_procedure(
                store, "addition", train, validation,
                Provenance("trial", "generated_training"),
            )
            self.assertTrue(result.promoted, result.reason)
            store.replace_status("addition", RecordStatus.RETRACTED)
            with self.assertRaisesRegex(GaifiaError, "not active"):
                apply_persistent_arithmetic_procedure(store, "addition", 4, 5)

    def test_malformed_stored_expression_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "memory.json")
            train, validation = self._examples()
            result = promote_arithmetic_procedure(
                store, "addition", train, validation,
                Provenance("trial", "generated_training"),
            )
            self.assertTrue(result.promoted, result.reason)
            _persist_corruption(store, "addition", "expression", {
                "op": "__import__", "value": None, "left": None, "right": None,
            })
            with self.assertRaises(GaifiaError):
                apply_persistent_arithmetic_procedure(store, "addition", 4, 5)


def _persist_corruption(store, record_id, field, value):
    import json
    from gaifia.core import stable_digest
    envelope = json.loads(store.snapshot())
    row = next(item for item in envelope["records"] if item["record_id"] == record_id)
    row["payload"][field] = value
    envelope["digest"] = stable_digest(envelope["records"])
    store.restore(json.dumps(envelope))


if __name__ == "__main__":
    unittest.main()
