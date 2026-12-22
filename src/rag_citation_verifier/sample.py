"""Bundled sample case used by ``python -m rag_citation_verifier examples``.

The sample is deliberately imperfect: it contains supported claims, one
claim whose number disagrees with its source, one claim with no citation,
and one unsupported claim, so every report section has something to show.
"""

from __future__ import annotations

SAMPLE_CASE: dict = {
    "answer": (
        "Retrieval augmented generation grounds model answers in retrieved "
        "documents instead of relying only on model memory [1]. "
        "Citation checking raised answer accuracy by 42 percent in the "
        "internal evaluation [2]. "
        "The evaluation covered 1,200 questions across support, policy and "
        "product documentation [2]. "
        "Reviewers preferred cited answers because each claim could be "
        "traced back to a source passage. "
        "The same system also cut infrastructure cost by 90 percent "
        "overnight [3]."
    ),
    "sources": [
        {
            "id": 1,
            "title": "Grounding answers with retrieval",
            "text": (
                "Retrieval augmented generation grounds model answers in "
                "retrieved documents rather than relying only on model "
                "memory, which makes each answer traceable to evidence."
            ),
            "url": "https://example.org/rag-grounding",
        },
        {
            "id": 2,
            "title": "Citation checking evaluation",
            "text": (
                "In the internal evaluation, citation checking raised "
                "answer accuracy by 24 percent. The evaluation covered "
                "1200 questions across support, policy and product "
                "documentation, and reviewers preferred cited answers."
            ),
            "url": "https://example.org/citation-evaluation",
        },
        {
            "id": 3,
            "title": "Deployment notes",
            "text": (
                "The deployment notes describe index refresh schedules, "
                "cache warming and rollback steps for the search service."
            ),
            "url": "https://example.org/deployment-notes",
        },
    ],
}
