import hashlib
from datetime import UTC

from src.core.config import get_settings
from src.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from src.core.schemas import Page
from src.core.security import create_access_token
from src.models.access import (
    DocumentGrantModel,
    IdentityModel,
    MembershipModel,
    ServiceModel,
)
from src.modules.access.repository import AccessRepository
from src.modules.access.schemas import (
    GrantInput,
    GrantResponse,
    IdentityResponse,
    MembershipResponse,
    ServiceInput,
    ServiceResponse,
    ServiceRole,
)
from src.modules.apps.schemas import AppContext
from src.modules.apps.service import AppRegistryService
from src.modules.context.schemas import ContextTokenResponse
from src.modules.sessions.service import SessionService, session_hash


class AccessService:
    def __init__(
        self, repository: AccessRepository, registry: AppRegistryService, sessions: SessionService
    ) -> None:
        self.repository = repository
        self._registry = registry
        self.sessions = sessions

    def is_platform_admin(self, user_id: str) -> bool:
        settings = get_settings()
        if settings.auth_mode == "demo" and settings.is_development:
            return user_id == "demo.admin"
        return user_id in {
            oid.strip() for oid in settings.platform_admin_oids.split(",") if oid.strip()
        }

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

    async def require_manager(self, user_id: str, service_id: str) -> None:
        if self.is_platform_admin(user_id):
            return
        member = await self.repository.membership(service_id, user_id)
        service = await self.repository.service(service_id)
        if not member or member.role != "service_admin" or not service or not service.enabled:
            raise ForbiddenError("You cannot manage this service.", "SERVICE_ADMIN_REQUIRED")

    def require_platform_admin(self, user_id: str) -> None:
        if not self.is_platform_admin(user_id):
            raise ForbiddenError(
                "Platform administrator access is required.", "PLATFORM_ADMIN_REQUIRED"
            )

    async def service_role(self, user: IdentityModel, service_id: str) -> str:
        service = await self.repository.service(service_id)
        member = await self.repository.membership(service_id, user.id)
        role = member.role if member else (service.default_role if service else None)
        if not service or not service.enabled or not role:
            raise ForbiddenError("You do not have access to this service.", "SERVICE_FORBIDDEN")
        return role

    async def service_context(self, user: IdentityModel, service_id: str) -> AppContext:
        role = await self.service_role(user, service_id)
        return AppContext(
            app_id=service_id,
            user_id=user.id,
            display_name=user.display_name,
            role="viewer" if role == "viewer" else "analyst",
        )

    async def context_token(
        self, user: IdentityModel, service_id: str, raw: str
    ) -> ContextTokenResponse:
        context = await self.service_context(user, service_id)
        await self.sessions.touch_service(session_hash(raw), service_id)
        token = create_access_token(
            user.id,
            {
                "typ": "canvas-context",
                "app": service_id,
                "role": context.role,
                "name": user.display_name,
                "sid": hashlib.sha256(raw.encode()).hexdigest(),
                "auth": "session",
            },
        )
        return ContextTokenResponse(
            access_token=token,
            expires_in=get_settings().jwt_access_expire_minutes * 60,
            context=context,
            mock_identity=get_settings().auth_mode == "demo",
        )

    async def verify_context_session(
        self, session_id: str, user_id: str, app_id: str
    ) -> AppContext:
        session = await self.sessions.require(session_id)
        user = await self.repository.identity(user_id)
        if not session or session.user_id != user_id or not user or not user.enabled:
            raise UnauthorizedError("Your session expired. Sign in again.", "SESSION_EXPIRED")
        context = await self.service_context(user, app_id)
        await self.sessions.touch_service(session_id, app_id)
        return context

    async def list_services(
        self, user_id: str, limit: int, offset: int
    ) -> tuple[list[ServiceResponse], int]:
        admin = self.is_platform_admin(user_id)
        services, total = await self.repository.services(user_id, admin, limit, offset)
        result = []
        for service in services:
            member = await self.repository.membership(service.id, user_id)
            result.append(
                ServiceResponse(
                    service_id=service.id,
                    name=service.name,
                    launch_url=service.launch_url,
                    enabled=service.enabled,
                    default_role=service.default_role,
                    role=member.role if member else None,
                    can_manage=admin or bool(member and member.role == "service_admin"),
                    supports_documents=self._registry.is_registered(service.id),
                )
            )
        return result, total

    async def put_service(self, actor: str, service_id: str, body: ServiceInput) -> ServiceResponse:
        self.require_platform_admin(actor)
        model = await self.repository.service(service_id)
        if model is None:
            model = ServiceModel(id=service_id)
        model.name, model.launch_url, model.enabled = body.name, body.launch_url, body.enabled
        # The admin UI does not send defaultRole yet; leaving it out must not reset it.
        if "default_role" in body.model_fields_set:
            model.default_role = body.default_role
        await self.repository.save(model, actor, "service.saved", service_id, str(body.enabled))
        member = await self.repository.membership(service_id, actor)
        return ServiceResponse(
            service_id=service_id,
            **body.model_dump(exclude={"default_role"}),
            default_role=model.default_role,
            role=member.role if member else None,
            can_manage=True,
            supports_documents=self._registry.is_registered(service_id),
        )

    async def put_member(
        self, actor: str, service_id: str, user_id: str, role: ServiceRole
    ) -> MembershipResponse:
        await self.require_manager(actor, service_id)
        if not await self.repository.service(service_id):
            raise NotFoundError("Service not found.", "SERVICE_NOT_FOUND")
        user = await self.repository.identity(user_id)
        if not user:
            raise NotFoundError(
                "Ask this user to sign in once before granting access.", "USER_NOT_FOUND"
            )
        member = await self.repository.membership(service_id, user_id)
        if not member:
            member = MembershipModel(service_id=service_id, user_id=user_id)
        member.role = role
        await self.repository.save(
            member, actor, "membership.saved", f"{service_id}/{user_id}", role
        )
        return MembershipResponse(user_id=user_id, display_name=user.display_name, role=role)

    async def remove_member(self, actor: str, service_id: str, user_id: str) -> None:
        await self.require_manager(actor, service_id)
        member = await self.repository.membership(service_id, user_id)
        if member:
            await self.repository.revoke_member_grants(service_id, user_id)
            await self.repository.remove(
                member, actor, "membership.revoked", f"{service_id}/{user_id}"
            )

    async def demo_login(self, user_id: str, user_agent: str = "") -> str:
        if get_settings().auth_mode != "demo" or not get_settings().is_development:
            raise NotFoundError("Demo sign-in is disabled.", "DEMO_DISABLED")
        from src.modules.context.repository import MockUserRepository

        mock = MockUserRepository().get(user_id)
        is_new = await self.repository.identity(user_id) is None
        raw = await self.start_session(
            user_id, mock.display_name if mock else "Demo Administrator", "", user_agent
        )
        apps = mock.app_ids if mock else ("operations", "sales")
        for app_id in apps:
            if not await self.repository.service(app_id):
                await self.repository.save(
                    ServiceModel(
                        id=app_id,
                        name=f"{app_id.title()} Analytics",
                        launch_url=f"/canvas?app={app_id}",
                        enabled=True,
                    )
                )
            if is_new and not await self.repository.membership(app_id, user_id):
                role = mock.role if mock else "service_admin"
                await self.repository.save(
                    MembershipModel(service_id=app_id, user_id=user_id, role=role)
                )
        return raw

    async def list_users(self, actor: str, limit: int, offset: int) -> dict[str, object]:
        if not self.is_platform_admin(actor) and not await self.repository.has_admin_membership(
            actor
        ):
            raise ForbiddenError("Service administrator access is required.", "ADMIN_REQUIRED")
        rows, total = await self.repository.users(limit, offset)
        return {
            "items": [self.describe(row).model_dump(by_alias=True) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    async def list_members(
        self, actor: str, service_id: str, limit: int, offset: int
    ) -> Page[MembershipResponse]:
        await self.require_manager(actor, service_id)
        rows, total = await self.repository.members(service_id, limit, offset)
        items = []
        for row in rows:
            user = await self.repository.identity(row.user_id)
            items.append(
                MembershipResponse(
                    user_id=row.user_id,
                    display_name=user.display_name if user else row.user_id,
                    role=row.role,
                )
            )
        return Page(items=items, total=total, limit=limit, offset=offset)

    async def list_audit(self, actor: str, limit: int, offset: int) -> dict[str, object]:
        self.require_platform_admin(actor)
        rows, total = await self.repository.audit(limit, offset)
        return {
            "items": [
                {
                    "id": row.id,
                    "actorId": row.actor_id,
                    "action": row.action,
                    "resource": row.resource,
                    "value": row.value,
                    "createdAt": row.created_at.replace(
                        tzinfo=row.created_at.tzinfo or UTC
                    ).isoformat(),
                }
                for row in rows
            ],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    async def document_permission(
        self, canvas_id: str, app_id: str, owner_id: str, user_id: str, action: str = "read"
    ) -> None:
        if owner_id == user_id:
            return
        member = await self.repository.membership(app_id, user_id)
        if member and member.role == "service_admin":
            return
        grant = await self.repository.grant(canvas_id, user_id)
        if grant and (action == "read" or action == "write" and grant.permission == "editor"):
            return
        raise NotFoundError("Canvas not found or access has not been granted.", "CANVAS_NOT_FOUND")

    async def put_grant(
        self, actor: str, canvas_id: str, app_id: str, user_id: str, body: GrantInput
    ) -> GrantResponse:
        member = await self.repository.membership(app_id, user_id)
        if not member:
            raise ForbiddenError(
                "Grant service access before sharing a document.", "MEMBERSHIP_REQUIRED"
            )
        if body.permission == "editor" and member.role == "viewer":
            raise ForbiddenError(
                "A service viewer can only receive document viewing access.", "VIEWER_ONLY"
            )
        grant = await self.repository.grant(canvas_id, user_id)
        if not grant:
            grant = DocumentGrantModel(canvas_id=canvas_id, user_id=user_id)
        grant.permission = body.permission
        await self.repository.save(
            grant, actor, "document.granted", f"{canvas_id}/{user_id}", body.permission
        )
        return GrantResponse(user_id=user_id, permission=body.permission)

    async def remove_grant(self, actor: str, canvas_id: str, user_id: str) -> None:
        grant = await self.repository.grant(canvas_id, user_id)
        if grant:
            await self.repository.remove(grant, actor, "document.revoked", f"{canvas_id}/{user_id}")
