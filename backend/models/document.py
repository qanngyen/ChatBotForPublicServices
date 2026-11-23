from datetime import datetime, timezone
from uuid import uuid4

from extensions import db


class Document(db.Model):
    __tablename__ = "documents"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid4()))
    title = db.Column(db.String(300), nullable=False)
    filename = db.Column(db.String(300))
    checksum = db.Column(db.String(64), nullable=False, unique=True)
    source_url = db.Column(db.Text)
    google_file_url = db.Column(db.Text)
    google_file_id = db.Column(db.String(200), index=True)
    procedure_code = db.Column(db.String(100))
    jurisdiction = db.Column(db.String(200), index=True)
    issuer = db.Column(db.String(300))
    category = db.Column(db.String(200))
    effective_from = db.Column(db.Date)
    effective_until = db.Column(db.Date)
    version = db.Column(db.String(100))
    status = db.Column(db.String(20), nullable=False, default="active", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    chunks = db.relationship("Chunk", back_populates="document", cascade="all, delete-orphan", order_by="Chunk.position")
    uploads = db.relationship('ProcedureUpload', back_populates='document', cascade='all, delete-orphan')
    procedure_links = db.relationship("ProcedureDocument", back_populates="document", cascade="all, delete-orphan")
    sourced_steps = db.relationship("ProcedureStep", back_populates="source_document", foreign_keys="ProcedureStep.source_document_id", cascade="all, delete-orphan")
    sourced_requirements = db.relationship("ProcedureRequirement", back_populates="source_document", foreign_keys="ProcedureRequirement.source_document_id", cascade="all, delete-orphan")

    def to_dict(self):
        fields = ("id", "title", "filename", "source_url", "google_file_url", "google_file_id", "procedure_code", "jurisdiction", "issuer", "category", "version", "status")
        result = {name: getattr(self, name) for name in fields}
        result['file_url'] = self.citation_url
        result.update({name: getattr(self, name).isoformat() if getattr(self, name) else None for name in ("effective_from", "effective_until", "created_at")})
        return result

    @property
    def local_path(self):
        from flask import current_app
        from pathlib import Path
        return Path(current_app.config['DATA_DIR']) / 'raw' / self.checksum

    @property
    def citation_url(self):
        if self.google_file_url:
            return self.google_file_url
        if self.local_path.is_file():
            return f'/api/documents/{self.id}/file'
        return None
