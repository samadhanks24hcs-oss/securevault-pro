from datetime import datetime

from sqlalchemy import Boolean, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UTCDateTime, utcnow


class LoginAttempt(Base):
    """No FK on purpose: attempts against unknown emails must be recorded too."""

    __tablename__ = "login_attempts"
    __table_args__ = (
        Index("ix_attempts_email_created", "email_identifier", "created_at"),
        Index("ix_attempts_ip_created", "ip_address", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email_identifier: Mapped[str] = mapped_column(String(254))
    ip_address: Mapped[str] = mapped_column(String(45))
    success: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
