"""Directory accounts imported from HRM (iam.account). Shape only, no logic."""

from uuid import UUID

from pydantic import BaseModel, Field


class DirectoryAccount(BaseModel):
    object_id: UUID
    display_name: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=320)
    active: bool


class ImportResult(BaseModel):
    added: int
    updated: int
    removed: int
    active: int
