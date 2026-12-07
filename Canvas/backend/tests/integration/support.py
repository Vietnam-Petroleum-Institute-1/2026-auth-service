"""Sign-in and service setup shared by the integration tests."""

import asyncio

from fastapi.testclient import TestClient

from src.core.database import get_db
from src.models.access import MembershipModel, ServiceModel
from src.modules.access.repository import AccessRepository

ORIGIN = {"Origin": "http://localhost:3000"}


def login(client: TestClient, user: str = "demo.admin") -> None:
    response = client.post("/api/v1/auth/demo-session", json={"userId": user}, headers=ORIGIN)
    assert response.status_code == 204, response.text
    assert "HttpOnly" in response.headers["set-cookie"]


async def _save_service(
    service_id: str, launch_url: str, default_role: str | None, enabled: bool
) -> None:
    async for session in get_db():
        repository = AccessRepository(session)
        model = await repository.service(service_id) or ServiceModel(id=service_id)
        model.name, model.launch_url, model.enabled = "Linked app", launch_url, enabled
        model.default_role = default_role
        await repository.save(model)


async def _save_member(service_id: str, user_id: str, role: str | None) -> None:
    async for session in get_db():
        repository = AccessRepository(session)
        member = await repository.membership(service_id, user_id)
        if role is None:
            if member:
                await session.delete(member)
                await session.commit()
            return
        member = member or MembershipModel(service_id=service_id, user_id=user_id)
        member.role = role
        await repository.save(member)


def register_service(
    service_id: str,
    launch_url: str = "https://linked.example.test",
    default_role: str | None = None,
    enabled: bool = True,
) -> None:
    """What scripts/register_service.py does on the server."""
    asyncio.run(_save_service(service_id, launch_url, default_role, enabled))


def set_member(service_id: str, user_id: str, role: str | None) -> None:
    asyncio.run(_save_member(service_id, user_id, role))
