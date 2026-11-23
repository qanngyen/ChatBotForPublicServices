from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Name = Annotated[str, Field(min_length=1, max_length=500)]
Identifier = Annotated[str, Field(pattern=r"^[0-9a-fA-F-]{36}$")]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DocumentLink(InputModel):
    document_id: Identifier
    chunk_ids: list[Identifier] | None = Field(default=None, max_length=20000)
    role: str = Field(default="guidance", min_length=1, max_length=50)


class StepInput(InputModel):
    step_number: int = Field(gt=0)
    name: Name
    description: str | None = Field(default=None, max_length=4000)
    responsible_agency: str | None = Field(default=None, max_length=300)
    processing_time: str | None = Field(default=None, max_length=500)
    source_document_id: Identifier
    source_chunk_id: Identifier | None = None


class RequirementInput(InputModel):
    name: Name
    description: str | None = Field(default=None, max_length=4000)
    quantity: int | None = Field(default=None, gt=0)
    is_required: bool = True
    document_format: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    display_order: int = Field(default=0, ge=0)
    source_document_id: Identifier
    source_chunk_id: Identifier | None = None


class ProcedureInput(InputModel):
    code: str = Field(min_length=1, max_length=100)
    name: Name
    aliases: list[Name] = Field(default_factory=list, max_length=50)
    description: str | None = Field(default=None, max_length=5000)
    jurisdiction: str | None = Field(default=None, max_length=200)
    status: Literal["active", "archived"] = "active"
    processing_agency: str | None = Field(default=None, max_length=300)
    receiving_agency: str | None = Field(default=None, max_length=300)
    processing_time: str | None = Field(default=None, max_length=500)
    fee: str | None = Field(default=None, max_length=2000)
    submission_methods: list[Name] = Field(default_factory=list, max_length=20)
    result_description: str | None = Field(default=None, max_length=2000)
    details_source_document_id: Identifier | None = None
    documents: list[DocumentLink] = Field(default_factory=list, max_length=100)
    steps: list[StepInput] = Field(default_factory=list, max_length=50)
    requirements: list[RequirementInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def unique_items(self):
        numbers = [step.step_number for step in self.steps]
        if len(numbers) != len(set(numbers)):
            raise ValueError("Số thứ tự bước bị trùng")
        ids = [link.document_id for link in self.documents]
        if len(ids) != len(set(ids)):
            raise ValueError("Tài liệu liên kết bị trùng")
        has_details = any((self.processing_agency, self.receiving_agency, self.processing_time, self.fee, self.submission_methods, self.result_description))
        if has_details and not self.details_source_document_id:
            raise ValueError("Thông tin cơ quan, thời hạn, lệ phí cần tài liệu nguồn")
        self.jurisdiction = self.jurisdiction or None
        return self


class ProposedRequirement(RequirementInput):
    is_required: bool | None = None


class ProcedureProposal(ProcedureInput):
    requirements: list[ProposedRequirement] = Field(default_factory=list, max_length=100)


class ProcedureRegistration(InputModel):
    code: str = Field(min_length=1, max_length=100)
    name: Name
    aliases: list[Name] = Field(default_factory=list, max_length=50)
    description: str | None = Field(default=None, max_length=5000)
    jurisdiction: str | None = Field(default=None, max_length=200)
