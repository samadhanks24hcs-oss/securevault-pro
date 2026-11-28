from datetime import datetime

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_CTRL = re.compile(r"[\x00-\x1f\x7f]")


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)
    confirm_password: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def _match(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class ChangePasswordOut(BaseModel):
    message: str
    csrf_token: str


class SessionListItem(BaseModel):
    id: int
    created_at: datetime
    last_activity: datetime
    expires_at: datetime
    is_current: bool


class RevokedCount(BaseModel):
    revoked: int


class UpdateProfileRequest(BaseModel):
    # Only these fields are editable. extra="forbid" rejects role, email, account_status, password_hash, ...
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=20)  # "" or null clears it

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("Full name cannot be empty.")
        v = _CTRL.sub("", v).strip()
        if len(v) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip()
        digits = re.sub(r"\D", "", v)
        if not re.fullmatch(r"\+?[0-9 ()\-]+", v) or not 7 <= len(digits) <= 15:
            raise ValueError("Enter a valid phone number (7-15 digits; + ( ) - and spaces allowed).")
        return v

    @model_validator(mode="after")
    def _something(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update.")
        return self


class ActivityItem(BaseModel):
    event_type: str
    ip_address: str | None
    created_at: datetime


class ActivityOut(BaseModel):
    successful_logins: list[ActivityItem]
    failed_logins: list[ActivityItem]
