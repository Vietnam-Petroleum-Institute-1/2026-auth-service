"""Maps normalised prompt text onto one dataset's metrics, dimensions and members."""

import re
from dataclasses import dataclass, field

from src.modules.apps.schemas import DatasetCatalog, ForeignTerm
from src.modules.planner.text import PhraseMatch, find_phrases, normalize, words_before

GROUP_CUES = {
    "by",
    "per",
    "theo",
    "across",
    "each",
    "every",
    "moi",
    "tung",
    "cac",
    "between",
    "giua",
}
COMPARE_CUES = {"compare", "comparing", "so", "sanh", "rank", "ranking", "top", "xep"}
FILTER_CUES = {
    "for",
    "filter",
    "filtered",
    "to",
    "only",
    "of",
    "at",
    "in",
    "cho",
    "chi",
    "cua",
    "loc",
    "voi",
    "tai",
    "rieng",
}
NEGATION_CUES = {"except", "excluding", "exclude", "not", "without", "ngoai", "tru", "khong", "bo"}
STOPWORDS = {
    "that",
    "which",
    "who",
    "does",
    "do",
    "is",
    "not",
    "named",
    "called",
    "with",
    "and",
    "in",
    "for",
    "khong",
    "nao",
    "ma",
    "la",
    "co",
    "the",
    "a",
    "an",
    "by",
    "only",
}


@dataclass
class UnknownEntity:
    dimension_id: str
    dimension_label: str
    token: str | None


@dataclass
class DatasetMatch:
    dataset_id: str
    score: int = 0
    metric_ids: list[str] = field(default_factory=list)
    dimension_ids: list[str] = field(default_factory=list)
    filters: dict[str, tuple[str, list[str]]] = field(default_factory=dict)
    unknown_entities: list[UnknownEntity] = field(default_factory=list)
    terms: dict[str, list[str]] = field(default_factory=dict)


class SemanticMapper:
    def __init__(self, catalog: DatasetCatalog) -> None:
        self._catalog = catalog
        dataset = catalog.dataset
        self._metric_phrases: dict[str, tuple[str, ...]] = {
            normalize(s): (m.id,) for m in dataset.metrics for s in [*m.synonyms, m.label]
        }
        self._dim_phrases: dict[str, tuple[str, ...]] = {}
        for dim in dataset.dimensions:
            for synonym in [*dim.synonyms, dim.label]:
                self._dim_phrases.setdefault(normalize(synonym), (dim.id,))
        self._member_phrases = self._build_member_phrases()

    def _build_member_phrases(self) -> dict[str, tuple[str, ...]]:
        phrases: dict[str, tuple[str, ...]] = {}
        for dim in self._catalog.dataset.dimensions:
            members = self._catalog.members.get(dim.id, [])
            values = {m.value for m in members}
            candidates = [(m.value, m.value) for m in members] + [
                (m.label, m.value) for m in members
            ]
            candidates += [(k, v) for k, v in dim.member_synonyms.items() if v in values]
            for text, value in candidates:
                phrase = normalize(text)
                if (
                    phrase
                    and phrase not in self._metric_phrases
                    and phrase not in self._dim_phrases
                ):
                    phrases.setdefault(phrase, (dim.id, value))
        return phrases

    def map(self, norm: str, original: str) -> DatasetMatch:
        result = DatasetMatch(dataset_id=self._catalog.dataset.id)
        taken = [False] * len(norm)
        if any(
            re.search(rf"\b{re.escape(normalize(s))}\b", norm)
            for s in self._catalog.dataset.synonyms
        ):
            result.score += 1
        self._map_members(norm, original, taken, result)
        for match in find_phrases(norm, self._metric_phrases, taken):
            metric_id = match.payload[0]
            if metric_id not in result.metric_ids:
                result.metric_ids.append(metric_id)
                result.terms.setdefault("metrics", []).append(match.phrase)
                result.score += 10
        self._map_dimensions(norm, taken, result)
        return result

    def _map_members(
        self, norm: str, original: str, taken: list[bool], result: DatasetMatch
    ) -> None:
        for match in find_phrases(norm, self._member_phrases, taken):
            dim_id, value = match.payload
            if len(match.phrase) <= 2 and not self._short_code_ok(match, norm, original):
                for i in range(match.start, match.end):
                    taken[i] = False
                continue
            negated = bool(set(words_before(norm, match.start, 2)) & NEGATION_CUES)
            operator, values = result.filters.get(dim_id, ("not_in" if negated else "in", []))
            if value not in values:
                values.append(value)
            result.filters[dim_id] = (operator, values)
            result.terms.setdefault("filters", []).append(match.phrase)
            result.score += 2

    def _short_code_ok(self, match: PhraseMatch, norm: str, original: str) -> bool:
        # "DO" must not fire on the English verb "do" or Vietnamese "do": require upper case
        # in the original prompt or an explicit "product"/"san pham" qualifier just before it.
        if re.search(
            rf"(?<![A-Za-z0-9]){re.escape(match.phrase.upper())}(?![A-Za-z0-9])", original
        ):
            return True
        before = " ".join(words_before(norm, match.start, 2))
        return any(q in before for q in ("product", "san pham", "ma"))

    def _map_dimensions(self, norm: str, taken: list[bool], result: DatasetMatch) -> None:
        dims = {d.id: d for d in self._catalog.dataset.dimensions}
        for match in find_phrases(norm, self._dim_phrases, taken):
            dim_id = match.payload[0]
            dim = dims[dim_id]
            before = set(words_before(norm, match.start, 2))
            plural_compare = match.phrase.endswith("s") and bool(
                set(words_before(norm, match.start, 4)) & COMPARE_CUES
            )
            if (before & GROUP_CUES or plural_compare) and dim.groupable:
                if dim_id not in result.dimension_ids:
                    result.dimension_ids.append(dim_id)
                    result.terms.setdefault("dimensions", []).append(match.phrase)
                    result.score += 1
            elif (before & FILTER_CUES or {"a", "an", "the", "mot"} & before) and (
                dim_id not in result.filters
            ):
                token = self._next_token(norm, match.end)
                result.unknown_entities.append(UnknownEntity(dim_id, dim.label, token))

    @staticmethod
    def _next_token(norm: str, position: int) -> str | None:
        rest = norm[position:].split()
        if rest and rest[0] in ("named", "called", "code", "ma", "ten") and len(rest) > 1:
            rest = rest[1:]
        if rest and rest[0] not in STOPWORDS and not re.fullmatch(r"20\d\d", rest[0]):
            return rest[0]
        return None


def find_foreign_terms(norm: str, terms: list[ForeignTerm]) -> list[ForeignTerm]:
    hits = []
    for term in terms:
        phrase = normalize(term.term)
        if phrase and re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", norm):
            hits.append(term)
    return hits
