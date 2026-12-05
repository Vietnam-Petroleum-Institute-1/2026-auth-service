from sqlalchemy import Boolean, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base
from src.models.base import BaseModel


class IdentityModel(Base):
    __tablename__ = "access_identity"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # "hrm" rows are imported from the HRM directory; "local" rows are created at sign-in.
    source: Mapped[str] = mapped_column(String(20), default="local", server_default="local")
    synced_at: Mapped[float | None] = mapped_column(Float, nullable=True)


class SessionModel(Base):
    __tablename__ = "access_session"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(60), index=True)
    expires_at: Mapped[float] = mapped_column(Float)
    auth_provider: Mapped[str] = mapped_column(String(100), default="legacy")
    public_id: Mapped[str] = mapped_column(String(32), unique=True)
    created_at: Mapped[float] = mapped_column(Float)
    last_seen_at: Mapped[float] = mapped_column(Float)
    client_label: Mapped[str] = mapped_column(String(120), default="Browser")
    revoked_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)


class SessionAppModel(Base):
    __tablename__ = "access_session_app"
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("access_session.public_id"), primary_key=True
    )
    service_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    first_seen_at: Mapped[float] = mapped_column(Float)
    last_seen_at: Mapped[float] = mapped_column(Float)


class ServiceModel(Base):
    __tablename__ = "access_service"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    launch_url: Mapped[str] = mapped_column(String(500))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # Role for enabled accounts with no membership row; NULL keeps the service invite-only.
    default_role: Mapped[str | None] = mapped_column(String(20), nullable=True)


class MembershipModel(Base):
    __tablename__ = "access_membership"
    service_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    role: Mapped[str] = mapped_column(String(20))


class DocumentGrantModel(Base):
    __tablename__ = "access_document_grant"
    canvas_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    permission: Mapped[str] = mapped_column(String(10))


class AccessAuditModel(BaseModel):
    __tablename__ = "access_audit"
    actor_id: Mapped[str] = mapped_column(String(60))
    action: Mapped[str] = mapped_column(String(60))
    resource: Mapped[str] = mapped_column(String(200))
    value: Mapped[str] = mapped_column(String(200))
