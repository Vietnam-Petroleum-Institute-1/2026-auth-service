"""Shared Pydantic base: snake_case in Python, camelCase on the wire (AGENTS.md "API Design")."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")
