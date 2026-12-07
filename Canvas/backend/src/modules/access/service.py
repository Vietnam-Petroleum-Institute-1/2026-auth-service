from src.core.config import get_settings
from src.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from src.models.access import IdentityModel
from src.modules.access.repository import AccessRepository
from src.modules.access.schemas import IdentityResponse
from src.modules.sessions.service import SessionService, session_hash

DEMO_NAMES = {
    "demo.admin": "Demo Administrator",
    "an.analyst": "An Analyst",
    "vy.viewer": "Vy Viewer",
}


class AccessService:
    def __init__(self, repository: AccessRepository, sessions: SessionService) -> None:
        self.repository = repository
        self.sessions = sessions

    def platform_admin_ids(self) -> set[str]:
        settings = get_settings()
        if settings.auth_mode == "demo" and settings.is_development:
            return {"demo.admin"}
        return {oid.strip() for oid in settings.platform_admin_oids.split(",") if oid.strip()}

    def is_platform_admin(self, user_id: str) -> bool:
        return user_id in self.platform_admin_ids()

    def describe(self, user: IdentityModel) -> IdentityResponse:
        return IdentityResponse(
            user_id=user.id,
            display_name=user.display_name,
            email=user.email,
            platform_admin=self.is_platform_admin(user.id),
        )

    async def authenticate(self, raw_session: str) -> IdentityModel:
        session = await self.sessions.require(session_hash(raw_session))
        user = await self.repository.identity(session.user_id)
        if user is None or not user.enabled:
            raise UnauthorizedError(
                "Your account is unavailable. Contact an administrator.", "ACCOUNT_DISABLED"
            )
        return user

    async def start_session(self, user_id: str, name: str, email: str, user_agent: str = "") -> str:
        user = await self.repository.identity(user_id)
        if get_settings().require_directory_account and (user is None or user.source != "hrm"):
            raise ForbiddenError("Your account has no access yet.", "ACCOUNT_NOT_PROVISIONED")
        if user is None:
            user = IdentityModel(
                id=user_id, display_name=name[:200], email=email[:320], enabled=True
            )
        if not user.enabled:
            raise ForbiddenError("Your account is disabled.", "ACCOUNT_DISABLED")
        user.display_name, user.email = name[:200], email[:320]
        await self.repository.save(user)
        return await self.sessions.create(user_id, user_agent)

    async def logout(self, raw: str) -> None:
        await self.sessions.logout(raw)

    async def service_role(self, user: IdentityModel, service_id: str) -> str:
        service = await self.repository.service(service_id)
        member = await self.repository.membership(service_id, user.id)
        role = member.role if member else (service.default_role if service else None)
        if not service or not service.enabled or not role:
            raise ForbiddenError("You do not have access to this service.", "SERVICE_FORBIDDEN")
        return role

    async def demo_login(self, user_id: str, user_agent: str = "") -> str:
        if get_settings().auth_mode != "demo" or not get_settings().is_development:
            raise NotFoundError("Demo sign-in is disabled.", "DEMO_DISABLED")
        return await self.start_session(user_id, DEMO_NAMES[user_id], "", user_agent)
