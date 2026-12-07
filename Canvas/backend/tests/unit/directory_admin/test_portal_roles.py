import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from src.core.exceptions import ConflictError
from src.modules.directory_admin.repository import UserRow
from src.modules.directory_admin.service import DirectoryAdminService


class FakeRepository:
    def __init__(self, admins: int, role: str | None = None, taken: int = 0) -> None:
        self.admins = admins
        self.role = role
        self.taken = taken
        self.saved: list[tuple[Any, ...]] = []

    async def user(self, portal: str, user_id: str, window: Any) -> UserRow:
        identity = SimpleNamespace(
            id=user_id, display_name="Cán bộ", email="", enabled=True, source="hrm"
        )
        return UserRow(identity, self.role, 0, None)  # type: ignore[arg-type]

    async def open_sessions(self, user_id: str, window: Any) -> list[Any]:
        return []

    async def history(self, user_id: str, limit: int) -> list[Any]:
        return []

    async def count_admins(self, portal: str, system_admins: set[str]) -> int:
        return self.admins

    async def set_role(self, *args: Any) -> None:
        self.saved.append(args)

    async def service(self, service_id: str) -> object | None:
        if self.taken:
            self.taken -= 1
            return object()
        return None


class FakeAccess:
    def platform_admin_ids(self) -> set[str]:
        return {"root"}

    def is_platform_admin(self, user_id: str) -> bool:
        return user_id == "root"


def service(repository: FakeRepository) -> DirectoryAdminService:
    return DirectoryAdminService(repository, FakeAccess(), None)  # type: ignore[arg-type]


def test_the_last_admin_cannot_be_made_a_member() -> None:
    repository = FakeRepository(admins=1, role="service_admin")
    with pytest.raises(ConflictError) as error:
        asyncio.run(service(repository).set_portal_role("other", "only.admin", "member"))
    assert error.value.code == "LAST_ADMIN"
    assert repository.saved == []


def test_an_admin_cannot_change_their_own_role() -> None:
    repository = FakeRepository(admins=3, role="service_admin")
    with pytest.raises(ConflictError) as error:
        asyncio.run(service(repository).set_portal_role("me", "me", "member"))
    assert error.value.code == "SELF_ROLE_CHANGE"


def test_a_system_admin_role_is_never_changed() -> None:
    with pytest.raises(ConflictError) as error:
        asyncio.run(service(FakeRepository(admins=3)).set_portal_role("other", "root", "member"))
    assert error.value.code == "SYSTEM_ADMIN"


def test_granting_admin_stores_the_service_admin_role() -> None:
    repository = FakeRepository(admins=1)
    asyncio.run(service(repository).set_portal_role("root", "new.admin", "admin"))
    assert repository.saved == [("vpinsights", "new.admin", "service_admin", "root", "admin")]


def test_setting_the_role_a_user_already_has_changes_nothing() -> None:
    repository = FakeRepository(admins=1)
    asyncio.run(service(repository).set_portal_role("root", "member", "member"))
    assert repository.saved == []


def test_new_linked_app_ids_skip_ones_already_taken() -> None:
    repository = FakeRepository(admins=1, taken=2)
    new_id = asyncio.run(service(repository)._new_service_id())
    assert new_id.startswith("app-") and repository.taken == 0
