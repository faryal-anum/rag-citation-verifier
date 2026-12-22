import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rag_citation_verifier import Source, to_html, to_json, to_markdown, verify_answer
from rag_citation_verifier.cli import main
from rag_citation_verifier.sample import SAMPLE_CASE


def sample_report():
    sources = [Source.from_dict(s, i + 1)
               for i, s in enumerate(SAMPLE_CASE["sources"])]
    return verify_answer(SAMPLE_CASE["answer"], sources)


class TestReports(unittest.TestCase):
    def test_json_report_parses(self):
        data = json.loads(to_json(sample_report()))
        self.assertEqual(data["gate"], "WARN")
        self.assertEqual(len(data["claims"]), 5)

    def test_markdown_report_sections(self):
        md = to_markdown(sample_report())
        for fragment in ("# RAG Citation Verification Report", "Groundedness",
                         "## Claims", "## Sources", "Unsupported"):
            self.assertIn(fragment, md)

    def test_html_report_self_contained(self):
        page = to_html(sample_report())
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("WARN", page)
        self.assertNotIn("http://cdn", page)
        self.assertNotIn("<script", page)

    def test_html_escapes_claim_text(self):
        report = verify_answer(
            "The <script>alert(1)</script> index refreshes every hour [1].",
            [Source(id=1, title="Ops",
                    text="The index refreshes every hour for search.")],
        )
        page = to_html(report)
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_examples_command(self):
        code, out, _ = self.run_cli(["examples"])
        self.assertEqual(code, 0)
        self.assertIn("Groundedness", out)
        self.assertIn("WARN", out)

    def test_examples_json_format(self):
        code, out, _ = self.run_cli(["examples", "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["total_claims"], 5)

    def test_check_case_file_pass_and_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.json"
            good.write_text(json.dumps({
                "answer": "The search index refreshes every hour [1].",
                "sources": [{"id": 1, "title": "Ops",
                             "text": "The search index refreshes every hour."}],
            }))
            code, out, _ = self.run_cli(["check", str(good)])
            self.assertEqual(code, 0)
            self.assertIn("PASS", out)

            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({
                "answer": "The cafeteria serves free lunch on Fridays [1].",
                "sources": [{"id": 1, "title": "Ops",
                             "text": "The search index refreshes every hour."}],
            }))
            code, out, _ = self.run_cli(["check", str(bad)])
            self.assertEqual(code, 1)
            self.assertIn("FAIL", out)

    def test_check_answer_and_sources_files_writes_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            answer = Path(tmp) / "answer.txt"
            answer.write_text("The search index refreshes every hour [1].")
            sources = Path(tmp) / "sources.json"
            sources.write_text(json.dumps(
                [{"id": 1, "title": "Ops",
                  "text": "The search index refreshes every hour."}]))
            out_dir = Path(tmp) / "reports"
            code, _, _ = self.run_cli([
                "check", "--answer", str(answer), "--sources", str(sources),
                "--out-dir", str(out_dir),
            ])
            self.assertEqual(code, 0)
            for name in ("report.json", "report.md", "report.html"):
                self.assertTrue((out_dir / name).is_file(), name)

    def test_check_missing_input_is_usage_error(self):
        code, _, err = self.run_cli(["check"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_check_missing_file_is_error(self):
        code, _, err = self.run_cli(["check", "/nonexistent/case.json"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_strict_turns_warn_into_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp) / "case.json"
            case.write_text(json.dumps(SAMPLE_CASE))
            code, _, _ = self.run_cli(["check", str(case)])
            self.assertEqual(code, 0)
            code, _, _ = self.run_cli(["check", str(case), "--strict"])
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
