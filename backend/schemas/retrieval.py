from pydantic import BaseModel, Field


class RetrievedChunk(BaseModel):
    """Giữ nội dung và nguồn cùng nhau xuyên suốt quá trình truy xuất."""
    chunk_id: str
    document_id: str
    content: str = Field(min_length=1)
    score: float | None = None
    source_url: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    section: str | None = None
    title: str = ""
    jurisdiction: str | None = None
    effective_from: str | None = None
    effective_until: str | None = None
    procedure_id: str | None = None
    content_kind: str = "general"
    google_file_url: str | None = None
    evidence_type: str = "chunk"
