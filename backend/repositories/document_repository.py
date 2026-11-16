from sqlalchemy import func, select

from extensions import db
from models.chunk import Chunk
from models.document import Document


def list_documents(limit=50, offset=0):
    counts = select(Chunk.document_id, func.count(Chunk.id).label("n")).group_by(Chunk.document_id).subquery()
    statement = select(Document, func.coalesce(counts.c.n, 0)).outerjoin(counts, counts.c.document_id == Document.id).order_by(Document.created_at.desc()).limit(limit).offset(offset)
    rows = db.session.execute(statement).all()
    return [{**doc.to_dict(), "chunk_count": count} for doc, count in rows], db.session.scalar(select(func.count()).select_from(Document))


def get_document(document_id):
    return db.session.get(Document, document_id)


def by_checksum(checksum):
    return db.session.scalar(select(Document).where(Document.checksum == checksum))
