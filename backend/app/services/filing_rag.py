"""Retrieval over SEC filing text (the retrieval half of RAG).

A 10-K is downloaded, converted to text, split into section-tagged chunks and indexed with BM25
(lexical ranking, no embeddings and no extra dependencies). Themed queries pull the most relevant
passages, which the investment committee receives as numbered, citable evidence. Because passages
are verbatim filing text, the existing verifier can check any number a claim quotes from them.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

_BLOCK_TAGS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"}
_SKIP_TAGS = {"script", "style", "head", "title", "ix:header"}
_ITEM = re.compile(r"^\s*item\s+(\d{1,2}[abc]?)\b[\s.:—–-]*", re.IGNORECASE)
_TOKEN = re.compile(r"[a-z][a-z0-9]{2,}")
_STOP = frozenset(
    "the and for are was were that this with from has have had not but its our their which such "
    "may will can all any been into than also more other these those shall under over per".split()
)

MAX_CHUNK_CHARS = 1200


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    """Plain text, one paragraph per line, with scripts, styles and the XBRL header removed."""
    parser = _TextExtractor()
    parser.feed(html)
    lines = (re.sub(r"[ \t ​]+", " ", line).strip() for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


@dataclass(frozen=True, slots=True)
class Chunk:
    id: int
    section: str  # "1", "1A", "7", ... or "" before the first item heading
    text: str


def _split_long(paragraph: str) -> list[str]:
    if len(paragraph) <= MAX_CHUNK_CHARS:
        return [paragraph]
    pieces: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
        if current and len(current) + len(sentence) + 1 > MAX_CHUNK_CHARS:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


def chunk_filing(text: str, min_chars: int = 200) -> list[Chunk]:
    """Section-tagged chunks of up to ~1,200 characters, split on paragraph/sentence boundaries."""
    chunks: list[Chunk] = []
    section = ""
    buffer = ""

    def flush() -> None:
        nonlocal buffer
        body = buffer.strip()
        buffer = ""
        # Table-of-contents blocks list many "Item N" entries and carry no content.
        if len(body) >= min_chars and len(re.findall(r"(?i)\bitem\s+\d", body)) < 4:
            chunks.append(Chunk(id=len(chunks), section=section, text=body))

    for line in text.splitlines():
        match = _ITEM.match(line)
        if match:
            flush()
            section = match.group(1).upper()
        for piece in _split_long(line):
            if buffer and len(buffer) + len(piece) + 1 > MAX_CHUNK_CHARS:
                flush()
            buffer = f"{buffer} {piece}".strip()
    flush()
    return chunks


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


class Bm25Index:
    """Okapi BM25 over chunks."""

    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self._k1, self._b = k1, b
        self._tf = [Counter(tokenize(c.text)) for c in chunks]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = (sum(self._len) / len(chunks)) if chunks else 0.0
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(chunks)
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def search(
        self, query: str, k: int = 3, sections: frozenset[str] | None = None
    ) -> list[tuple[float, Chunk]]:
        terms = tokenize(query)
        scored: list[tuple[float, Chunk]] = []
        for chunk, tf, length in zip(self.chunks, self._tf, self._len, strict=True):
            if sections is not None and chunk.section not in sections:
                continue
            score = 0.0
            for term in terms:
                f = tf.get(term, 0)
                if not f:
                    continue
                norm = f + self._k1 * (1 - self._b + self._b * length / (self._avg or 1.0))
                score += self._idf[term] * f * (self._k1 + 1) / norm
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return scored[:k]


# theme -> (query, preferred 10-K items)
THEMES: dict[str, tuple[str, frozenset[str]]] = {
    "business": (
        "company products services segments customers markets business overview",
        frozenset({"1"}),
    ),
    "risks": (
        "risk factors competition regulation supply chain demand uncertainty adversely affect",
        frozenset({"1A"}),
    ),
    "performance": (
        "revenue increased decreased compared to prior fiscal year primarily due to growth driven",
        frozenset({"7"}),
    ),
    "liquidity": (
        "liquidity capital resources cash flows operating activities repurchases dividends debt",
        frozenset({"7"}),
    ),
}


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text.rfind(" ", 0, limit)
    return text[: cut if cut > limit // 2 else limit].rstrip(" ,;:") + "…"


def retrieve_passages(
    chunks: list[Chunk],
    per_theme: int = 2,
    max_chars: int = 700,
    themes: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Top passages per theme (preferring the relevant 10-K item), de-duplicated across themes."""
    index = Bm25Index(chunks)
    seen: set[int] = set()
    passages: list[dict[str, Any]] = []
    for theme, (query, sections) in (themes or THEMES).items():
        hits = index.search(query, per_theme, sections) or index.search(query, per_theme)
        for score, chunk in hits:
            if chunk.id in seen:
                continue
            seen.add(chunk.id)
            passages.append(
                {
                    "theme": theme,
                    "section": f"Item {chunk.section}" if chunk.section else "Unsectioned",
                    "chunk_id": chunk.id,
                    "score": round(score, 2),
                    "text": _truncate(chunk.text, max_chars),
                }
            )
    return passages
