from sqlalchemy import Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class LoginCodeModel(Base):
    __tablename__ = "access_login_code"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    root_hash: Mapped[str] = mapped_column(String(64), ForeignKey("access_session.id"))
    service_id: Mapped[str] = mapped_column(String(40))
    challenge: Mapped[str] = mapped_column(String(43))
    expires_at: Mapped[float] = mapped_column(Float)


class LinkedSessionModel(Base):
    __tablename__ = "access_linked_session"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    root_hash: Mapped[str] = mapped_column(String(64), ForeignKey("access_session.id"), index=True)
    service_id: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[float] = mapped_column(Float)
