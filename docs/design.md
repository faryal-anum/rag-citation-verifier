# Design Notes: RAG Citation Verifier

## Problem

A RAG answer with citation markers looks trustworthy even when it is not.
Three failure shapes show up again and again in production answers:

1. **Decorative citations.** The marker is present, but the cited passage is
   about something else.
2. **Detail drift.** The sentence follows the source closely, but a number,
   date, or name has quietly changed.
3. **Uncited or invented claims.** A fluent sentence with no marker, or a
   marker pointing at a source that was never retrieved.

A single similarity score cannot separate these. The verifier therefore
checks wording and details independently and reports both.

## Pipeline

1. **Split** the answer into sentence level claims, protecting abbreviations
   (`Dr.`, `e.g.`) and decimals (`92.5`) from ending sentences early.
   Fragments with fewer than three content tokens are not checkable claims
   and are skipped.
2. **Parse** `[n]` citation markers per claim and remove them from the
   claim text so markers never inflate overlap.
3. **Index** each source once: content tokens, numbers, dates, entities,
   negation, and lowercased text.
4. **Verify** each claim against its cited sources, and also find the best
   matching source overall. The second lookup powers the
   `supported_by_uncited_source` flag, which tells the author the evidence
   exists but the citation points elsewhere.
5. **Classify**, aggregate citation precision and recall, blend the
   groundedness score, and apply the release gate.
6. **Report** as JSON for pipelines, Markdown for documentation, and a
   self contained HTML page for humans.

## Classification thresholds

Support is the share of a claim's content tokens (stopwords removed, light
suffix stemming) present in a source.

| Band | Rule | Meaning |
|---|---|---|
| Supported | cited support at least 0.62, no detail mismatch | The cited evidence covers the claim |
| Partial | cited support at least 0.34, or strong wording with a detail mismatch, or plausible but uncited | Related evidence; a human should read it |
| Unsupported | cited support below 0.34, or only invalid markers | The citation does not back the claim |

The 0.62 line is deliberately above half: a claim whose majority vocabulary
is absent from its citation is not supported in any useful sense, while
faithful paraphrases that keep the key nouns and verbs usually clear it.
The 0.34 partial floor separates "same topic, needs review" from "unrelated
passage". Both are module constants in `scoring.py`, documented rather than
hidden, and the gate thresholds are configurable per run.

## Detail checks

Numbers, dates, and entities are extracted from the claim and compared with
the best cited source (or the best matching source when uncited):

- Numbers are normalised, so `1,200`, `1200`, and `1200.0` compare equal,
  and `42%` compares as `42`.
- A full date is satisfied when its year appears in the source, because
  retrieved chunks often carry the year without the exact day.
- Entities must appear in the source entity set or its raw text, which
  keeps acronym expansions from failing on casing.
- Negation polarity is compared only when overlap is already meaningful,
  and it produces a review flag rather than changing the classification,
  because chunks legitimately contain both polarities.

Any detail mismatch caps a claim at partial, even at perfect token overlap.
That rule exists for the most dangerous case: fluent wording, wrong number.

## Metrics

- **Citation precision** = citations whose source at least partially covers
  the claim, divided by all citations pointing at real sources. It measures
  whether markers mean anything.
- **Citation recall** = claims carrying at least one supporting citation,
  divided by all claims. It measures whether claims are backed at all.
- **Source coverage** = share of retrieved sources cited supportively at
  least once. Low coverage can mean retrieval returned noise, or the answer
  ignored good evidence.
- **Groundedness** = 100 × (0.55 mean claim support + 0.20 precision +
  0.15 recall + 0.10 detail accuracy). Support dominates because it is the
  claim level evidence; precision and recall keep citation behaviour honest;
  the detail term stops number drift from being free.

## Release gate

The gate is intentionally stricter than the score. PASS requires the score
to clear the pass threshold (default 80) **and** zero unsupported claims
**and** zero invalid citation markers. WARN means the score clears the warn
threshold (default 60) but something blocks a clean pass; FAIL is
everything else. Reasons are always listed, and the CLI exit code mirrors
the verdict so pipelines can block on it (`--strict` also blocks on WARN).

## Why lexical, not model based

Model based entailment judges are stronger semantically, but they are
non deterministic, cost money per call, and cannot run in every pipeline.
A deterministic lexical pass is instant, free, reproducible, and catches
the structural failures (wrong passage, missing marker, changed number)
that make up a large share of real citation problems. The honest boundary
is stated in the README: this is a first auditable pass that routes deeper
review to partial and unsupported claims, not a truth oracle. The report
format is designed so a model based judge can be layered on later, claim by
claim, using the same flags.

## Edge cases handled

- Duplicate source ids and empty inputs raise clear errors instead of
  producing a meaningless score.
- Invalid markers such as `[9]` with three sources are flagged per claim
  and counted by the gate.
- HTML output escapes claim text and URLs; a claim containing markup cannot
  inject into the report.
- Answers with headings and bullet lists are split line by line, so
  formatted answers verify the same as plain paragraphs.
