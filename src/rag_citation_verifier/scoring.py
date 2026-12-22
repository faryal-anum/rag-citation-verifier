"""Verification scoring: classification, citation metrics, release gate."""

from __future__ import annotations

from dataclasses import dataclass, field

from .claims import (
    Claim,
    Source,
    content_tokens,
    extract_dates,
    extract_entities,
    extract_numbers,
    has_negation,
    overlap_score,
    split_claims,
)

SUPPORTED = "supported"
PARTIAL = "partial"
UNSUPPORTED = "unsupported"

# A cited source must cover this share of a claim's content tokens before
# the claim can be called supported. The band between the two thresholds
# is "partial": related evidence exists, but a human should read it.
SUPPORT_THRESHOLD = 0.62
PARTIAL_THRESHOLD = 0.34
# A citation counts as precise when its source at least partially covers
# the claim it is attached to.
CITATION_SUPPORT_THRESHOLD = 0.34


@dataclass(frozen=True)
class GateConfig:
    """Release gate thresholds. Defaults are deliberately strict."""

    pass_score: float = 80.0
    warn_score: float = 60.0
    max_unsupported: int = 0
    max_invalid_citations: int = 0


@dataclass
class ClaimResult:
    claim: Claim
    status: str
    support: float                 # best cited-source overlap, 0..1
    best_source_id: int | None     # best matching source overall
    best_source_support: float
    cited_support: dict[int, float] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    missing_numbers: list[str] = field(default_factory=list)
    missing_dates: list[str] = field(default_factory=list)
    missing_entities: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "index": self.claim.index,
            "text": self.claim.text,
            "citations": self.claim.citations,
            "status": self.status,
            "support": round(self.support, 3),
            "best_source_id": self.best_source_id,
            "best_source_support": round(self.best_source_support, 3),
            "cited_support": {str(k): round(v, 3)
                              for k, v in self.cited_support.items()},
            "flags": self.flags,
            "missing_numbers": self.missing_numbers,
            "missing_dates": self.missing_dates,
            "missing_entities": self.missing_entities,
        }


@dataclass
class VerificationReport:
    answer: str
    sources: list[Source]
    results: list[ClaimResult]
    groundedness: float            # 0..100
    citation_precision: float      # 0..1
    citation_recall: float         # 0..1
    source_coverage: float         # 0..1, share of sources ever cited well
    gate: str                      # PASS, WARN or FAIL
    gate_reasons: list[str] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        counts = {SUPPORTED: 0, PARTIAL: 0, UNSUPPORTED: 0}
        for result in self.results:
            counts[result.status] += 1
        return counts

    @property
    def invalid_citations(self) -> int:
        return sum(1 for r in self.results for f in r.flags
                   if f.startswith("invalid_citation"))

    def to_dict(self) -> dict:
        return {
            "groundedness": round(self.groundedness, 1),
            "gate": self.gate,
            "gate_reasons": self.gate_reasons,
            "citation_precision": round(self.citation_precision, 3),
            "citation_recall": round(self.citation_recall, 3),
            "source_coverage": round(self.source_coverage, 3),
            "counts": self.counts,
            "total_claims": len(self.results),
            "total_sources": len(self.sources),
            "claims": [r.to_dict() for r in self.results],
            "sources": [{"id": s.id, "title": s.title, "url": s.url}
                        for s in self.sources],
        }


class _SourceIndex:
    """Precomputed lexical features for one source."""

    def __init__(self, source: Source) -> None:
        self.source = source
        combined = f"{source.title}. {source.text}"
        self.tokens = content_tokens(combined)
        self.numbers = extract_numbers(combined)
        self.dates = extract_dates(combined)
        self.entities = extract_entities(combined)
        self.negated = has_negation(source.text)
        self.lower_text = combined.lower()


