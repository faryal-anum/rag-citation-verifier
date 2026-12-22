import unittest

from rag_citation_verifier.claims import (
    content_tokens,
    extract_dates,
    extract_entities,
    extract_numbers,
    has_negation,
    overlap_score,
    split_claims,
    split_sentences,
)


class TestSplitSentences(unittest.TestCase):
    def test_basic_split(self):
        self.assertEqual(
            split_sentences("First claim here. Second claim follows."),
            ["First claim here.", "Second claim follows."],
        )

    def test_abbreviation_not_split(self):
        sentences = split_sentences("Dr. Smith reviewed the results carefully.")
        self.assertEqual(len(sentences), 1)

    def test_decimal_not_split(self):
        sentences = split_sentences("Accuracy reached 92.5 percent overall.")
        self.assertEqual(len(sentences), 1)
        self.assertIn("92.5", sentences[0])

    def test_question_and_exclamation(self):
        self.assertEqual(len(split_sentences("Is it grounded? Yes it is!")), 2)


class TestSplitClaims(unittest.TestCase):
    def test_citations_parsed_and_stripped(self):
        claims = split_claims("The index refreshes every hour [1][2].")
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0].citations, [1, 2])
        self.assertNotIn("[1]", claims[0].text)
        self.assertTrue(claims[0].text.endswith("hour."))

    def test_multiple_claims_indexed(self):
        claims = split_claims(
            "Retrieval grounds the answer in documents [1]. "
            "Citations make each claim traceable for reviewers [2]."
        )
        self.assertEqual([c.index for c in claims], [1, 2])

    def test_short_fragments_skipped(self):
        claims = split_claims("Yes. The search index refreshes every hour [1].")
        self.assertEqual(len(claims), 1)

    def test_headings_and_bullets(self):
        claims = split_claims(
            "# Summary\n- The search index refreshes every hour [1]."
        )
        self.assertEqual(len(claims), 1)

    def test_no_citation_claim_kept(self):
        claims = split_claims("Reviewers preferred the cited answers overall.")
        self.assertEqual(claims[0].citations, [])


class TestFeatures(unittest.TestCase):
    def test_content_tokens_drop_stopwords(self):
        tokens = content_tokens("The index is refreshed every hour")
        self.assertNotIn("the", tokens)
        self.assertIn("index", tokens)
        self.assertIn("hour", tokens)

    def test_light_stemming_matches_variants(self):
        self.assertEqual(content_tokens("reduces"), content_tokens("reduced"))

    def test_numbers_normalised(self):
        self.assertEqual(extract_numbers("1,200 questions, 42% gain, 3.50 ratio"),
                         {"1200", "42", "3.5"})

    def test_numbers_ignore_citation_markers_context(self):
        self.assertIn("2026", extract_numbers("released in 2026 with care"))

    def test_dates_iso_and_month(self):
        dates = extract_dates("On March 5, 2026 and 2026-04-01 it shipped.")
        self.assertIn("2026-03-05", dates)
        self.assertIn("2026-04-01", dates)
        self.assertIn("2026", dates)

    def test_month_year_date(self):
        self.assertIn("2026-12", extract_dates("planned for December 2026"))

    def test_entities_multiword_and_acronym(self):
        entities = extract_entities(
            "The answer cites the World Health Organization and the WHO brief."
        )
        self.assertTrue(any("world health" in e for e in entities))
        self.assertIn("who", entities)

    def test_sentence_initial_word_not_entity(self):
        entities = extract_entities("Retrieval improves answer grounding quality.")
        self.assertNotIn("retrieval", entities)

    def test_negation_detection(self):
        self.assertTrue(has_negation("The system does not store raw prompts."))
        self.assertFalse(has_negation("The system stores raw prompts."))

    def test_overlap_score_bounds(self):
        self.assertEqual(overlap_score(set(), {"a"}), 0.0)
        self.assertEqual(overlap_score({"a", "b"}, {"a", "b", "c"}), 1.0)
        self.assertEqual(overlap_score({"a", "b"}, {"a"}), 0.5)


if __name__ == "__main__":
    unittest.main()
