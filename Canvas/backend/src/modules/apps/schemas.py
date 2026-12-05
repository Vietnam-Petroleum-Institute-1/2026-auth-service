"""Semantic profile shapes (loaded from profiles/*.json) and the discovery API responses."""

from typing import Literal

from pydantic import Field

from src.core.schemas import ApiModel

Aggregation = Literal["sum", "avg", "min", "max", "count", "count_null", "avg_ratio_pct"]
DerivedFormula = Literal["difference", "pct_diff", "ratio_pct", "ratio"]
FilterOperator = Literal["eq", "in", "neq", "not_in"]
Role = Literal["analyst", "viewer"]


class FixedFilter(ApiModel):
    dimension_id: str
    operator: FilterOperator
    values: list[str]


class SourceDef(ApiModel):
    id: str
    table: str
    date_column: str
    date_kind: Literal["day", "month"]
    unit_column: str | None = None
    default_filters: list[FixedFilter] = Field(default_factory=list)


class UnitPolicy(ApiModel):
    dimension_id: str
    unit_attribute: str
    default_unit: str
    unit_labels: dict[str, str]


class MetricDef(ApiModel):
    id: str
    label: str
    synonyms: list[str]
    unit: str
    format: Literal["number", "integer", "percent", "currency"]
    kind: Literal["base", "derived"]
    source: str | None = None
    column: str | None = None
    denominator_column: str | None = None
    aggregation: Aggregation | None = None
    formula: DerivedFormula | None = None
    operands: list[str] = Field(default_factory=list)
    allowed_aggregations: list[Aggregation]


class DimensionDef(ApiModel):
    id: str
    label: str
    synonyms: list[str]
    lookup_table: str
    fact_key: str
    value_column: str
    label_column: str
    attributes: list[str] = Field(default_factory=list)
    applies_to: list[str] | None = None
    groupable: bool = True
    member_synonyms: dict[str, str] = Field(default_factory=dict)


class DatasetDef(ApiModel):
    id: str
    label: str
    description: str
    synonyms: list[str]
    sources: list[SourceDef]
    unit_policy: UnitPolicy | None = None
    metrics: list[MetricDef]
    dimensions: list[DimensionDef]


class AppProfile(ApiModel):
    app_id: str
    name: str
    description: str
    database: str
    datasets: list[DatasetDef]


class Member(ApiModel):
    value: str
    label: str
    attributes: dict[str, str] = Field(default_factory=dict)


class DatasetCatalog(ApiModel):
    """A dataset plus the live dimension members and data coverage read from its database."""

    dataset: DatasetDef
    members: dict[str, list[Member]]
    min_date: str
    max_date: str


class ForeignTerm(ApiModel):
    term: str
    app_id: str
    app_name: str


class SemanticCatalog(ApiModel):
    app_id: str
    app_name: str
    datasets: list[DatasetCatalog]
    foreign_terms: list[ForeignTerm]


class AppSummary(ApiModel):
    app_id: str
    name: str
    description: str
    dataset_ids: list[str]


class AppContext(ApiModel):
    """Resolved from a verified context token — never from request bodies."""

    app_id: str
    user_id: str
    role: Role
    display_name: str
