"""Keyword search over the documents: one chunk per heading, ranked with BM25."""

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

DOCS = Path(__file__).parent / "docs"
# \w leaves out Hindi vowel signs, which would cut words apart, so the Devanagari letters are added (without the full stop).
WORD = re.compile(r"[\w\u0900-\u0963\u0966-\u097F]+")
STOP = set("a an and are at be by can do does for from how i in is it me my of on or the to what when which who will with you your".split())


@dataclass(frozen=True)
class Chunk:
    doc: str
    heading: str
    text: str


def words(text: str) -> list[str]:
    """Lower-case words without stop words. A final "s" is dropped so "flights" finds "flight"."""
    found = (w.lower() for w in WORD.findall(text))
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found if w not in STOP]


def load_chunks(folder: Path = DOCS) -> list[Chunk]:
    chunks = []
    for path in sorted(folder.glob("*.md")):
        title, *sections = path.read_text(encoding="utf-8").split("\n## ")
        for section in sections:
            heading, _, body = section.partition("\n")
            chunks.append(Chunk(path.stem, f"{title.strip('# \n')} / {heading.strip()}", body.strip()))
    return chunks


class Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks, self.k1, self.b = chunks, k1, b
        self.counts = [Counter(words(f"{c.heading} {c.text}")) for c in chunks]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.mean = sum(self.lengths) / max(1, len(chunks))
        self.df = Counter(w for c in self.counts for w in c)

    def top(self, query: str, n: int = 3) -> list[Chunk]:
        """The best `n` chunks that share at least one word with the query, best first."""
        terms = set(words(query))
        scored = [(self._score(terms, i), -i) for i in range(len(self.chunks))]
        return [self.chunks[-i] for score, i in sorted(scored, reverse=True)[:n] if score > 0]

    def _score(self, terms: set[str], i: int) -> float:
        total, counts = 0.0, self.counts[i]
        norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / self.mean)
        for t in terms & counts.keys():
            idf = math.log(1 + (len(self.chunks) - self.df[t] + 0.5) / (self.df[t] + 0.5))
            total += idf * counts[t] * (self.k1 + 1) / (counts[t] + norm)
        return total
