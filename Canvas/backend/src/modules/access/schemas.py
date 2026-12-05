from typing import Literal

from pydantic import Field, field_validator

from src.core.schemas import ApiModel

ServiceRole = Literal["viewer", "analyst", "service_admin"]


class IdentityResponse(ApiModel):
    user_id: str
    display_name: str
    email: str
    platform_admin: bool = False


class AuthConfig(ApiModel):
    mode: str
    login_url: str


class _ServiceFields(ApiModel):
    name: str = Field(min_length=1, max_length=120)
    launch_url: str = Field(max_length=500)
    enabled: bool = True
    default_role: ServiceRole | None = None


class ServiceInput(_ServiceFields):
    @field_validator("launch_url")
    @classmethod
    def safe_url(cls, value: str) -> str:
        from urllib.parse import urlsplit

        from src.core.config import get_settings

        value = value.strip()
        if "\\" in value or any(char.isspace() for char in value):
            raise ValueError("App address cannot contain spaces or backslashes.")
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if "://" not in value and not value.startswith("/"):
            candidate = urlsplit(f"http://{value}")
            if candidate.hostname in local_hosts:
                value = f"http://{value}"
        parsed = urlsplit(value)
        if value.startswith("/") and not value.startswith("//") and not parsed.netloc:
            return value
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("App address has an invalid port.") from exc
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("App address cannot contain sign-in credentials.")
        if parsed.scheme == "http" and parsed.hostname in local_hosts:
            if not get_settings().is_development:
                raise ValueError(
                    "Local HTTP addresses are only available in development. Use HTTPS."
                )
            return value
        if parsed.scheme == "https" and parsed.hostname:
            return value
        raise ValueError("Use /path, an HTTPS address, or a localhost address in development.")


# Describes a stored service without re-running the input rules: a service
# registered for local development (http://localhost) must still list in
# production instead of failing the whole page.
class ServiceResponse(_ServiceFields):
    service_id: str
    role: ServiceRole | None = None
    can_manage: bool = False
    supports_documents: bool = False


class MembershipInput(ApiModel):
    role: ServiceRole


class MembershipResponse(MembershipInput):
    user_id: str
    display_name: str


class ContextRequest(ApiModel):
    app_id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")


class DemoLogin(ApiModel):
    user_id: Literal["demo.admin", "an.analyst", "vy.viewer", "ops.analyst"]


class GrantInput(ApiModel):
    permission: Literal["viewer", "editor"]


class GrantResponse(GrantInput):
    user_id: str
