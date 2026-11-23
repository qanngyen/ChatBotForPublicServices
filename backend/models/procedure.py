"""Procedure catalog and source-backed structured facts."""
from datetime import datetime, timezone
from uuid import uuid4

from extensions import db


def new_id():
    return str(uuid4())


class Procedure(db.Model):
    __tablename__ = "procedures"
    id = db.Column(db.String(36), primary_key=True, default=new_id)
    code = db.Column(db.String(100), nullable=False, unique=True)
    name = db.Column(db.String(500), nullable=False)
    aliases = db.Column(db.JSON, nullable=False, default=list)
    description = db.Column(db.Text)
    jurisdiction = db.Column(db.String(200), index=True)
    status = db.Column(db.String(20), nullable=False, default="active")
    processing_agency = db.Column(db.String(300))
    receiving_agency = db.Column(db.String(300))
    processing_time = db.Column(db.String(500))
    fee = db.Column(db.Text)
    submission_methods = db.Column(db.JSON, nullable=False, default=list)
    result_description = db.Column(db.Text)
    details_source_document_id = db.Column(db.String(36), db.ForeignKey("documents.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    document_links = db.relationship("ProcedureDocument", back_populates="procedure", cascade="all, delete-orphan")
    uploads = db.relationship('ProcedureUpload', back_populates='procedure', cascade='all, delete-orphan')
    chunk_links = db.relationship("ProcedureChunk", back_populates="procedure", cascade="all, delete-orphan")
    steps = db.relationship("ProcedureStep", back_populates="procedure", foreign_keys="ProcedureStep.procedure_id", cascade="all, delete-orphan", order_by="ProcedureStep.step_number")
    requirements = db.relationship("ProcedureRequirement", back_populates="procedure", foreign_keys="ProcedureRequirement.procedure_id", cascade="all, delete-orphan", order_by="ProcedureRequirement.display_order")
    __table_args__ = (db.CheckConstraint("status IN ('active', 'archived')", name="ck_procedure_status"),)

    def summary(self):
        return {"id": self.id, "code": self.code, "name": self.name, "aliases": self.aliases, "jurisdiction": self.jurisdiction, "status": self.status}


class ProcedureDocument(db.Model):
    __tablename__ = "procedure_documents"
    procedure_id = db.Column(db.String(36), db.ForeignKey("procedures.id", ondelete="CASCADE"), primary_key=True)
    document_id = db.Column(db.String(36), db.ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    role = db.Column(db.String(50), nullable=False, default="guidance")
    procedure = db.relationship("Procedure", back_populates="document_links")
    document = db.relationship("Document", back_populates="procedure_links")


class ProcedureChunk(db.Model):
    __tablename__ = "procedure_chunks"
    procedure_id = db.Column(db.String(36), db.ForeignKey("procedures.id", ondelete="CASCADE"), primary_key=True)
    chunk_id = db.Column(db.String(36), db.ForeignKey("chunks.id", ondelete="CASCADE"), primary_key=True)
    procedure = db.relationship("Procedure", back_populates="chunk_links")
    chunk = db.relationship("Chunk", back_populates="procedure_links")


class ProcedureStep(db.Model):
    __tablename__ = "procedure_steps"
    id = db.Column(db.String(36), primary_key=True, default=new_id)
    procedure_id = db.Column(db.String(36), db.ForeignKey("procedures.id", ondelete="CASCADE"), nullable=False, index=True)
    step_number = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(500), nullable=False)
    description = db.Column(db.Text)
    responsible_agency = db.Column(db.String(300))
    processing_time = db.Column(db.String(500))
    source_document_id = db.Column(db.String(36), db.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    source_chunk_id = db.Column(db.String(36), db.ForeignKey("chunks.id", ondelete="SET NULL"))
    procedure = db.relationship("Procedure", back_populates="steps", foreign_keys=[procedure_id])
    source_document = db.relationship("Document", back_populates="sourced_steps", foreign_keys=[source_document_id])
    __table_args__ = (
        db.UniqueConstraint("procedure_id", "step_number", name="uq_procedure_step_number"),
        db.CheckConstraint("step_number > 0", name="ck_step_positive"),
        db.ForeignKeyConstraint(["procedure_id", "source_document_id"], ["procedure_documents.procedure_id", "procedure_documents.document_id"], ondelete="CASCADE", name="fk_step_linked_source"),
    )


class ProcedureRequirement(db.Model):
    __tablename__ = "procedure_requirements"
    id = db.Column(db.String(36), primary_key=True, default=new_id)
    procedure_id = db.Column(db.String(36), db.ForeignKey("procedures.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(500), nullable=False)
    description = db.Column(db.Text)
    quantity = db.Column(db.Integer)
    is_required = db.Column(db.Boolean, nullable=False, default=True)
    document_format = db.Column(db.String(200))
    notes = db.Column(db.Text)
    display_order = db.Column(db.Integer, nullable=False, default=0)
    source_document_id = db.Column(db.String(36), db.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    source_chunk_id = db.Column(db.String(36), db.ForeignKey("chunks.id", ondelete="SET NULL"))
    procedure = db.relationship("Procedure", back_populates="requirements", foreign_keys=[procedure_id])
    source_document = db.relationship("Document", back_populates="sourced_requirements", foreign_keys=[source_document_id])
    __table_args__ = (
        db.CheckConstraint("quantity IS NULL OR quantity > 0", name="ck_requirement_quantity"),
        db.CheckConstraint("display_order >= 0", name="ck_requirement_order"),
        db.ForeignKeyConstraint(["procedure_id", "source_document_id"], ["procedure_documents.procedure_id", "procedure_documents.document_id"], ondelete="CASCADE", name="fk_requirement_linked_source"),
    )
