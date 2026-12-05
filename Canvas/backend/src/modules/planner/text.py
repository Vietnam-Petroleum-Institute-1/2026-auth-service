"""Text normalisation and longest-phrase matching shared by the rule-based planner."""

import re
import unicodedata
from dataclasses import dataclass

_KEEP = re.compile(r"[^a-z0-9%\-/\s]")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, strip Vietnamese diacritics (đ→d), drop punctuation, collapse spaces."""
    text = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()
    ascii_text = _KEEP.sub(" ", ascii_text)
    return _SPACES.sub(" ", ascii_text).strip()


@dataclass(frozen=True)
class PhraseMatch:
    phrase: str
    start: int
    end: int
    payload: tuple[str, ...]


def find_phrases(
    text: str, phrases: dict[str, tuple[str, ...]], taken: list[bool]
) -> list[PhraseMatch]:
    """Greedy longest-first matching on word boundaries; consumed spans are marked in `taken`."""
    matches: list[PhraseMatch] = []
    for phrase in sorted(phrases, key=len, reverse=True):
        if not phrase:
            continue
        for found in re.finditer(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text):
            start, end = found.span()
            if any(taken[start:end]):
                continue
            for i in range(start, end):
                taken[i] = True
            matches.append(PhraseMatch(phrase, start, end, phrases[phrase]))
    return sorted(matches, key=lambda m: m.start)


def words_before(text: str, position: int, count: int) -> list[str]:
    return text[:position].split()[-count:]


def contains_any(text: str, phrases: list[str]) -> bool:
    return any(re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", text) for p in phrases)
