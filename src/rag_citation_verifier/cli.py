"""Command line interface.

Examples
--------
Verify a case file (JSON with ``answer`` and ``sources``)::

    python -m rag_citation_verifier check examples/sample_case.json

Verify separate answer and sources files, writing all three reports::

    python -m rag_citation_verifier check --answer answer.txt \
        --sources sources.json --out-dir reports

Run the bundled sample::

    python -m rag_citation_verifier examples

Exit codes: 0 when the gate passes (or warns without ``--strict``),
1 when the gate fails, 2 for usage or input errors.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .claims import Source
from .report import to_html, to_json, to_markdown
from .sample import SAMPLE_CASE
from .scoring import GateConfig, VerificationReport, verify_answer


def _sources_from(data: list) -> list[Source]:
    return [Source.from_dict(item, i + 1) for i, item in enumerate(data)]


def load_case(path: Path) -> tuple[str, list[Source]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "answer" not in data or "sources" not in data:
        raise ValueError("case file must be JSON with 'answer' and 'sources'")
    return str(data["answer"]), _sources_from(data["sources"])


def print_summary(report: VerificationReport, stream=None) -> None:
    stream = stream if stream is not None else sys.stdout
    counts = report.counts
    print(f"Groundedness      : {report.groundedness:.1f} / 100", file=stream)
    print(f"Release gate      : {report.gate}", file=stream)
    print(f"Citation precision: {report.citation_precision:.2f}", file=stream)
    print(f"Citation recall   : {report.citation_recall:.2f}", file=stream)
    print(f"Source coverage   : {report.source_coverage:.2f}", file=stream)
    print(
        f"Claims            : {counts['supported']} supported, "
        f"{counts['partial']} partial, {counts['unsupported']} unsupported",
        file=stream,
    )
    for reason in report.gate_reasons:
        print(f"  gate: {reason}", file=stream)
    print(file=stream)
    for result in report.results:
        cites = ",".join(f"[{c}]" for c in result.claim.citations) or "[-]"
        print(
            f"{result.claim.index}. [{result.status:11s}] "
            f"support={result.support:.2f} cites={cites} "
            f"{result.claim.text}",
            file=stream,
        )
        for flag in result.flags:
            print(f"     flag: {flag}", file=stream)


def write_reports(report: VerificationReport, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, content in (
        ("report.json", to_json(report)),
        ("report.md", to_markdown(report)),
        ("report.html", to_html(report)),
    ):
        path = out_dir / name
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rag-citation-verifier",
        description="Verify LLM answer claims against retrieved sources.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="verify an answer against sources")
    check.add_argument("case", nargs="?", type=Path,
                       help="JSON case file with 'answer' and 'sources'")
    check.add_argument("--answer", type=Path, help="plain text answer file")
    check.add_argument("--sources", type=Path,
                       help="JSON list of sources (id, title, text, url)")
    check.add_argument("--out-dir", type=Path,
                       help="write report.json, report.md and report.html here")
    check.add_argument("--format", choices=("summary", "json", "markdown"),
                       default="summary", help="stdout format (default summary)")
    check.add_argument("--pass-score", type=float, default=80.0)
    check.add_argument("--warn-score", type=float, default=60.0)
    check.add_argument("--max-unsupported", type=int, default=0)
    check.add_argument("--strict", action="store_true",
                       help="treat a WARN gate as a failing exit code")

    examples = sub.add_parser("examples", help="run the bundled sample case")
    examples.add_argument("--out-dir", type=Path,
                          help="write report.json, report.md and report.html here")
    examples.add_argument("--format", choices=("summary", "json", "markdown"),
                          default="summary")
    return parser


def _emit(report: VerificationReport, fmt: str, out_dir: Path | None) -> None:
    if fmt == "json":
        print(to_json(report))
    elif fmt == "markdown":
        print(to_markdown(report))
    else:
        print_summary(report)
    if out_dir is not None:
        for path in write_reports(report, out_dir):
            print(f"wrote {path}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "examples":
            answer = SAMPLE_CASE["answer"]
            sources = _sources_from(SAMPLE_CASE["sources"])
            report = verify_answer(answer, sources)
            _emit(report, args.format, args.out_dir)
            return 0

        if args.case is not None:
            answer, sources = load_case(args.case)
        elif args.answer is not None and args.sources is not None:
            answer = args.answer.read_text(encoding="utf-8")
            sources = _sources_from(
                json.loads(args.sources.read_text(encoding="utf-8")))
        else:
            print("error: give a case file, or both --answer and --sources",
                  file=sys.stderr)
            return 2

        gate = GateConfig(
            pass_score=args.pass_score,
            warn_score=args.warn_score,
            max_unsupported=args.max_unsupported,
        )
        report = verify_answer(answer, sources, gate=gate)
        _emit(report, args.format, args.out_dir)
        if report.gate == "FAIL" or (args.strict and report.gate == "WARN"):
            return 1
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
