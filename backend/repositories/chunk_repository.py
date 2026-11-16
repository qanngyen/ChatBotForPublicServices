from sqlalchemy import and_, or_, select
from sqlalchemy.orm import joinedload

from extensions import db
from models.chunk import Chunk
from models.document import Document
from models.procedure import ProcedureChunk, Procedure, ProcedureDocument


def eligible_chunks(*, procedure_id, as_of, jurisdiction=None, limit=20000):
    statement = select(Chunk).join(Document).join(ProcedureChunk, ProcedureChunk.chunk_id == Chunk.id).join(Procedure, Procedure.id == ProcedureChunk.procedure_id).join(ProcedureDocument, and_(ProcedureDocument.procedure_id == Procedure.id, ProcedureDocument.document_id == Document.id)).options(joinedload(Chunk.document)).where(
        ProcedureChunk.procedure_id == procedure_id,
        Procedure.status == "active",
        Document.status == "active",
        or_(Document.effective_from.is_(None), Document.effective_from <= as_of),
        or_(Document.effective_until.is_(None), Document.effective_until >= as_of),
    )
    if jurisdiction:
        statement = statement.where(or_(Document.jurisdiction.is_(None), Document.jurisdiction == jurisdiction))
        statement = statement.where(or_(Procedure.jurisdiction.is_(None), Procedure.jurisdiction == jurisdiction))
    rows = list(db.session.scalars(statement.order_by(Chunk.id).limit(limit + 1)))
    if len(rows) > limit:
        raise ValueError("Kho tài liệu vượt giới hạn tìm kiếm trong bộ nhớ; cần chuyển sang chỉ mục vector chuyên dụng")
    from schemas.drive import drive_reference
    eligible = []
    for chunk in rows:
        if chunk.document.citation_url and not chunk.document.google_file_url:
            eligible.append(chunk)
            continue
        try:
            if not chunk.document.google_file_url or not chunk.document.google_file_id:
                continue
            drive_reference(chunk.document.google_file_url)
        except ValueError:
            continue
        eligible.append(chunk)
    return eligible
