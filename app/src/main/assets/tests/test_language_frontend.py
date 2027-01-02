"""Tests for the bounded compositional language front end (F2 slice)."""
import unittest

from gaifia.g34_intent_frame import ResolutionStatus, SpeechAct, TaskFamily
from gaifia.language_frontend import ParseStatus, parse_controlled_utterance, tokenize


class ControlledLanguageTests(unittest.TestCase):
    def test_tokenizer_preserves_offsets_and_casefolded_forms(self):
        rows = tokenize("Water is not cold?")
        self.assertEqual([x.normalized for x in rows],
                         ["water", "is", "not", "cold", "?"])
        self.assertEqual("Water is not cold?"[rows[0].start:rows[0].end], "Water")

    def test_compositional_proposition_preserves_negation(self):
        positive = parse_controlled_utterance("Water is cold.")
        negative = parse_controlled_utterance("Water is not cold.")
        self.assertEqual(positive.status, ParseStatus.PARSED)
        self.assertEqual(negative.status, ParseStatus.PARSED)
        self.assertTrue(positive.meaning.polarity)
        self.assertFalse(negative.meaning.polarity)
        self.assertEqual(positive.meaning.subject, negative.meaning.subject)
        self.assertEqual(positive.meaning.object, negative.meaning.object)

    def test_relation_predicate_composes_open_class_arguments(self):
        result = parse_controlled_utterance("A plant contains chlorophyll.")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.relation, "contains")
        self.assertEqual(result.meaning.subject, "A plant")
        self.assertEqual(result.meaning.object, "chlorophyll")

    def test_wh_question_produces_question_intent(self):
        result = parse_controlled_utterance("What is photosynthesis?")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.speech_act, SpeechAct.QUESTION)
        self.assertEqual(result.intent.frame.selected.task_family, TaskFamily.EXPLAIN)

    def test_yes_no_question_is_not_misread_as_statement(self):
        result = parse_controlled_utterance("Is water cold?")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.question_kind, "yes_no")
        self.assertEqual(result.meaning.speech_act, SpeechAct.QUESTION)

    def test_negative_yes_no_question_keeps_negation(self):
        result = parse_controlled_utterance("Is water not cold?")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertFalse(result.meaning.polarity)

    def test_imperative_uses_explicit_construction(self):
        result = parse_controlled_utterance("Explain photosynthesis")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.speech_act, SpeechAct.REQUEST)
        self.assertEqual(result.meaning.target, "photosynthesis")

    def test_conditional_keeps_antecedent_and_consequence_separate(self):
        result = parse_controlled_utterance(
            "If water is heated, then water is warmer.")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.construction, "conditional")
        self.assertEqual(result.meaning.condition.object, "heated")
        self.assertEqual(result.meaning.consequence.object, "warmer")

    def test_conditional_negation_does_not_leak_between_clauses(self):
        result = parse_controlled_utterance(
            "If water is not cold, then water is warm.")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertFalse(result.meaning.condition.polarity)
        self.assertTrue(result.meaning.consequence.polarity)

    def test_unsupported_or_ambiguous_input_abstains(self):
        for text in ("Do something useful", "The quick brown fox jumps.",
                     "Explain this and do that", "If it rains then maybe"):
            with self.subTest(text=text):
                result = parse_controlled_utterance(text)
                self.assertEqual(result.status, ParseStatus.ABSTAINED)
                self.assertEqual(result.intent.status, ResolutionStatus.ABSTAINED)

    def test_intent_never_grants_execution_permission(self):
        result = parse_controlled_utterance("Explain photosynthesis")
        self.assertEqual(result.intent.frame.permission_granted.value, "none")

    def test_empty_input_abstains(self):
        self.assertEqual(parse_controlled_utterance(" ").status, ParseStatus.ABSTAINED)



    def test_why_does_cause_construction_parses_causal_relation(self):
        result = parse_controlled_utterance("Why does rain cause wet ground?")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.question_kind, "why")
        self.assertEqual(result.meaning.condition.subject, "rain")
        self.assertEqual(result.meaning.condition.relation, "causes")
        self.assertEqual(result.meaning.condition.object, "wet ground")


    def test_what_if_absent_parses_as_counterfactual_intervention(self):
        result = parse_controlled_utterance("What if rain were absent?")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.question_kind, "counterfactual")
        self.assertEqual(result.meaning.condition.subject, "rain")
        self.assertEqual(result.meaning.condition.relation, "is")
        self.assertEqual(result.meaning.condition.object, "absent")

    def test_what_if_not_present_normalizes_to_absent_intervention(self):
        result = parse_controlled_utterance("What if rain were not present?")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.condition.object, "absent")

    def test_what_if_present_normalizes_to_present_intervention(self):
        result = parse_controlled_utterance("What if rain were present?")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.condition.object, "present")

    def test_unsupported_counterfactual_does_not_guess_a_variable_state(self):
        result = parse_controlled_utterance("What if rain were dangerous?")
        self.assertEqual(result.status, ParseStatus.ABSTAINED)

