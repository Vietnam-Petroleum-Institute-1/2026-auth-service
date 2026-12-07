"""The ONE place that reads environment variables — see AGENTS.md "Security Rules"."""

import posixpath
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_ROOT / ".env", extra="ignore")

    environment: str = "development"
    port: int = 8000
    data_dir: Path = BACKEND_ROOT / "data"
    log_dir: Path = BACKEND_ROOT / "logs"
    database_url: str | None = None
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Signs the short-lived Microsoft sign-in state cookie.
    jwt_secret_key: str = "dev-only-change-me"
    public_rate_limit_per_minute: int = 300

    auth_mode: Literal["demo", "entra"] = "demo"
    entra_tenant_id: str = ""
    entra_client_id: str = ""
    entra_client_secret: str = ""
    entra_redirect_uri: str = "http://localhost:8000/api/v1/auth/callback"
    frontend_url: str = "http://localhost:3000"
    platform_admin_oids: str = ""
    # The portal (VPInsights) whose admins manage the directory and shared sign-in.
    portal_service_id: str = "vpinsights"
    # Only identities imported from the HRM directory, and still enabled there, may sign in.
    require_directory_account: bool = False
    # HRM database the directory is copied from (read-only export through local psql).
    hrm_database: str = "vpi_hr"
    # Connection used only to LISTEN for HRM account changes; the role needs CONNECT only.
    hrm_directory_listen_url: str = ""
    session_hours: int = 8
    session_idle_minutes: int = 30

    @model_validator(mode="after")
    def validate_auth(self) -> "Settings":
        from uuid import UUID

        if self.auth_mode == "entra":
            UUID(self.entra_tenant_id)
            UUID(self.entra_client_id)
            if not self.entra_client_secret or len(self.jwt_secret_key) < 32:
                raise ValueError(
                    "Entra requires a client secret and a JWT key of at least 32 chars."
                )
        if not 1 <= self.session_hours <= 168:
            raise ValueError("Session hours must be between 1 and 168.")
        if not 1 <= self.session_idle_minutes <= self.session_hours * 60:
            raise ValueError("Idle timeout must be positive and no longer than the session.")
        if self.environment != "development":
            if self.auth_mode != "entra":
                raise ValueError("Demo authentication is only available in development.")
            if not self.frontend_url.startswith(
                "https://"
            ) or not self.entra_redirect_uri.startswith("https://"):
                raise ValueError("Production authentication requires HTTPS.")
        return self

    @property
    def app_database_url(self) -> str:
        return self.database_url or f"sqlite+aiosqlite:///{self.data_dir / 'canvas_app.sqlite'}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def frontend_origin(self) -> str:
        """Browsers send only scheme and host in Origin, even when the UI lives under a path."""
        parts = urlsplit(self.frontend_url)
        return f"{parts.scheme}://{parts.netloc}"

    @property
    def oauth_state_cookie_path(self) -> str:
        """A proxy may serve the callback on another path; the state cookie must still reach it."""
        return posixpath.dirname(urlsplit(self.entra_redirect_uri).path) or "/"

    @property
    def is_development(self) -> bool:
        return self.environment == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
