# RAG Citation Verifier

### Check every claim in an LLM answer against the sources it cites, before the answer ships.

![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB)
![Dependencies](https://img.shields.io/badge/Dependencies-none-34D399)
![Tests](https://img.shields.io/badge/Tests-54%20passing-8B7CF0)
![License](https://img.shields.io/badge/License-MIT-FBBF24)

Retrieval augmented generation can still hallucinate with citations attached:
the marker looks reassuring, but the cited passage may say something else,
carry a different number, or not support the sentence at all. RAG Citation
Verifier splits an answer into sentence level claims, parses each `[n]`
citation marker, and verifies every claim against its retrieved sources with
transparent lexical checks. Each claim is classified **supported**,
**partial**, or **unsupported**, the answer receives a 0 to 100
**groundedness score**, and a **release gate** decides PASS, WARN, or FAIL,
so one invented claim can never hide inside a good average.

![RAG Citation Verifier dashboard](assets/dashboard.svg)

*Sample dashboard from the bundled case in `examples/sample_case.json`: the
answer is mostly grounded, but one number disagrees with its source and one
claim is unsupported, so the gate warns instead of passing.*

## What it checks

| Check | How it works | What it catches |
|---|---|---|
| Claim splitting | Sentence segmentation that protects abbreviations and decimals | Claims hiding inside long answers |
| Citation parsing | `[1]`, `[2]` markers mapped to retrieved sources | Missing and invalid citation markers |
| Token overlap | Share of a claim's content tokens present in the cited source | Citations attached to unrelated passages |
| Number check | Normalised numbers compared with the cited source | "42 percent" when the source says 24 |
| Date check | ISO dates, month dates, and years compared | Stale or invented dates |
| Entity check | Capitalised names and acronyms compared | Claims about organisations the source never mentions |
| Negation flag | Claim and source polarity compared | "does not store" versus "stores" |
| Citation precision | Supporting citations divided by all citations | Decorative citations |
| Citation recall | Claims with a supporting citation divided by all claims | Uncited claims |
| Release gate | Score, unsupported count, and invalid markers | Shipping ungrounded answers |

## Architecture

```mermaid
flowchart LR
    A[LLM answer with citation markers] --> B[Claim splitter]
    C[Retrieved sources] --> D[Source index]
    B --> E[Per claim verification]
    D --> E
    E --> F[Token overlap]
    E --> G[Number, date, entity checks]
    E --> H[Negation flag]
    F --> I[Supported / partial / unsupported]
    G --> I
    H --> I
    I --> J[Groundedness score 0 to 100]
    I --> K[Citation precision and recall]
    J --> L[Release gate PASS / WARN / FAIL]
    K --> L
    L --> M[JSON report]
    L --> N[Markdown report]
    L --> O[HTML dashboard]
    L --> P[CLI exit code for pipelines]
```

## Quickstart

No dependencies. Python 3.11 or newer.

```bash
git clone https://github.com/faryal-anum/rag-citation-verifier.git
cd rag-citation-verifier
python examples/demo.py
```

Or run the bundled sample through the CLI:

```bash
PYTHONPATH=src python -m rag_citation_verifier examples
```

Verify your own case. A case file is JSON with an `answer` string and a
`sources` list; each source has an `id` (the number cited as `[id]`), a
`title`, the retrieved `text`, and an optional `url`:

```bash
PYTHONPATH=src python -m rag_citation_verifier check examples/sample_case.json
PYTHONPATH=src python -m rag_citation_verifier check examples/sample_case.json --out-dir reports
```

Separate answer and sources files work too:

```bash
PYTHONPATH=src python -m rag_citation_verifier check \
    --answer answer.txt --sources sources.json --out-dir reports --strict
```

Exit codes are pipeline friendly: `0` when the gate passes (or warns without
`--strict`), `1` when the gate fails, `2` for input errors. Thresholds are
configurable with `--pass-score`, `--warn-score`, and `--max-unsupported`.

## Example output

The bundled sample answer has five claims. Two are supported, one carries a
number that disagrees with its source, one has no citation, and one is
unsupported:

| # | Status | Support | Citations | Claim | Flags |
|---:|---|---:|---|---|---|
| 1 | Supported | 0.91 | [1] | Retrieval augmented generation grounds model answers in retrieved documents instead of relying only on model memory. | - |
| 2 | Partial | 1.00 | [2] | Citation checking raised answer accuracy by 42 percent in the internal evaluation. | number_not_in_source:42 |
| 3 | Supported | 0.89 | [2] | The evaluation covered 1,200 questions across support, policy and product documentation. | - |
| 4 | Partial | 0.00 | none | Reviewers preferred cited answers because each claim could be traced back to a source passage. | missing_citation |
| 5 | Unsupported | 0.00 | [3] | The same system also cut infrastructure cost by 90 percent overnight. | number_not_in_source:90 |

Groundedness **60.8 / 100**, citation precision **0.75**, citation recall
**0.60**, source coverage **0.67**, release gate **WARN**. Claim 2 is the
interesting one: its wording matches the source perfectly, but the number is
wrong, so it is downgraded to partial instead of passing quietly.

## Python API

```python
from rag_citation_verifier import Source, verify_answer, to_markdown

report = verify_answer(
    "The search index refreshes every hour [1].",
    [Source(id=1, title="Operations notes",
            text="The search index refreshes every hour and keeps a rollback copy.")],
)
print(report.groundedness, report.gate)   # score and PASS / WARN / FAIL
print(to_markdown(report))
```

## How scoring works

- A claim is **supported** when its best cited source covers at least 62% of
  its content tokens and no number, date, or entity mismatch is found.
- **Partial** covers the honest middle: related evidence exists (at least 34%
  overlap), the wording matches but a detail disagrees, or the claim is
  plausible but carries no citation.
- **Unsupported** means the cited source does not cover the claim, or the
  citation marker points at a source that does not exist.
- **Groundedness** blends mean claim support (55%), citation precision (20%),
  citation recall (15%), and detail accuracy (10%) into 0 to 100.
- The **gate** passes only when the score clears the threshold with zero
  unsupported claims and zero invalid markers by default.

Full reasoning, thresholds, and trade offs are in
[docs/design.md](docs/design.md).

## Design decisions

- **Deterministic and dependency free.** The same answer and sources always
  produce the same verdict, in any pipeline, with nothing to install.
- **Auditable over clever.** Every classification ships with its support
  score and machine readable flags, so a reviewer can see exactly why a
  claim was downgraded.
- **Details are checked separately from wording.** Numbers, dates, and
  entities are where fluent hallucinations usually hide, so they get their
  own checks instead of being averaged into token overlap.
- **The gate is stricter than the score.** A high average cannot outvote an
  unsupported claim; blocking problems stay visible.

## Honest limitations

- Lexical overlap is not entailment. A paraphrase that uses very different
  vocabulary can score as partial even when it is faithful, and a claim that
  reuses source words with a changed meaning can score too high. Treat this
  as a fast, auditable first pass that routes human or model based review to
  the claims that need it, not as proof of truth.
- Claim splitting is sentence level. A sentence containing two claims with
  one citation is verified as a unit.
- Entity detection is capitalisation based and English oriented; it will
  miss lowercase names and some non English text.
- The negation check is a flag for review, not a verdict, because source
  chunks often contain both polarities in different sentences.

## Project layout

```text
src/rag_citation_verifier/
    claims.py    claim splitting, citation parsing, feature extraction
    scoring.py   classification, citation metrics, groundedness, gate
    report.py    JSON, Markdown and HTML reports
    cli.py       check and examples commands
    sample.py    bundled sample case
examples/        demo script and sample case JSON
tests/           54 unit tests (claims, scoring, reports, CLI)
docs/design.md   design notes and threshold reasoning
assets/          dashboard board
```

## Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Author

Faryal Anum, Software Engineer. Built as part of a trustworthy AI toolkit
series alongside an AI auditor and an LLM consistency testing toolkit.

## License

MIT. See [LICENSE](LICENSE).