if __name__ == "__main__":
    unittest.main()


    def test_expanded_relation_inventory_parses_multiword_relations(self):
        result = parse_controlled_utterance("Chlorophyll is part of a plant cell.")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.relation, "part_of")
        self.assertEqual(result.meaning.subject, "Chlorophyll")
        self.assertEqual(result.meaning.object, "a plant cell")

    def test_expanded_relation_inventory_normalizes_inflected_verbs(self):
        result = parse_controlled_utterance("Rain caused flooding.")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.relation, "causes")

    def test_learned_lexicon_can_extend_domain_vocabulary_without_code_changes(self):
        from gaifia.language_frontend import LanguageLexicon
        lexicon = LanguageLexicon(
            relation_patterns=LanguageLexicon().relation_patterns + (
                (("orchestrates",), "orchestrates"),
            ),
            action_forms=LanguageLexicon().action_forms,
        )
        result = parse_controlled_utterance(
            "The scheduler orchestrates worker tasks.", lexicon=lexicon,
        )
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.relation, "orchestrates")

    def test_expanded_action_inventory_routes_code_and_research_requests(self):
        code = parse_controlled_utterance("Implement a bounded parser")
        research = parse_controlled_utterance("Investigate the evidence")
        self.assertEqual(code.status, ParseStatus.PARSED)
        self.assertEqual(code.meaning.task_family, TaskFamily.CREATE)
        self.assertEqual(research.status, ParseStatus.PARSED)
        self.assertEqual(research.meaning.task_family, TaskFamily.INVESTIGATE)


    def test_lexical_yes_no_questions_support_inflected_auxiliaries_and_relations(self):
        result = parse_controlled_utterance("Does a plant contain chlorophyll?")
        self.assertEqual(result.status, ParseStatus.PARSED)
        self.assertEqual(result.meaning.speech_act, SpeechAct.QUESTION)
        self.assertEqual(result.meaning.relation, "contains")
        self.assertEqual(result.meaning.subject, "a plant")
        self.assertEqual(result.meaning.object, "chlorophyll")


    def test_surface_analysis_covers_determiners_quantifiers_modality_and_tense(self):
        from gaifia.language_frontend import analyse_english_constructions
        features = analyse_english_constructions(
            "All the engineers could have tested three systems, but they did not."
        )
        self.assertIn("all", features.quantifiers)
        self.assertIn("the", features.determiners)
        self.assertIn("could", features.modal_auxiliaries)
        self.assertIn("past_or_past_modal", features.tense_markers)
        self.assertIn("but", features.coordination_markers)
        self.assertIn("not", features.negation_markers)
        self.assertIn("three", features.number_markers)

    def test_surface_analysis_detects_progressive_perfect_and_passive_candidates(self):
        from gaifia.language_frontend import analyse_english_constructions
        progressive = analyse_english_constructions("The team is building a system.")
        perfect = analyse_english_constructions("The team has completed the system.")
        passive = analyse_english_constructions("The system was designed by engineers.")
        self.assertIn("progressive_candidate", progressive.aspect_markers)
        self.assertIn("perfect_candidate", perfect.aspect_markers)
        self.assertIn("passive_candidate", passive.voice_markers)

    def test_surface_analysis_preserves_contraction_and_subordination_evidence(self):
        from gaifia.language_frontend import analyse_english_constructions
        features = analyse_english_constructions("They won't leave because the work isn't finished.")
        self.assertEqual(features.contractions, ("won't", "isn't"))
        self.assertIn("because", features.subordination_markers)

    def test_unicode_multilingual_relation_and_action_constructions_round_trip(self):
        from types import SimpleNamespace
        from gaifia.language_frontend import LanguageLexicon, load_language_lexicon
        lexicon = LanguageLexicon().with_relation_example(
            "Ụlọ nwere ụzọ", "Ụlọ", "has", "ụzọ",
        ).with_action_form("kọwaa", TaskFamily.EXPLAIN)
        relation = parse_controlled_utterance("Ụlọ nwere ụzọ", lexicon=lexicon)
        action = parse_controlled_utterance("kọwaa ụda", lexicon=lexicon)
        self.assertEqual(relation.status, ParseStatus.PARSED)
        self.assertEqual(relation.meaning.relation, "has")
        self.assertEqual(action.status, ParseStatus.PARSED)
        self.assertEqual(action.meaning.task_family, TaskFamily.EXPLAIN)
        record = SimpleNamespace(kind="learned_language_lexicon", payload=lexicon.to_payload())
        restored = load_language_lexicon((record,))
        self.assertEqual(
            parse_controlled_utterance("Ụlọ nwere ụzọ", lexicon=restored).meaning.relation,
            "has",
        )
        self.assertEqual(
            parse_controlled_utterance("kọwaa ụda", lexicon=restored).meaning.task_family,
            TaskFamily.EXPLAIN,
        )

