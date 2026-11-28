import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CTRL = re.compile(r"[\x00-\x1f\x7f]")


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str
    role: str
    account_status: str
    created_at: datetime
    updated_at: datetime
    last_login: datetime | None


class AdminUserDetail(AdminUserOut):
    active_sessions: int
    failed_logins_24h: int


class UserPage(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["ADMIN", "USER"]


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["ACTIVE", "SUSPENDED"]
    reason: str | None = Field(default=None, max_length=200)

    @field_validator("reason")
    @classmethod
    def _clean(cls, v):
        return _CTRL.sub("", v).strip() or None if v else None


class AuditLogOut(BaseModel):
    id: int
    user_id: int | None
    user_email: str | None
    event_type: str
    ip_address: str | None
    metadata: dict | None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int


class RepeatedFailure(BaseModel):
    email_identifier: str
    count: int
    last_seen: datetime


class SecurityEventsPage(AuditPage):
    repeated_failures: list[RepeatedFailure]


class Overview(BaseModel):
    total_users: int
    active_accounts: int
    suspended_accounts: int
    administrators: int
    recent_registrations_7d: int
    failed_logins_24h: int
    active_sessions: int
    security_events_24h: int


class DayPoint(BaseModel):
    date: str
    successful_logins: int
    failed_logins: int
    registrations: int


class EventCount(BaseModel):
    event_type: str
    count: int


class ActivitySeries(BaseModel):
    days: list[DayPoint]
    events: list[EventCount]


class EventInfo(BaseModel):
    event_type: str
    description: str
    severity: str
    security_relevant: bool
    metadata_keys: list[str]
    actor: str
