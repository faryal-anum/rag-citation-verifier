"""Run the bundled sample case and write JSON, Markdown and HTML reports.

Usage:
    python examples/demo.py [output_dir]

The default output directory is ``examples/output``. The sample answer is
deliberately imperfect: one number disagrees with its source, one claim has
no citation, and one claim is unsupported, so the gate verdict is WARN.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rag_citation_verifier import Source, verify_answer  # noqa: E402
from rag_citation_verifier.cli import print_summary, write_reports  # noqa: E402
from rag_citation_verifier.sample import SAMPLE_CASE  # noqa: E402


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "output"
    sources = [Source.from_dict(item, i + 1)
               for i, item in enumerate(SAMPLE_CASE["sources"])]
    report = verify_answer(SAMPLE_CASE["answer"], sources)
    print_summary(report)
    print()
    for path in write_reports(report, out_dir):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
