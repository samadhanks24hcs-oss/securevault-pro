import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.security.passwords import validate_password_policy

_CTRL = re.compile(r"[\x00-\x1f\x7f]")


class _Strict(BaseModel):
    # extra="forbid": unknown fields (e.g. "role") are rejected, blocking mass-assignment.
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(_Strict):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(max_length=256)
    confirm_password: str = Field(max_length=256)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = _CTRL.sub("", v).strip()
        if len(v) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()

    @model_validator(mode="after")
    def _check(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        problems = validate_password_policy(self.password, email=self.email, full_name=self.full_name)
        if problems:
            raise ValueError(" ".join(problems))
        return self


class LoginRequest(_Strict):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class ForgotPasswordRequest(_Strict):
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class ResetPasswordRequest(_Strict):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(max_length=256)
    confirm_password: str = Field(max_length=256)

    @model_validator(mode="after")
    def _check(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        problems = validate_password_policy(self.new_password)
        if problems:
            raise ValueError(" ".join(problems))
        return self


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: str
    role: str
    account_status: str
    created_at: datetime
    last_login: datetime | None
    phone: str | None
    password_changed_at: datetime | None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    created_at: datetime
    last_activity: datetime
    expires_at: datetime


class SessionInfo(BaseModel):
    user: UserOut
    session: SessionOut
    csrf_token: str


class AuthOut(BaseModel):
    user: UserOut
    csrf_token: str


class MessageOut(BaseModel):
    message: str
