"""Reads profile JSON and dimension members. Identifiers interpolated into SQL here come only
from the server-side profile files (validated as SQL identifiers on load), never from requests."""

import json
import re
from pathlib import Path

from src.core.analytics_database import run_readonly
from src.modules.apps.schemas import AppProfile, DatasetDef, DimensionDef, Member

PROFILE_DIR = Path(__file__).parent / "profiles"
_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")
_MEMBER_LIMIT = 500


def _assert_identifiers(profile: AppProfile) -> None:
    names: list[str] = []
    for ds in profile.datasets:
        for src in ds.sources:
            names += [src.table, src.date_column, *([src.unit_column] if src.unit_column else [])]
        for m in ds.metrics:
            names += [c for c in (m.column, m.denominator_column) if c]
        for d in ds.dimensions:
            names += [d.lookup_table, d.fact_key, d.value_column, d.label_column, *d.attributes]
    bad = [n for n in names if not _IDENTIFIER.match(n)]
    if bad:
        raise ValueError(f"Profile {profile.app_id} has invalid SQL identifiers: {bad}")


class AppProfileRepository:
    def load_all(self) -> list[AppProfile]:
        profiles = []
        for path in sorted(PROFILE_DIR.glob("*.json")):
            profile = AppProfile.model_validate(json.loads(path.read_text(encoding="utf-8")))
            _assert_identifiers(profile)
            profiles.append(profile)
        return profiles


class MemberRepository:
    async def fetch_members(self, db_path: Path, dimension: DimensionDef) -> list[Member]:
        attrs = "".join(f", {a}" for a in dimension.attributes)
        sql = (
            f"SELECT DISTINCT {dimension.value_column}, {dimension.label_column}{attrs} "
            f"FROM {dimension.lookup_table} ORDER BY {dimension.value_column}"
        )
        raw = await run_readonly(db_path, sql, {}, _MEMBER_LIMIT, 2000)
        return [
            Member(
                value=str(row[0]),
                label=str(row[1]),
                attributes={a: str(v) for a, v in zip(dimension.attributes, row[2:], strict=True)},
            )
            for row in raw.rows
        ]

    async def fetch_date_coverage(self, db_path: Path, dataset: DatasetDef) -> tuple[str, str]:
        # Coverage comes from day-grain sources: they hold actuals; plans may run into the future.
        day_sources = [s for s in dataset.sources if s.date_kind == "day"] or dataset.sources
        src = day_sources[0]
        sql = f"SELECT MIN({src.date_column}), MAX({src.date_column}) FROM {src.table}"
        raw = await run_readonly(db_path, sql, {}, 1, 2000)
        min_date, max_date = raw.rows[0]
        return str(min_date), str(max_date)
