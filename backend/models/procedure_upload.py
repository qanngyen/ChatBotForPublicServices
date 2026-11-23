"""Uploaded source files belong to a procedure before they become approved evidence."""
from datetime import datetime, timezone

from extensions import db


class ProcedureUpload(db.Model):
    __tablename__ = 'procedure_uploads'
    procedure_id = db.Column(db.String(36), db.ForeignKey('procedures.id', ondelete='CASCADE'), primary_key=True)
    document_id = db.Column(db.String(36), db.ForeignKey('documents.id', ondelete='CASCADE'), primary_key=True)
    uploaded_by = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    procedure = db.relationship('Procedure', back_populates='uploads')
    document = db.relationship('Document', back_populates='uploads')
