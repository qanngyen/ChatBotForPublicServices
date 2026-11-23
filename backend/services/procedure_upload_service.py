"""Keep uploaded files attached to a procedure while remote analysis is pending."""
from flask import abort, current_app, g
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError

from ai.embedding_contract import EmbeddingServiceError
from extensions import db
from models.procedure import Procedure, ProcedureDocument
from models.procedure_upload import ProcedureUpload
from models.procedure_draft import ProcedureDraft
from models.document import Document
from services import ingestion_service, extraction_service, procedure_service


def import_file(registration, filename, data, metadata, procedure=None):
    if procedure is None and db.session.scalar(select(Procedure.id).where(Procedure.code == registration.code)):
        abort(409, description='Mã thủ tục đã tồn tại.')
    metadata.setdefault('title', registration.name if registration else procedure.name)
    metadata['procedure_code'] = registration.code if registration else procedure.code
    document, _ = ingestion_service.ingest(filename, data, metadata)
    try:
        if procedure is None:
            procedure = Procedure(**registration.model_dump(), status='archived')
            db.session.add(procedure)
            db.session.flush()
        if db.session.get(ProcedureUpload, (procedure.id, document.id)) is None:
            db.session.add(ProcedureUpload(procedure_id=procedure.id, document_id=document.id, uploaded_by=g.user.id))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, description='Thủ tục hoặc tài liệu đã được tạo đồng thời. Tải lại danh mục để tiếp tục.')
    try:
        draft = extraction_service.create(procedure.id, document.id)
        return procedure, document, draft, None
    except EmbeddingServiceError as error:
        db.session.rollback()
        current_app.logger.warning('[procedure upload] Source saved; remote extraction unavailable (%s)', type(error).__name__)
        return procedure, document, None, str(error)


def documents(procedure_id):
    procedure_service.require_procedure(procedure_id)
    uploaded = select(ProcedureUpload.document_id).where(ProcedureUpload.procedure_id == procedure_id)
    approved = select(ProcedureDocument.document_id).where(ProcedureDocument.procedure_id == procedure_id)
    drafted = select(ProcedureDraft.document_id).where(ProcedureDraft.procedure_id == procedure_id)
    rows = db.session.scalars(select(Document).where(or_(Document.id.in_(uploaded), Document.id.in_(approved), Document.id.in_(drafted))).order_by(Document.created_at.desc()))
    return [{**document.to_dict(), 'chunk_count': len(document.chunks)} for document in rows]
