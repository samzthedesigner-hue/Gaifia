import unittest

from gaifia.g69_contextual_language import BoundedDiscourseContext, ContextStatus


class G69ContextualLanguageTests(unittest.TestCase):
    def test_contextual_pronoun_resolves_unique_recent_subject(self):
        state = BoundedDiscourseContext()
        first = state.add("Water is cold.")
        self.assertEqual(first.status, ContextStatus.RESOLVED)
        second = state.add("It is not warm.")
        self.assertEqual(second.status, ContextStatus.RESOLVED)
        self.assertEqual(second.antecedent, "Water")
        self.assertEqual(second.resolved_text, "Water is not warm.")

    def test_ambiguous_context_requests_clarification(self):
        state = BoundedDiscourseContext()
        state.add("Water is cold.")
        state.add("Air is warm.")
        result = state.add("It is not hot.")
        self.assertEqual(result.status, ContextStatus.NEEDS_CLARIFICATION)
        self.assertIsNone(result.resolved_text)

    def test_missing_antecedent_does_not_guess(self):
        state = BoundedDiscourseContext()
        result = state.add("It is cold.")
        self.assertEqual(result.status, ContextStatus.NEEDS_CLARIFICATION)

    def test_explicit_correction_is_marked_and_parsed(self):
        state = BoundedDiscourseContext()
        state.add("Water is cold.")
        result = state.add("No, water is not cold.")
        self.assertEqual(result.status, ContextStatus.CORRECTION)
        self.assertFalse(result.parse.meaning.polarity)

    def test_unsupported_language_does_not_pollute_context(self):
        state = BoundedDiscourseContext()
        result = state.add("Please do something complicated.")
        self.assertEqual(result.status, ContextStatus.ABSTAINED)
        self.assertEqual(state.turns, ())

    def test_context_is_bounded_and_clearable(self):
        state = BoundedDiscourseContext(max_turns=2)
        for text in ("Water is cold.", "Air is warm.", "Fire is hot."):
            state.add(text)
        self.assertEqual(len(state.turns), 2)
        state.clear()
        self.assertEqual(state.turns, ())


if __name__ == "__main__":
    unittest.main()