def verify_claim(claim: Claim, indexes: dict[int, _SourceIndex]) -> ClaimResult:
    flags: list[str] = []
    cited_support: dict[int, float] = {}
    for citation in claim.citations:
        index = indexes.get(citation)
        if index is None:
            flags.append(f"invalid_citation:[{citation}]")
        else:
            cited_support[citation] = overlap_score(claim.tokens, index.tokens)

    best_id, best_support = None, 0.0
    for source_id, index in indexes.items():
        score = overlap_score(claim.tokens, index.tokens)
        if score > best_support:
            best_id, best_support = source_id, score

    cited_best = max(cited_support.values(), default=0.0)
    # Detail checks run against the best cited source when one exists,
    # otherwise against the best matching source overall.
    reference_id = None
    if cited_support:
        reference_id = max(cited_support, key=cited_support.get)
    elif best_id is not None:
        reference_id = best_id
    reference = indexes.get(reference_id) if reference_id else None

    missing_numbers: list[str] = []
    missing_dates: list[str] = []
    missing_entities: list[str] = []
    if reference is not None:
        missing_numbers = sorted(claim.numbers - reference.numbers)
        # A full date is satisfied by its year appearing in the source.
        missing_dates = sorted(
            d for d in claim.dates
            if d not in reference.dates and d[:4] not in reference.dates
        )
        missing_entities = sorted(
            e for e in claim.entities
            if e not in reference.entities and e not in reference.lower_text
        )
    if missing_numbers:
        flags.append("number_not_in_source:" + ",".join(missing_numbers))
    if missing_dates:
        flags.append("date_not_in_source:" + ",".join(missing_dates))
    if missing_entities:
        flags.append("entity_not_in_source:" + ",".join(missing_entities))
    if (reference is not None and cited_best >= PARTIAL_THRESHOLD
            and claim.negated != reference.negated):
        flags.append("negation_mismatch_possible")

    detail_mismatch = bool(missing_numbers or missing_dates or missing_entities)
    if not claim.citations:
        flags.append("missing_citation")
        status = PARTIAL if best_support >= PARTIAL_THRESHOLD else UNSUPPORTED
    elif not cited_support:
        status = UNSUPPORTED
    elif cited_best >= SUPPORT_THRESHOLD and not detail_mismatch:
        status = SUPPORTED
    elif cited_best >= PARTIAL_THRESHOLD or (
            cited_best >= SUPPORT_THRESHOLD and detail_mismatch):
        status = PARTIAL
        if detail_mismatch and cited_best >= SUPPORT_THRESHOLD:
            flags.append("supported_wording_but_detail_mismatch")
    else:
        status = UNSUPPORTED
        if best_support >= SUPPORT_THRESHOLD and best_id not in claim.citations:
            flags.append(f"supported_by_uncited_source:[{best_id}]")

    return ClaimResult(
        claim=claim, status=status, support=cited_best,
        best_source_id=best_id, best_source_support=best_support,
        cited_support=cited_support, flags=flags,
        missing_numbers=missing_numbers, missing_dates=missing_dates,
        missing_entities=missing_entities,
    )


def verify_answer(
    answer: str,
    sources: list[Source],
    gate: GateConfig | None = None,
) -> VerificationReport:
    """Verify every claim in ``answer`` against the retrieved ``sources``."""
    if not answer or not answer.strip():
        raise ValueError("answer must not be empty")
    if not sources:
        raise ValueError("at least one source is required")
    ids = [s.id for s in sources]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate source ids: {sorted(ids)}")

    gate = gate or GateConfig()
    indexes = {s.id: _SourceIndex(s) for s in sources}
    claims = split_claims(answer)
    results = [verify_claim(claim, indexes) for claim in claims]

    # Citation precision: of all citation markers that point at a real
    # source, how many actually support the claim they are attached to?
    precise = total_citations = 0
    well_cited_sources: set[int] = set()
    for result in results:
        for source_id, score in result.cited_support.items():
            total_citations += 1
            if score >= CITATION_SUPPORT_THRESHOLD:
                precise += 1
                well_cited_sources.add(source_id)
    precision = precise / total_citations if total_citations else 0.0

    # Citation recall: share of claims carrying at least one supporting
    # citation. A claim with no citation can never count here.
    recalled = sum(
        1 for r in results
        if any(s >= CITATION_SUPPORT_THRESHOLD for s in r.cited_support.values())
    )
    recall = recalled / len(results) if results else 0.0
    coverage = len(well_cited_sources) / len(sources) if sources else 0.0

    if results:
        mean_support = sum(min(r.support, 1.0) for r in results) / len(results)
        mismatched = sum(1 for r in results if r.missing_numbers
                         or r.missing_dates or r.missing_entities)
        detail_rate = 1.0 - mismatched / len(results)
        groundedness = 100.0 * (
            0.55 * mean_support
            + 0.20 * precision
            + 0.15 * recall
            + 0.10 * detail_rate
        )
    else:
        groundedness = 0.0

    counts = {SUPPORTED: 0, PARTIAL: 0, UNSUPPORTED: 0}
    for result in results:
        counts[result.status] += 1
    invalid = sum(1 for r in results for f in r.flags
                  if f.startswith("invalid_citation"))

    reasons: list[str] = []
    if not results:
        reasons.append("no checkable claims found in the answer")
    if groundedness < gate.pass_score:
        reasons.append(
            f"groundedness {groundedness:.1f} below pass threshold "
            f"{gate.pass_score:.0f}")
    if counts[UNSUPPORTED] > gate.max_unsupported:
        reasons.append(
            f"{counts[UNSUPPORTED]} unsupported claim(s), "
            f"at most {gate.max_unsupported} allowed")
    if invalid > gate.max_invalid_citations:
        reasons.append(f"{invalid} invalid citation marker(s)")

    if not reasons:
        verdict = "PASS"
    elif groundedness >= gate.warn_score and results:
        verdict = "WARN"
    else:
        verdict = "FAIL"

    return VerificationReport(
        answer=answer, sources=sources, results=results,
        groundedness=round(groundedness, 1),
        citation_precision=precision, citation_recall=recall,
        source_coverage=coverage, gate=verdict, gate_reasons=reasons,
    )
