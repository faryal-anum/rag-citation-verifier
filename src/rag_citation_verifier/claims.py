"""Claim splitting and lexical feature extraction.

Everything here is deterministic and dependency free. The goal is not to
pretend that lexical overlap equals entailment; it is to make the first,
auditable pass over a RAG answer explicit: which sentence claims what, which
sources it cites, and which checkable details (numbers, dates, named
entities) a reviewer should look at first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CITATION_RE = re.compile(r"\[(\d{1,3})\]")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*|\d[\d,]*(?:\.\d+)?%?")
NUMBER_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?%?(?![\w])")
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
MONTH_DATE_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,)?\s+(\d{4})\b",
    re.IGNORECASE,
)
MONTH_YEAR_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+(\d{4})\b",
    re.IGNORECASE,
)
YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20\d{2}|21\d{2})\b")
ENTITY_RE = re.compile(
    r"\b(?:[A-Z][a-z]+(?:\s+(?:of|the|and|for)\s+|\s+)"
    r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*|[A-Z]{2,}(?:-\d+)?)\b"
)

STOPWORDS = frozenset(
    """
    a an the and or but if then else when while of at by for with about into
    through after over between out against during without before under around
    among is are was were be been being have has had do does did will would
    shall should can could may might must it its this that these those i you
    he she we they them his her their our your my me him us as to in on from
    not no nor so than too very also more most other some such only own same
    """.split()
)

NEGATIONS = frozenset(
    {"not", "no", "never", "none", "cannot", "can't", "doesn't", "don't",
     "isn't", "aren't", "wasn't", "weren't", "without", "fails", "failed"}
)

_ABBREVIATIONS = ("Dr.", "Mr.", "Mrs.", "Ms.", "Prof.", "e.g.", "i.e.", "etc.",
                  "U.S.", "U.K.", "vs.", "Fig.", "approx.")


@dataclass(frozen=True)
class Source:
    """One retrieved source chunk. ``id`` is the number cited as ``[id]``."""

    id: int
    title: str
    text: str
    url: str = ""

    @classmethod
    def from_dict(cls, data: dict, fallback_id: int) -> "Source":
        return cls(
            id=int(data.get("id", fallback_id)),
            title=str(data.get("title", f"Source {fallback_id}")),
            text=str(data.get("text", "")),
            url=str(data.get("url", "")),
        )


@dataclass
class Claim:
    """A single sentence level claim extracted from an answer."""

    index: int
    text: str                      # sentence with citation markers removed
    raw: str                       # sentence exactly as written
    citations: list[int] = field(default_factory=list)

    @property
    def tokens(self) -> set[str]:
        return content_tokens(self.text)

    @property
    def numbers(self) -> set[str]:
        return extract_numbers(self.text)

    @property
    def dates(self) -> set[str]:
        return extract_dates(self.text)

    @property
    def entities(self) -> set[str]:
        return extract_entities(self.text)

    @property
    def negated(self) -> bool:
        return has_negation(self.text)


def split_sentences(text: str) -> list[str]:
    """Split prose into sentences, protecting common abbreviations."""
    protected = text.strip()
    placeholders: dict[str, str] = {}
    for i, abbr in enumerate(_ABBREVIATIONS):
        token = f"\x00{i}\x00"
        if abbr in protected:
            placeholders[token] = abbr
            protected = protected.replace(abbr, token)
    # Decimal numbers such as 3.92 must not end a sentence either.
    protected = re.sub(r"(\d)\.(\d)",
                       lambda m: m.group(1) + "\x01" + m.group(2), protected)
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])", protected)
    sentences = []
    for part in parts:
        for token, abbr in placeholders.items():
            part = part.replace(token, abbr)
        part = part.replace("\x01", ".").strip()
        if part:
            sentences.append(part)
    return sentences


def split_claims(answer: str) -> list[Claim]:
    """Split an answer into claims and parse ``[n]`` citation markers.

    Lines that are headings, list markers, or fragments with fewer than
    three content tokens are skipped, because they make no checkable claim.
    """
    claims: list[Claim] = []
    for line in answer.splitlines():
        line = line.strip().lstrip("-*•0123456789. )").strip()
        if not line or line.startswith("#"):
            continue
        for sentence in split_sentences(line):
            citations = [int(n) for n in CITATION_RE.findall(sentence)]
            clean = CITATION_RE.sub("", sentence)
            clean = re.sub(r"\s+([.!?,;:])", r"\1", clean)
            clean = re.sub(r"\s{2,}", " ", clean).strip()
            if len(content_tokens(clean)) < 3:
                continue
            claims.append(
                Claim(index=len(claims) + 1, text=clean, raw=sentence,
                      citations=citations)
            )
    return claims


def _stem(word: str) -> str:
    """Very light suffix stripping so 'reduces' matches 'reduced'."""
    for suffix in ("ing", "edly", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            stem = word[: -len(suffix)]
            if suffix == "ing" and stem.endswith(("c", "v", "z")):
                stem += "e"
            return stem
    return word


def content_tokens(text: str) -> set[str]:
    """Normalised content words: lowercased, stopwords removed, light stem."""
    tokens = set()
    for raw in WORD_RE.findall(text.lower()):
        word = raw.strip("'-")
        if len(word) < 3 or word in STOPWORDS or word.isdigit():
            continue
        tokens.add(_stem(word))
    return tokens


def extract_numbers(text: str) -> set[str]:
    """Numbers normalised so 1,000, 1000 and 1000.0 compare equal."""
    numbers = set()
    for raw in NUMBER_RE.findall(text):
        cleaned = raw.replace(",", "").rstrip("%")
        try:
            value = float(cleaned)
        except ValueError:
            continue
        numbers.add(str(int(value)) if value == int(value) else str(value))
    return numbers


def extract_dates(text: str) -> set[str]:
    """ISO dates, month dates, month years, and bare years, normalised."""
    dates = set()
    months = {name: i + 1 for i, name in enumerate(
        ["january", "february", "march", "april", "may", "june", "july",
         "august", "september", "october", "november", "december"])}
    for year, month, day in ISO_DATE_RE.findall(text):
        dates.add(f"{year}-{int(month):02d}-{int(day):02d}")
    for month, day, year in MONTH_DATE_RE.findall(text):
        dates.add(f"{year}-{months[month.lower()]:02d}-{int(day):02d}")
    for month, year in MONTH_YEAR_RE.findall(text):
        dates.add(f"{year}-{months[month.lower()]:02d}")
    for year in YEAR_RE.findall(text):
        dates.add(year)
    return dates


def extract_entities(text: str) -> set[str]:
    """Capitalised multiword names and acronyms, lowercased for matching."""
    entities = set()
    # Drop the first word: sentence-initial capitalisation is not evidence.
    body = re.sub(r"^\s*[A-Z][a-z]+\s+", " ", text)
    for match in ENTITY_RE.findall(body):
        entity = re.sub(r"\s+", " ", match).strip().lower()
        if entity and entity not in STOPWORDS:
            entities.add(entity)
    return entities


def has_negation(text: str) -> bool:
    words = {w.strip(".,;:!?").lower() for w in text.split()}
    return bool(words & NEGATIONS)


def overlap_score(claim_tokens: set[str], source_tokens: set[str]) -> float:
    """Share of the claim's content tokens present in the source (0..1)."""
    if not claim_tokens:
        return 0.0
    return len(claim_tokens & source_tokens) / len(claim_tokens)
