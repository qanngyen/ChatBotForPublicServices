from uuid import uuid4

from extensions import db


class Chunk(db.Model):
    __tablename__ = "chunks"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid4()))
    document_id = db.Column(db.String(36), db.ForeignKey("documents.id"), nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False)
    content = db.Column(db.Text, nullable=False)
    page_number = db.Column(db.Integer)
    section = db.Column(db.String(300))
    content_kind = db.Column(db.String(30), nullable=False, default="general", server_default="general")
    embedding = db.Column(db.JSON)
    embedding_model = db.Column(db.String(500))
    document = db.relationship("Document", back_populates="chunks")
    procedure_links = db.relationship("ProcedureChunk", back_populates="chunk", cascade="all, delete-orphan")
    __table_args__ = (db.UniqueConstraint("document_id", "position"),)
