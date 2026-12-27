"""G8: evidence-driven representation-family selection tests."""
import unittest

from gaifia.core import Atom, ResourceBudget, Term
from gaifia.representation_induction import induce_representation


def atom(predicate, left, right, left_type, right_type, context):
    return Atom(predicate, (Term(left, type_name=left_type),
                            Term(right, type_name=right_type)), context)


def chain_task(label):
    context = f"g8:chain:{label}"
    nodes = [f"{label}_{i}" for i in range(6)]
    facts = tuple(atom("precedes", nodes[i], nodes[i + 1],
                       "stage", "stage", context) for i in range(5))
    positives = tuple(atom("target", nodes[i], nodes[i + 3],
                           "stage", "stage", context) for i in range(3))
    pairs = {
        atom("target", left, right, "stage", "stage", context)
        for left in nodes for right in nodes
    }
    return facts, positives, tuple(pairs - set(positives))


def graph_task(label):
    context = f"g8:graph:{label}"
    lefts = [f"{label}_a{i}" for i in range(4)]
    mids = [f"{label}_m{i}" for i in range(4)]
    rights = [f"{label}_b{i}" for i in range(4)]
    facts, positives = [], set()
    for i in range(4):
        facts.extend((
            atom("left_link", lefts[i], mids[i], "left", "middle", context),
            atom("middle_link", mids[i], rights[i], "middle", "right", context),
            atom("direct_link", lefts[i], rights[i], "left", "right", context),
        ))
        positives.add(atom("target", lefts[i], rights[i],
                           "left", "right", context))
    # Neither a two-edge chain nor the direct edge alone is sufficient.
    facts.append(atom("middle_link", mids[0], rights[1],
                      "middle", "right", context))
    facts.append(atom("direct_link", lefts[0], rights[3],
                      "left", "right", context))
    pairs = {
        atom("target", left, right, "left", "right", context)
        for left in lefts for right in rights
    }
    return tuple(facts), tuple(positives), tuple(pairs - positives)


class G8RepresentationInductionTests(unittest.TestCase):
    def budget(self):
        return ResourceBudget(max_candidates=40_000,
                              max_steps=5_000_000,
                              max_wall_seconds=20.0)

    def test_evidence_selects_chain_when_chain_is_sufficient(self):
        facts, positives, negatives = chain_task("train")
        result = induce_representation(
            "target", facts, positives, negatives, budget=self.budget()
        )
        self.assertTrue(result.complete, result.stop_reason)
        self.assertTrue(result.selected)
        self.assertEqual(result.selected_family, "chain")
        self.assertTrue(result.selected_candidate.acceptable)

    def test_evidence_selects_graph_when_linear_chain_is_insufficient(self):
        facts, positives, negatives = graph_task("train")
        result = induce_representation(
            "target", facts, positives, negatives, budget=self.budget()
        )
        self.assertTrue(result.complete, result.stop_reason)
        self.assertTrue(result.selected)
        self.assertEqual(result.selected_family, "connected_graph")
        self.assertTrue(result.selected_candidate.acceptable)
        chain_eval = next(x for x in result.evaluations if x.family == "chain")
        self.assertFalse(chain_eval.exact_candidates)

    def test_selected_graph_rule_transfers_to_disjoint_entities(self):
        train = graph_task("train")
        heldout = graph_task("heldout")
        train_ids = {term.name for fact in train[0]
                     for term in fact.arguments}
        heldout_ids = {term.name for fact in heldout[0]
                       for term in fact.arguments}
        self.assertFalse(train_ids & heldout_ids)
        result = induce_representation(
            "target", *train, budget=self.budget()
        )
        self.assertTrue(result.selected, result.stop_reason)
        from gaifia.reasoning import infer
        applied = infer(heldout[0], (result.selected_candidate.rule,))
        self.assertTrue(applied.complete)
        predicted = {fact for fact in applied.facts
                     if fact.predicate == "target"}
        self.assertEqual(predicted, set(heldout[1]))

    def test_incomplete_family_prevents_false_winner(self):
        facts, positives, negatives = graph_task("train")
        result = induce_representation(
            "target", facts, positives, negatives,
            budget=ResourceBudget(max_candidates=0),
        )
        self.assertFalse(result.complete)
        self.assertFalse(result.selected)
        self.assertIsNone(result.selected_family)
        self.assertIsNone(result.selected_candidate)
        self.assertTrue(any(not item.complete for item in result.evaluations))


if __name__ == "__main__":
    unittest.main()
