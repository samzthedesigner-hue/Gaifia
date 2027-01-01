"""G17: relational procedures share a validated persistent lifecycle."""
import tempfile
import unittest
from pathlib import Path

from gaifia.core import Atom, GaifiaError, Provenance, Term, TermKind, RecordStatus
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.procedure_lifecycle import (
    ArithmeticExpressionAdapter, ProcedureRegistry, RelationalRuleAdapter,
    execute_procedure, promote_procedure,
)
from gaifia.reasoning import Rule


def c(name, typ):
    return Term(name, TermKind.CONSTANT, typ)


def v(name, typ):
    return Term(name, TermKind.VARIABLE, typ)


class G17LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.adapter = RelationalRuleAdapter()
        self.registry = ProcedureRegistry()
        self.registry.register(self.adapter)
        x, y, z = v("X", "person"), v("Y", "person"), v("Z", "person")
        self.rule = Rule("parent_chain", Atom("grandparent", (x, z), "kin"),
                         (Atom("parent", (x, y), "kin"),
                          Atom("parent", (y, z), "kin")))
        self.provenance = Provenance("g17-fixture", "generated")

    def evidence(self):
        facts = [
            Atom("parent", (c("a", "person"), c("b", "person")), "kin"),
            Atom("parent", (c("b", "person"), c("c", "person")), "kin"),
            Atom("parent", (c("d", "person"), c("e", "person")), "kin"),
            Atom("parent", (c("e", "person"), c("f", "person")), "kin"),
        ]
        positive = [Atom("grandparent", (c("a", "person"), c("c", "person")), "kin")]
        negative = [Atom("grandparent", (c("a", "person"), c("f", "person")), "kin")]
        return {"validation_facts": [self.adapter._atom(a) for a in facts],
                "positive_examples": [self.adapter._atom(a) for a in positive],
                "negative_examples": [self.adapter._atom(a) for a in negative]}, facts

    def test_shared_lifecycle_persists_executes_and_retracts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            store = PersistentCognitiveStore(path)
            evidence, facts = self.evidence()
            result = promote_procedure(store, "rel:grandparent", self.adapter,
                self.adapter.encode_rule(self.rule), evidence, self.provenance)
            self.assertTrue(result.passed, result.reason)
            reopened = PersistentCognitiveStore(path)
            output = execute_procedure(reopened, "rel:grandparent", self.registry,
                {"facts": [self.adapter._atom(a) for a in facts]})
            expected = Atom("grandparent", (c("a", "person"), c("c", "person")), "kin")
            self.assertIn(expected, output.facts)
            reopened.replace_status("rel:grandparent", RecordStatus.RETRACTED)
            with self.assertRaisesRegex(GaifiaError, "inactive"):
                execute_procedure(reopened, "rel:grandparent", self.registry,
                    {"facts": [self.adapter._atom(a) for a in facts]})


    def test_arithmetic_and_relational_domains_share_same_lifecycle_api(self):
        from gaifia.arithmetic_induction import ArithmeticExample, induce_arithmetic_procedures
        from gaifia.procedure_memory import _encode
        from gaifia.core import ResourceBudget

        arithmetic = ArithmeticExpressionAdapter()
        self.registry.register(arithmetic)
        train = (ArithmeticExample(1, 2, 3), ArithmeticExample(2, 4, 6),
                 ArithmeticExample(3, 1, 4), ArithmeticExample(4, 3, 7))
        learned = induce_arithmetic_procedures(
            train, max_operators=2, constants=(-1, 0, 1, 2),
            budget=ResourceBudget(max_candidates=10000, max_steps=1000000))
        self.assertIsNotNone(learned.selected)
        evidence = {"validation_examples": [
            {"x": 11, "y": 17, "output": 28},
            {"x": 19, "y": 23, "output": 42},
        ]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            store = PersistentCognitiveStore(path)
            result = promote_procedure(store, "arith:add", arithmetic,
                _encode(learned.selected), evidence, self.provenance)
            self.assertTrue(result.passed, result.reason)
            reopened = PersistentCognitiveStore(path)
            self.assertEqual(execute_procedure(reopened, "arith:add", self.registry,
                {"x": 101, "y": 203}), 304)
            rel_evidence, _ = self.evidence()
            rel_result = promote_procedure(reopened, "rel:grandparent", self.adapter,
                self.adapter.encode_rule(self.rule), rel_evidence, self.provenance)
            self.assertTrue(rel_result.passed, rel_result.reason)
            self.assertEqual(execute_procedure(reopened, "arith:add", self.registry,
                {"x": 7, "y": 8}), 15)

    def test_validation_failure_does_not_persist(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "state.json")
            evidence, _ = self.evidence()
            evidence["negative_examples"] = []
            evidence["positive_examples"] = [
                self.adapter._atom(Atom("grandparent", (c("a", "person"), c("f", "person")), "kin"))
            ]
            result = promote_procedure(store, "bad", self.adapter,
                self.adapter.encode_rule(self.rule), evidence, self.provenance)
            self.assertFalse(result.passed)
            self.assertIsNone(store.get("bad"))

    def test_unknown_domain_and_malformed_payload_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            store = PersistentCognitiveStore(Path(folder) / "state.json")
            evidence, _ = self.evidence()
            promote_procedure(store, "good", self.adapter,
                self.adapter.encode_rule(self.rule), evidence, self.provenance)
            _persist_corruption(store, "good", "domain", "arbitrary_import")
            with self.assertRaisesRegex(GaifiaError, "unknown"):
                execute_procedure(store, "good", self.registry, {"facts": []})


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
