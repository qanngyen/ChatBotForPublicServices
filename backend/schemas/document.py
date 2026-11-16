from datetime import date
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator
from schemas.drive import drive_reference


class DocumentMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=300)
    source_url: str | None = Field(default=None, max_length=2000)
    google_file_url: str | None = Field(default=None, max_length=2000)
    procedure_code: str | None = Field(default=None, max_length=100)
    jurisdiction: str | None = Field(default=None, max_length=200)
    issuer: str | None = Field(default=None, max_length=300)
    category: str | None = Field(default=None, max_length=200)
    version: str | None = Field(default=None, max_length=100)
    effective_from: date | None = None
    effective_until: date | None = None

    @field_validator("source_url")
    @classmethod
    def valid_url(cls, value):
        return str(AnyHttpUrl(value)) if value else None

    @field_validator("jurisdiction", "procedure_code", "issuer", "category", "version")
    @classmethod
    def empty_to_none(cls, value):
        return value or None

    @model_validator(mode="after")
    def valid_dates(self, info: ValidationInfo):
        candidate = self.google_file_url or self.source_url
        managed = bool((info.context or {}).get('managed_drive'))
        local = bool((info.context or {}).get('local_documents'))
        if not candidate and not managed and not local:
            raise ValueError("Cần cung cấp google_file_url là link tài liệu Google Drive")
        if local:
            self.google_file_url = None
        elif not managed:
            self.google_file_url, _ = drive_reference(candidate)
        else:
            self.google_file_url = None
        if self.effective_from and self.effective_until and self.effective_until < self.effective_from:
            raise ValueError("Ngày hết hiệu lực phải từ ngày hiệu lực trở đi")
        return self


class TextDocument(DocumentMetadata):
    content: str = Field(min_length=1, max_length=2_000_000)


class DocumentStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "archived"]
