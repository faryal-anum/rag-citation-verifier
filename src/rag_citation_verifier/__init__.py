"""RAG Citation Verifier: claim level grounding checks for LLM answers.

Quick start::

    from rag_citation_verifier import Source, verify_answer

    report = verify_answer(
        "The index refreshes every hour [1].",
        [Source(id=1, title="Ops notes",
                text="The search index refreshes every hour.")],
    )
    print(report.groundedness, report.gate)
"""

from .claims import Claim, Source, split_claims, split_sentences
from .report import to_html, to_json, to_markdown
from .scoring import (
    ClaimResult,
    GateConfig,
    VerificationReport,
    verify_answer,
    verify_claim,
)

__version__ = "1.0.0"
__author__ = "Faryal Anum"

__all__ = [
    "Claim",
    "ClaimResult",
    "GateConfig",
    "Source",
    "VerificationReport",
    "split_claims",
    "split_sentences",
    "to_html",
    "to_json",
    "to_markdown",
    "verify_answer",
    "verify_claim",
    "__version__",
]
