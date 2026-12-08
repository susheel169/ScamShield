from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator
import unicodedata

Theme = Literal["dark", "light", "system"]
Retention = Literal[0, 7, 30, 90]
Module = Literal["url", "message", "email", "job", "upi", "screenshot", "qr"]
Risk = Literal["low", "medium", "high"]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class NameInput(Input):
    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
    ]

    @field_validator("display_name")
    @classmethod
    def readable(cls, value: str) -> str:
        if any(unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in value):
            raise ValueError("Use printable characters.")
        return value


class EmailInput(Input):
    email: Annotated[EmailStr, Field(max_length=254)]

    @field_validator("email")
    @classmethod
    def canonical(cls, value: str) -> str:
        return value.lower()


class Registration(NameInput, EmailInput):
    password: Password


class Login(EmailInput):
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class ChangePassword(Input):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    new_password: Password


class PreferenceInput(Input):
    theme: Theme
    retention_days: Retention


class AccountStatus(Input):
    active: bool = Field(strict=True)


class Account(BaseModel):
    id: UUID
    email: str
    display_name: str
    role: Literal["user", "admin"]
    created_at: datetime
    preferences: PreferenceInput


class ScanRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    module: Module
    status: Literal["pending", "completed", "failed"]
    verdict: str | None = None
    quality: str | None = None
    risk: Risk | None
    created_at: datetime


class Dashboard(BaseModel):
    completed: int
    distribution: dict[Risk, int]
    recent: list[ScanRow]


class ScanPage(BaseModel):
    items: list[ScanRow]
    total: int


class Member(BaseModel):
    id: UUID
    email: str
    name: str
    active: bool
    role: str
    created_at: datetime


class MemberPage(BaseModel):
    items: list[Member]
    total: int


class AuditRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    action: str
    actor_id: UUID | None
    target_id: UUID | None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditRow]
    total: int


class AdminOverview(BaseModel):
    registered: int
    active: int
    disabled: int
    administrators: int
    database_ready: bool


class CsrfToken(BaseModel):
    token: str


class Health(BaseModel):
    status: Literal["live", "ready"]
