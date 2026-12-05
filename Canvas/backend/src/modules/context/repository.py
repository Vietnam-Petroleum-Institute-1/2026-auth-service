"""Development-only mock identity directory. Replace with the host's IdP claims in production."""

from dataclasses import dataclass

from src.modules.apps.schemas import Role


@dataclass(frozen=True)
class MockUser:
    user_id: str
    display_name: str
    role: Role
    app_ids: tuple[str, ...]


_USERS = (
    MockUser("an.analyst", "An (Analyst)", "analyst", ("operations", "sales")),
    MockUser("vy.viewer", "Vy (Viewer)", "viewer", ("operations", "sales")),
    MockUser("ops.analyst", "Minh (Operations analyst)", "analyst", ("operations",)),
)


class MockUserRepository:
    def list_users(self) -> list[MockUser]:
        return list(_USERS)

    def get(self, user_id: str) -> MockUser | None:
        return next((u for u in _USERS if u.user_id == user_id), None)
