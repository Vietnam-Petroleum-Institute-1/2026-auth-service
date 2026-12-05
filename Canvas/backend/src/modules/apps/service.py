"""Application registry + semantic catalog (profile + live members), cached with a TTL."""

import time
from functools import lru_cache
from pathlib import Path

from src.core.analytics_database import AnalyticsDatabaseMissingError
from src.core.config import get_settings
from src.core.exceptions import DomainError, NotFoundError
from src.core.logging import logger
from src.modules.apps.repository import AppProfileRepository, MemberRepository
from src.modules.apps.schemas import (
    AppProfile,
    AppSummary,
    DatasetCatalog,
    ForeignTerm,
    SemanticCatalog,
)

CATALOG_TTL_SECONDS = 300.0
_catalog_cache: dict[str, tuple[float, SemanticCatalog]] = {}


class DataNotSeededError(DomainError):
    status_code = 503
    title = "Service Unavailable"


@lru_cache
def _profiles() -> dict[str, AppProfile]:
    return {p.app_id: p for p in AppProfileRepository().load_all()}


def clear_catalog_cache() -> None:
    _catalog_cache.clear()


class AppRegistryService:
    def __init__(self, member_repository: MemberRepository) -> None:
        self._members = member_repository

    def list_apps(self) -> list[AppSummary]:
        return [
            AppSummary(
                app_id=p.app_id,
                name=p.name,
                description=p.description,
                dataset_ids=[d.id for d in p.datasets],
            )
            for p in _profiles().values()
        ]

    def get_profile(self, app_id: str) -> AppProfile:
        profile = _profiles().get(app_id)
        if profile is None:
            raise NotFoundError(f"Application '{app_id}' is not registered.", "UNKNOWN_APP")
        return profile

    def is_registered(self, app_id: str) -> bool:
        return app_id in _profiles()

    def database_path(self, app_id: str) -> Path:
        # The path is derived from server config only; requests can never choose a file.
        return get_settings().data_dir / self.get_profile(app_id).database

    def foreign_terms(self, app_id: str) -> list[ForeignTerm]:
        own = self._own_terms(self.get_profile(app_id))
        terms: list[ForeignTerm] = []
        for other in _profiles().values():
            if other.app_id == app_id:
                continue
            for term in sorted(self._own_terms(other) - own):
                terms.append(ForeignTerm(term=term, app_id=other.app_id, app_name=other.name))
        return terms

    async def get_catalog(self, app_id: str) -> SemanticCatalog:
        cached = _catalog_cache.get(app_id)
        if cached and time.monotonic() - cached[0] < CATALOG_TTL_SECONDS:
            return cached[1]
        catalog = await self._build_catalog(app_id)
        _catalog_cache[app_id] = (time.monotonic(), catalog)
        return catalog

    async def _build_catalog(self, app_id: str) -> SemanticCatalog:
        profile = self.get_profile(app_id)
        db_path = self.database_path(app_id)
        datasets: list[DatasetCatalog] = []
        try:
            for ds in profile.datasets:
                members = {
                    d.id: await self._members.fetch_members(db_path, d) for d in ds.dimensions
                }
                min_date, max_date = await self._members.fetch_date_coverage(db_path, ds)
                datasets.append(
                    DatasetCatalog(
                        dataset=ds, members=members, min_date=min_date, max_date=max_date
                    )
                )
        except AnalyticsDatabaseMissingError as exc:
            logger.error("catalog.database_missing", app_id=app_id, database=str(exc))
            raise DataNotSeededError(
                "Demo data is not initialised. Run scripts/seed_demo_data.py.", "DATA_NOT_SEEDED"
            ) from exc
        return SemanticCatalog(
            app_id=app_id,
            app_name=profile.name,
            datasets=datasets,
            foreign_terms=self.foreign_terms(app_id),
        )

    @staticmethod
    def _own_terms(profile: AppProfile) -> set[str]:
        terms: set[str] = set()
        for ds in profile.datasets:
            terms.update(ds.synonyms)
            terms.update(s.table for s in ds.sources)
            for m in ds.metrics:
                terms.update(m.synonyms)
        return {t.lower() for t in terms}
