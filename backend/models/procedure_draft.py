"""Reviewable extraction proposals; never queried by citizen retrieval."""
from datetime import datetime, timezone
from uuid import uuid4

from extensions import db


class ProcedureDraft(db.Model):
    __tablename__ = 'procedure_drafts'
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid4()))
    procedure_id = db.Column(db.String(36), db.ForeignKey('procedures.id', ondelete='CASCADE'), nullable=False, index=True)
    document_id = db.Column(db.String(36), db.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False)
    created_by = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.String(20), nullable=False, default='pending', index=True)
    method = db.Column(db.String(100), nullable=False)
    proposal = db.Column(db.JSON, nullable=False)
    evidence = db.Column(db.JSON, nullable=False)
    warnings = db.Column(db.JSON, nullable=False)
    base_fingerprint = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    reviewed_at = db.Column(db.DateTime(timezone=True))
    reviewed_by = db.Column(db.String(36), db.ForeignKey('users.id'))
    __table_args__ = (db.CheckConstraint("status IN ('pending','approved','rejected')", name='ck_draft_status'),)

    def to_dict(self):
        return {key: getattr(self, key) for key in ('id', 'procedure_id', 'document_id', 'status', 'method', 'proposal', 'evidence', 'warnings')} | {
            'created_at': self.created_at.isoformat(),
        }
