"""G43 analogical relational transfer tests."""
import unittest

from gaifia.analogical_transfer import TransferExample, validate_analogical_transfer
from gaifia.concept_alignment import discover_shared_relational_concept
from gaifia.core import Atom, ResourceBudget, Term, TermKind
from gaifia.reasoning import Rule


def make_rule(rule_id, head, body, types, context):
    variables = {
        name: Term(name, kind=TermKind.VARIABLE, type_name=types[index])
        for index, name in enumerate(("X", "Y", "Z"))
    }
    return Rule(
        rule_id,
        Atom(head, (variables["X"], variables["Z"]), context),
        tuple(Atom(name, tuple(variables[name] for name in args), context)
              for name, args in body),
    )


def make_alignment():
    source = make_rule(
        "people-rule", "can_access_lab",
        (("member_of", ("X", "Y")), ("assigned_to", ("Y", "Z"))),
        ("person", "team", "facility"), "people",
    )
    target = make_rule(
        "network-rule", "device_reaches_service",
        (("connected_to", ("X", "Y")), ("routes_to", ("Y", "Z"))),
        ("device", "router", "service"), "network",
    )
    alignment = discover_shared_relational_concept(
        (("people", source), ("network", target))
    )
    return alignment, source


def fact(predicate, left, right):
    return Atom(predicate, (Term(left, type_name="device"),
                            Term(right, type_name="router")), "network")


class G43AnalogicalTransferTests(unittest.TestCase):
    def test_projects_and_validates_across_domains(self):
        alignment, source = make_alignment()
        examples = (
            TransferExample("positive", (
                fact("connected_to", "d1", "r1"),
                Atom("routes_to", (Term("r1", type_name="router"),
                                   Term("s1", type_name="service")), "network"),
            ), True),
            TransferExample("negative", (
                fact("connected_to", "d2", "r2"),
                Atom("routes_to", (Term("r3", type_name="router"),
                                   Term("s2", type_name="service")), "network"),
            ), False),
        )
        result = validate_analogical_transfer(
            alignment, source, source_domain_id="people",
            target_domain_id="network", target_context="network", examples=examples,
        )
        self.assertTrue(result.validated, result.stop_reason)
        self.assertEqual(result.cases_examined, 2)
        self.assertEqual(result.projected_rule.head.predicate, "device_reaches_service")

    def test_reports_false_positive(self):
        alignment, source = make_alignment()
        examples = (
            TransferExample("mislabelled", (
                fact("connected_to", "d1", "r1"),
                Atom("routes_to", (Term("r1", type_name="router"),
                                   Term("s1", type_name="service")), "network"),
            ), False),
            TransferExample("positive-control", (
                fact("connected_to", "d2", "r2"),
                Atom("routes_to", (Term("r2", type_name="router"),
                                   Term("s2", type_name="service")), "network"),
            ), True),
        )
        result = validate_analogical_transfer(
            alignment, source, source_domain_id="people",
            target_domain_id="network", target_context="network", examples=examples,
        )
        self.assertFalse(result.validated)
        self.assertEqual(result.false_positive_ids, ("mislabelled",))
        self.assertEqual(result.false_negative_ids, ())

    def test_requires_both_target_classes(self):
        alignment, source = make_alignment()
        with self.assertRaises(ValueError):
            validate_analogical_transfer(
                alignment, source, source_domain_id="people",
                target_domain_id="network", target_context="network",
                examples=(TransferExample("only-positive", (), True),),
            )

    def test_rejects_duplicate_case_ids(self):
        alignment, source = make_alignment()
        cases = (TransferExample("same", (), True), TransferExample("same", (), False))
        with self.assertRaises(ValueError):
            validate_analogical_transfer(
                alignment, source, source_domain_id="people",
                target_domain_id="network", target_context="network", examples=cases,
            )

    def test_rejects_source_rule_not_in_alignment(self):
        alignment, source = make_alignment()
        altered = make_rule(
            "other-rule", "different_head",
            (("member_of", ("X", "Y")), ("assigned_to", ("Y", "Z"))),
            ("person", "team", "facility"), "people",
        )
        cases = (TransferExample("p", (), True), TransferExample("n", (), False))
        with self.assertRaises(ValueError):
            validate_analogical_transfer(
                alignment, altered, source_domain_id="people",
                target_domain_id="network", target_context="network", examples=cases,
            )

    def test_rejects_label_leakage(self):
        alignment, source = make_alignment()
        cases = (
            TransferExample("p", (
                Atom("device_reaches_service", (Term("d", type_name="device"),
                    Term("s", type_name="service")), "network"),
            ), True),
            TransferExample("n", (), False),
        )
        with self.assertRaises(ValueError):
            validate_analogical_transfer(
                alignment, source, source_domain_id="people",
                target_domain_id="network", target_context="network", examples=cases,
            )

    def test_budget_exhaustion_is_incomplete(self):
        alignment, source = make_alignment()
        examples = (
            TransferExample("positive", (
                fact("connected_to", "d1", "r1"),
                Atom("routes_to", (Term("r1", type_name="router"),
                                   Term("s1", type_name="service")), "network"),
            ), True),
            TransferExample("negative", (), False),
        )
        result = validate_analogical_transfer(
            alignment, source, source_domain_id="people",
            target_domain_id="network", target_context="network", examples=examples,
            budget=ResourceBudget(max_steps=0),
        )
        self.assertFalse(result.complete)
        self.assertFalse(result.validated)

    def test_rejects_wrong_target_context(self):
        alignment, source = make_alignment()
        cases = (
            TransferExample("p", (Atom("connected_to", (
                Term("d", type_name="device"), Term("r", type_name="router")), "wrong"),), True),
            TransferExample("n", (), False),
        )
        with self.assertRaises(ValueError):
            validate_analogical_transfer(
                alignment, source, source_domain_id="people",
                target_domain_id="network", target_context="network", examples=cases,
            )


if __name__ == "__main__":
    unittest.main()
