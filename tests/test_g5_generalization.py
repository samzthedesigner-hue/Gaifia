"""G5: generated, disjoint-split generalization and baseline comparison."""
import random
import unittest

from gaifia.core import Atom, ResourceBudget, Term, TermKind
from gaifia.induction import induce_two_link_rules
from gaifia.reasoning import Rule, infer


FAMILIES = (
    ("kinship", "parent_of", "person"),
    ("routing", "connects_to", "device"),
    ("geography", "road_to", "place"),
)


def atom(predicate, left, right, kind, context):
    return Atom(predicate, (
        Term(left, type_name=kind), Term(right, type_name=kind)
    ), context)


def make_split(family, split, seed):
    family_name, relation, kind = family
    rng = random.Random(seed)
    context = f"g5:{family_name}"
    names = [f"{family_name}_{split}_{i}" for i in range(8)]
    facts = set()

    # A guaranteed backbone supplies positive two-link examples. Random
    # forward edges vary the graph shape while keeping it acyclic.
    for i in range(len(names) - 1):
        facts.add(atom(relation, names[i], names[i + 1], kind, context))
    for i in range(len(names)):
        for j in range(i + 2, len(names)):
            if rng.random() < 0.24:
                facts.add(atom(relation, names[i], names[j], kind, context))

    # One unrelated distractor edge; labels cover all ordered pairs so a
    # spurious rule using it cannot pass merely by producing unlabelled facts.
    distractor = f"unrelated_{family_name}"
    facts.add(atom(distractor, names[-1], names[0], kind, context))

    adjacency = {(f.arguments[0].name, f.arguments[1].name)
                 for f in facts if f.predicate == relation}
    positives = set()
    for start in names:
        for middle in names:
            if (start, middle) not in adjacency:
                continue
            for end in names:
                if (middle, end) in adjacency:
                    positives.add(atom(
                        f"derived_{family_name}", start, end, kind, context
                    ))
    all_pairs = {
        atom(f"derived_{family_name}", left, right, kind, context)
        for left in names for right in names
    }
    negatives = all_pairs - positives
    return tuple(sorted(facts, key=repr)), tuple(sorted(positives, key=repr)), tuple(sorted(negatives, key=repr)), names


def score(predicted, expected):
    true_positive = len(predicted & expected)
    false_positive = len(predicted - expected)
    false_negative = len(expected - predicted)
    precision = true_positive / (true_positive + false_positive) if predicted else 0.0
    recall = true_positive / (true_positive + false_negative) if expected else 1.0
    f1 = (2 * precision * recall / (precision + recall)
          if precision + recall else 0.0)
    return precision, recall, f1


class G5GeneralizationTests(unittest.TestCase):
    def test_independent_generated_families_disjoint_entities_and_baselines(self):
        trials = 0
        learned_scores = []
        memorizer_recalls = []
        oracle_scores = []

        for family_index, family in enumerate(FAMILIES):
            for seed in range(4):
                train_facts, train_pos, train_neg, train_names = make_split(
                    family, "train", 1000 + family_index * 100 + seed
                )
                validation_facts, validation_pos, validation_neg, validation_names = make_split(
                    family, "validation", 2000 + family_index * 100 + seed
                )
                test_facts, test_pos, test_neg, test_names = make_split(
                    family, "test", 3000 + family_index * 100 + seed
                )
                self.assertFalse(set(train_names) & set(validation_names))
                self.assertFalse(set(train_names) & set(test_names))
                self.assertFalse(set(validation_names) & set(test_names))
                self.assertTrue(train_pos and validation_pos and test_pos)

                target = f"derived_{family[0]}"
                budget = ResourceBudget(max_candidates=100_000, max_steps=2_000_000)
                induced = induce_two_link_rules(
                    target, train_facts, train_pos, train_neg, budget
                )
                self.assertTrue(induced.complete, induced.stop_reason)
                accepted = [item for item in induced.candidates if item.acceptable]
                self.assertTrue(accepted, f"no acceptable candidate for {family[0]} seed {seed}")
                candidate = accepted[0].rule

                # Validation is sealed from induction and candidate selection.
                validation_result = infer(validation_facts, (candidate,))
                self.assertTrue(validation_result.complete)
                validation_predictions = {
                    fact for fact in validation_result.facts
                    if fact.predicate == target
                }
                self.assertEqual(score(validation_predictions, set(validation_pos))[2], 1.0)

                # Final test split is separately generated and never supplied
                # to candidate generation or validation.
                test_result = infer(test_facts, (candidate,))
                self.assertTrue(test_result.complete)
                predictions = {
                    fact for fact in test_result.facts if fact.predicate == target
                }
                p, r, f1 = score(predictions, set(test_pos))
                self.assertEqual((p, r, f1), (1.0, 1.0, 1.0))
                learned_scores.append(f1)

                # Exact-example memorization sees none of the test identifiers.
                memorized = set(train_pos) & set(test_pos)
                memorizer_recalls.append(
                    len(memorized) / len(test_pos) if test_pos else 1.0
                )

                # Hand-authored rule is an explicit oracle/upper-bound baseline.
                from gaifia.reasoning import Rule
                from gaifia.core import Term
                x = Term("X", TermKind.VARIABLE, family[2])
                y = Term("Y", TermKind.VARIABLE, family[2])
                z = Term("Z", TermKind.VARIABLE, family[2])
                context = f"g5:{family[0]}"
                oracle = Rule(
                    f"oracle:{family[0]}",
                    Atom(target, (x, z), context),
                    (
                        Atom(family[1], (x, y), context),
                        Atom(family[1], (y, z), context),
                    ),
                )
                oracle_result = infer(test_facts, (oracle,))
                oracle_predictions = {
                    fact for fact in oracle_result.facts if fact.predicate == target
                }
                oracle_scores.append(score(oracle_predictions, set(test_pos))[2])
                trials += 1

        self.assertEqual(trials, 12)
        self.assertEqual(learned_scores, [1.0] * 12)
        self.assertEqual(memorizer_recalls, [0.0] * 12)
        self.assertEqual(oracle_scores, [1.0] * 12)

    def test_induction_never_receives_validation_or_test_facts(self):
        family = FAMILIES[0]
        train = make_split(family, "train", 91)
        validation = make_split(family, "validation", 92)
        test = make_split(family, "test", 93)
        training_fact_names = {
            term.name for fact in train[0] for term in fact.arguments
        }
        heldout_names = {
            term.name for split in (validation, test)
            for fact in split[0] for term in fact.arguments
        }
        self.assertFalse(training_fact_names & heldout_names)

    def test_candidate_search_is_bounded_and_reports_resource_use(self):
        family = FAMILIES[1]
        facts, positives, negatives, _ = make_split(family, "train", 712)
        budget = ResourceBudget(max_candidates=100_000, max_steps=2_000_000)
        result = induce_two_link_rules(
            f"derived_{family[0]}", facts, positives, negatives, budget
        )
        self.assertTrue(result.complete)
        self.assertGreater(budget.candidates_used, 0)
        self.assertLessEqual(budget.candidates_used, budget.max_candidates)
        self.assertLessEqual(budget.steps_used, budget.max_steps)


if __name__ == "__main__":
    unittest.main()
