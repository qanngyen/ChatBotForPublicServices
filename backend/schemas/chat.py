from typing import Literal
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class HistoryMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=16000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=8000)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=40)
    conversation_id: int | None = Field(default=None, gt=0)
    jurisdiction: str | None = Field(default=None, max_length=200)
    as_of: date | None = None
    procedure_id: str | None = Field(default=None, pattern=r"^[0-9a-fA-F-]{36}$")
