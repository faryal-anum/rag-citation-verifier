import unittest

from rag_citation_verifier import GateConfig, Source, verify_answer
from rag_citation_verifier.sample import SAMPLE_CASE

SOURCE = Source(
    id=1,
    title="Index operations",
    text="The search index refreshes every hour and keeps a rollback copy.",
)
SOURCE2 = Source(
    id=2,
    title="Evaluation",
    text="Citation checking raised answer accuracy by 24 percent in testing.",
)


def verify(answer, sources=(SOURCE, SOURCE2), **gate_kwargs):
    gate = GateConfig(**gate_kwargs) if gate_kwargs else None
    return verify_answer(answer, list(sources), gate=gate)


class TestClassification(unittest.TestCase):
    def test_supported_claim(self):
        report = verify("The search index refreshes every hour [1].")
        self.assertEqual(report.results[0].status, "supported")
        self.assertGreaterEqual(report.results[0].support, 0.62)

    def test_unsupported_claim(self):
        report = verify("The cafeteria serves free lunch on Fridays [1].")
        self.assertEqual(report.results[0].status, "unsupported")

    def test_partial_claim(self):
        report = verify(
            "The search index refreshes quickly for every customer region [1]."
        )
        self.assertEqual(report.results[0].status, "partial")

    def test_missing_citation_capped_at_partial(self):
        report = verify("The search index refreshes every hour.")
        result = report.results[0]
        self.assertEqual(result.status, "partial")
        self.assertIn("missing_citation", result.flags)

    def test_missing_citation_unsupported_when_unmatched(self):
        report = verify("Quarterly revenue doubled across every region.")
        self.assertEqual(report.results[0].status, "unsupported")

    def test_invalid_citation_is_unsupported_and_flagged(self):
        report = verify("The search index refreshes every hour [9].")
        result = report.results[0]
        self.assertEqual(result.status, "unsupported")
        self.assertIn("invalid_citation:[9]", result.flags)
        self.assertEqual(report.invalid_citations, 1)

    def test_number_mismatch_downgrades_to_partial(self):
        report = verify(
            "Citation checking raised answer accuracy by 42 percent [2]."
        )
        result = report.results[0]
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.missing_numbers, ["42"])
        self.assertTrue(any(f.startswith("number_not_in_source")
                            for f in result.flags))

    def test_matching_number_stays_supported(self):
        report = verify(
            "Citation checking raised answer accuracy by 24 percent [2]."
        )
        self.assertEqual(report.results[0].status, "supported")

    def test_date_mismatch_flagged(self):
        report = verify(
            "The search index refreshes every hour since March 5, 2019 [1]."
        )
        self.assertTrue(report.results[0].missing_dates)

    def test_entity_mismatch_flagged(self):
        report = verify(
            "The search index refreshes every hour for the World Health "
            "Organization [1]."
        )
        self.assertTrue(report.results[0].missing_entities)

    def test_supported_by_uncited_source_flag(self):
        report = verify("Citation checking raised answer accuracy [1].")
        result = report.results[0]
        self.assertEqual(result.status, "unsupported")
        self.assertIn("supported_by_uncited_source:[2]", result.flags)

    def test_best_source_reported(self):
        report = verify("Citation checking raised answer accuracy [2].")
        self.assertEqual(report.results[0].best_source_id, 2)


class TestMetricsAndGate(unittest.TestCase):
    def test_perfect_answer_passes(self):
        report = verify(
            "The search index refreshes every hour [1]. "
            "Citation checking raised answer accuracy by 24 percent [2]."
        )
        self.assertEqual(report.gate, "PASS")
        self.assertGreaterEqual(report.groundedness, 80)
        self.assertEqual(report.citation_precision, 1.0)
        self.assertEqual(report.citation_recall, 1.0)

    def test_sample_case_warns(self):
        sources = [Source.from_dict(s, i + 1)
                   for i, s in enumerate(SAMPLE_CASE["sources"])]
        report = verify_answer(SAMPLE_CASE["answer"], sources)
        self.assertEqual(report.gate, "WARN")
        self.assertEqual(report.counts,
                         {"supported": 2, "partial": 2, "unsupported": 1})
        self.assertAlmostEqual(report.citation_precision, 0.75)
        self.assertAlmostEqual(report.citation_recall, 0.6)

    def test_hallucinated_answer_fails(self):
        report = verify(
            "The cafeteria serves free lunch on Fridays [1]. "
            "Revenue tripled overnight across all regions [2]."
        )
        self.assertEqual(report.gate, "FAIL")
        self.assertTrue(report.gate_reasons)

    def test_groundedness_within_bounds(self):
        report = verify("The search index refreshes every hour [1].")
        self.assertGreaterEqual(report.groundedness, 0)
        self.assertLessEqual(report.groundedness, 100)

    def test_source_coverage(self):
        report = verify("The search index refreshes every hour [1].")
        self.assertEqual(report.source_coverage, 0.5)

    def test_custom_gate_thresholds(self):
        answer = ("The search index refreshes every hour [1]. "
                  "The cafeteria serves free lunch on Fridays [1].")
        strict = verify(answer)
        relaxed = verify(answer, pass_score=40, warn_score=20, max_unsupported=1)
        self.assertNotEqual(strict.gate, "PASS")
        self.assertEqual(relaxed.gate, "PASS")

    def test_counts_sum_to_claims(self):
        report = verify(
            "The search index refreshes every hour [1]. "
            "The cafeteria serves free lunch on Fridays [1]."
        )
        self.assertEqual(sum(report.counts.values()), len(report.results))

    def test_to_dict_shape(self):
        data = verify("The search index refreshes every hour [1].").to_dict()
        for key in ("groundedness", "gate", "citation_precision",
                    "citation_recall", "counts", "claims", "sources"):
            self.assertIn(key, data)
        self.assertEqual(data["claims"][0]["status"], "supported")


class TestValidation(unittest.TestCase):
    def test_empty_answer_rejected(self):
        with self.assertRaises(ValueError):
            verify_answer("   ", [SOURCE])

    def test_no_sources_rejected(self):
        with self.assertRaises(ValueError):
            verify_answer("The search index refreshes every hour [1].", [])

    def test_duplicate_source_ids_rejected(self):
        with self.assertRaises(ValueError):
            verify_answer("The search index refreshes every hour [1].",
                          [SOURCE, SOURCE])

    def test_source_from_dict_defaults(self):
        source = Source.from_dict({"text": "hello world"}, 3)
        self.assertEqual(source.id, 3)
        self.assertEqual(source.title, "Source 3")


if __name__ == "__main__":
    unittest.main()
