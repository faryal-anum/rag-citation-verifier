"""JSON, Markdown and self-contained HTML reports."""

from __future__ import annotations

import html
import json

from .scoring import VerificationReport

_STATUS_ICON = {"supported": "Supported", "partial": "Partial",
                "unsupported": "Unsupported"}
_STATUS_COLOR = {"supported": "#15803d", "partial": "#b45309",
                 "unsupported": "#b91c1c"}
_GATE_COLOR = {"PASS": "#15803d", "WARN": "#b45309", "FAIL": "#b91c1c"}


def to_json(report: VerificationReport, indent: int = 2) -> str:
    return json.dumps(report.to_dict(), indent=indent, ensure_ascii=False)


def to_markdown(report: VerificationReport) -> str:
    counts = report.counts
    lines = [
        "# RAG Citation Verification Report",
        "",
        f"**Groundedness:** {report.groundedness:.1f} / 100  ",
        f"**Release gate:** {report.gate}  ",
        f"**Citation precision:** {report.citation_precision:.2f}  ",
        f"**Citation recall:** {report.citation_recall:.2f}  ",
        f"**Source coverage:** {report.source_coverage:.2f}",
        "",
        "| Supported | Partial | Unsupported | Claims | Sources |",
        "|---:|---:|---:|---:|---:|",
        f"| {counts['supported']} | {counts['partial']} | "
        f"{counts['unsupported']} | {len(report.results)} | "
        f"{len(report.sources)} |",
        "",
    ]
    if report.gate_reasons:
        lines += ["## Gate reasons", ""]
        lines += [f"- {reason}" for reason in report.gate_reasons]
        lines.append("")
    lines += [
        "## Claims",
        "",
        "| # | Status | Support | Citations | Claim | Flags |",
        "|---:|---|---:|---|---|---|",
    ]
    for result in report.results:
        citations = ", ".join(f"[{c}]" for c in result.claim.citations) or "none"
        claim = result.claim.text.replace("|", "\\|")
        flags = "; ".join(result.flags) or "-"
        lines.append(
            f"| {result.claim.index} | {_STATUS_ICON[result.status]} | "
            f"{result.support:.2f} | {citations} | {claim} | {flags} |"
        )
    lines += ["", "## Sources", ""]
    for source in report.sources:
        suffix = f" ({source.url})" if source.url else ""
        lines.append(f"- [{source.id}] {source.title}{suffix}")
    lines += [
        "",
        "_Lexical verification is a first auditable pass, not proof of "
        "entailment. Partial and unsupported claims need human review._",
        "",
    ]
    return "\n".join(lines)


def to_html(report: VerificationReport) -> str:
    counts = report.counts
    gate_color = _GATE_COLOR[report.gate]
    score = report.groundedness
    rows = []
    for result in report.results:
        color = _STATUS_COLOR[result.status]
        citations = ", ".join(f"[{c}]" for c in result.claim.citations) or "none"
        flags = "<br>".join(html.escape(f) for f in result.flags) or "-"
        rows.append(
            "<tr>"
            f"<td>{result.claim.index}</td>"
            f'<td><span class="badge" style="background:{color}">'
            f"{_STATUS_ICON[result.status]}</span></td>"
            f"<td>{result.support:.2f}</td>"
            f"<td>{html.escape(citations)}</td>"
            f"<td>{html.escape(result.claim.text)}</td>"
            f"<td class=\"flags\">{flags}</td>"
            "</tr>"
        )
    reasons = "".join(f"<li>{html.escape(r)}</li>" for r in report.gate_reasons)
    reasons_block = f"<h2>Gate reasons</h2><ul>{reasons}</ul>" if reasons else ""
    sources = "".join(
        f"<li>[{s.id}] {html.escape(s.title)}"
        + (f' &middot; <a href="{html.escape(s.url, quote=True)}">link</a>'
           if s.url else "")
        + "</li>"
        for s in report.sources
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RAG Citation Verification Report</title>
<style>
  body {{ font-family: -apple-system, "Segoe UI", Roboto, sans-serif;
         margin: 0; background: #0f172a; color: #e2e8f0; }}
  main {{ max-width: 1080px; margin: 0 auto; padding: 40px 24px 64px; }}
  h1 {{ font-size: 28px; margin: 0 0 4px; }}
  .sub {{ color: #94a3b8; margin-bottom: 28px; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
            gap: 14px; margin-bottom: 28px; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 14px;
           padding: 18px; }}
  .card .label {{ color: #94a3b8; font-size: 12px; text-transform: uppercase;
                  letter-spacing: .08em; }}
  .card .value {{ font-size: 30px; font-weight: 700; margin-top: 6px; }}
  .bar {{ height: 10px; background: #334155; border-radius: 999px; overflow: hidden;
          margin: 8px 0 28px; }}
  .bar > div {{ height: 100%; width: {score:.1f}%; background: {gate_color}; }}
  table {{ width: 100%; border-collapse: collapse; background: #1e293b;
           border-radius: 14px; overflow: hidden; font-size: 14px; }}
  th, td {{ text-align: left; padding: 12px 14px; border-bottom: 1px solid #334155;
            vertical-align: top; }}
  th {{ color: #94a3b8; font-size: 12px; text-transform: uppercase; }}
  .badge {{ color: #fff; padding: 3px 10px; border-radius: 999px; font-size: 12px;
            font-weight: 600; white-space: nowrap; }}
  .flags {{ color: #fbbf24; font-family: ui-monospace, monospace; font-size: 12px; }}
  a {{ color: #38bdf8; }}
  footer {{ color: #64748b; margin-top: 28px; font-size: 13px; }}
</style>
</head>
<body>
<main>
  <h1>RAG Citation Verification</h1>
  <p class="sub">Claim level grounding check of an LLM answer against its retrieved sources.</p>
  <div class="cards">
    <div class="card"><div class="label">Groundedness</div>
      <div class="value">{score:.1f}<small> / 100</small></div></div>
    <div class="card"><div class="label">Release gate</div>
      <div class="value" style="color:{gate_color}">{report.gate}</div></div>
    <div class="card"><div class="label">Citation precision</div>
      <div class="value">{report.citation_precision:.2f}</div></div>
    <div class="card"><div class="label">Citation recall</div>
      <div class="value">{report.citation_recall:.2f}</div></div>
    <div class="card"><div class="label">Claims</div>
      <div class="value">{counts['supported']} / {counts['partial']} / {counts['unsupported']}</div>
      <div class="label">supported / partial / unsupported</div></div>
  </div>
  <div class="bar"><div></div></div>
  {reasons_block}
  <h2>Claims</h2>
  <table>
    <tr><th>#</th><th>Status</th><th>Support</th><th>Cites</th><th>Claim</th><th>Flags</th></tr>
    {''.join(rows)}
  </table>
  <h2>Sources</h2>
  <ul>{sources}</ul>
  <footer>Lexical verification is a first auditable pass, not proof of entailment.
  Partial and unsupported claims need human review.</footer>
</main>
</body>
</html>
"""
