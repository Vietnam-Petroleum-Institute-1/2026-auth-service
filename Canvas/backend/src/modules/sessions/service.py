import hashlib
import secrets
import time
from datetime import UTC, datetime
from uuid import uuid4

from src.core.config import get_settings
from src.core.exceptions import NotFoundError, UnauthorizedError
from src.core.schemas import Page
from src.models.access import SessionModel
from src.modules.sessions.repository import SessionRepository
from src.modules.sessions.schemas import SessionResponse, SessionState


def session_provider_key() -> str:
    settings = get_settings()
    if settings.auth_mode == "demo":
        return "demo"
    return f"entra:{settings.entra_tenant_id}:{settings.entra_client_id}"


def session_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


class SessionService:
    def __init__(self, repository: SessionRepository) -> None:
        self._repository = repository

    def idle_expiry(self, model: SessionModel) -> float:
        return min(model.expires_at, model.last_seen_at + get_settings().session_idle_minutes * 60)

    def is_active(self, model: SessionModel) -> bool:
        return model.revoked_at is None and self.idle_expiry(model) > time.time()

    async def require(self, hashed: str) -> SessionModel:
        model = await self._repository.get(hashed)
        if (
            model is None
            or model.auth_provider != session_provider_key()
            or not self.is_active(model)
        ):
            raise UnauthorizedError("Your session ended. Sign in again.", "SESSION_EXPIRED")
        return model

    async def create(self, user_id: str, user_agent: str = "") -> str:
        browser = next(
            (
                name
                for marker, name in (
                    ("Edg/", "Edge"),
                    ("Firefox/", "Firefox"),
                    ("Chrome/", "Chrome"),
                    ("Safari/", "Safari"),
                )
                if marker in user_agent
            ),
            "Browser",
        )
        system = next(
            (
                name
                for marker, name in (
                    ("Android", "Android"),
                    ("iPhone", "iPhone"),
                    ("Windows", "Windows"),
                    ("Macintosh", "macOS"),
                    ("Linux", "Linux"),
                )
                if marker in user_agent
            ),
            "device",
        )
        now, raw = time.time(), secrets.token_urlsafe(48)
        await self._repository.create(
            SessionModel(
                id=session_hash(raw),
                public_id=uuid4().hex,
                user_id=user_id,
                auth_provider=session_provider_key(),
                created_at=now,
                last_seen_at=now,
                expires_at=now + get_settings().session_hours * 3600,
                client_label=f"{browser} on {system}",
            )
        )
        return raw

    async def logout(self, raw: str) -> None:
        model = await self._repository.get(session_hash(raw))
        if model and model.auth_provider == session_provider_key():
            await self._repository.revoke(model.id, model.user_id, time.time(), "logout")

    async def touch_service(self, hashed: str, service_id: str) -> None:
        model = await self.require(hashed)
        await self._repository.touch_service(model, service_id, time.time())

    async def touch_activity(self, raw: str) -> None:
        model = await self.require(session_hash(raw))
        await self._repository.touch_root(model, time.time())

    def describe_state(self, model: SessionModel) -> SessionState:
        return SessionState(
            session_id=model.public_id,
            user_id=model.user_id,
            expires_at=datetime.fromtimestamp(model.expires_at, UTC),
            idle_expires_at=datetime.fromtimestamp(self.idle_expiry(model), UTC),
        )

    async def state(self, raw: str) -> SessionState:
        return self.describe_state(await self.require(session_hash(raw)))

    async def list_sessions(
        self, user_id: str, raw: str, limit: int, offset: int
    ) -> Page[SessionResponse]:
        rows, total, apps = await self._repository.list_for_user(
            user_id, session_provider_key(), limit, offset
        )
        current = session_hash(raw)
        items = [
            SessionResponse(
                **self.describe_state(row).model_dump(),
                created_at=datetime.fromtimestamp(row.created_at, UTC),
                last_seen_at=datetime.fromtimestamp(row.last_seen_at, UTC),
                client_label=row.client_label,
                is_current=row.id == current,
                active=self.is_active(row),
                revoked_at=datetime.fromtimestamp(row.revoked_at, UTC) if row.revoked_at else None,
                revocation_reason=row.revocation_reason,
                service_ids=apps.get(row.public_id, []),
            )
            for row in rows
        ]
        return Page(items=items, total=total, limit=limit, offset=offset)

    async def revoke(self, user_id: str, public_id: str) -> None:
        model = await self._repository.get_public(public_id, user_id, session_provider_key())
        if model is None:
            raise NotFoundError("Session not found.", "SESSION_NOT_FOUND")
        await self._repository.revoke(model.id, user_id, time.time(), "user_revoked")

    async def revoke_all(self, user_id: str) -> None:
        await self._repository.revoke_all(user_id, session_provider_key(), time.time())
