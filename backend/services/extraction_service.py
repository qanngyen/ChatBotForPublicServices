"""Persist a reviewed business draft from remote Colab analysis; no local inference."""
from flask import abort, current_app, g
from pydantic import ValidationError

from ai.embedding_contract import EmbeddingServiceError, EmbeddingProtocolError
from ai.colab_extraction import extract as remote_extract
from ai.text import normalize
from extensions import db
from models.document import Document
from models.procedure_draft import ProcedureDraft
from services import procedure_service
from services.procedure_draft_service import snapshot, fingerprint
from schemas.procedure import ProcedureProposal


def create(procedure_id, document_id):
    if current_app.config['EMBEDDING_PROVIDER'] != 'colab_http':
        raise EmbeddingServiceError('Bóc tách yêu cầu ViLegalBERT trên Colab. Bật và kiểm tra kết nối Colab trước khi tạo đề xuất.')
    procedure = procedure_service.require_procedure(procedure_id)
    document = db.session.get(Document, document_id)
    if document is None:
        abort(404, description='Không tìm thấy tài liệu')
    if document.status != 'active' or not document.citation_url:
        abort(400, description='Cần tài liệu đang hoạt động và còn tệp nguồn.')
    baseline = fingerprint(procedure)
    proposal = snapshot(procedure)
    if not procedure.document_links and procedure.uploads:
        proposal['status'] = 'active'
    result = remote_extract(procedure, document)
    chunk_map = {chunk.id: chunk for chunk in document.chunks}
    chunks = [chunk_map[chunk_id] for chunk_id in result['selected_chunk_ids']]
    groups = result['groups']
    next_step = max((item['step_number'] for item in proposal['steps']), default=0) + 1
    steps, requirements, details = result['steps'], result['requirements'], result['details']
    for index, step in enumerate(steps):
        step['step_number'] = next_step + index
    existing_step_keys = {normalize(step['name']) for step in proposal['steps']}
    existing_requirement_keys = {normalize(item['name']) for item in proposal['requirements']}
    proposal['steps'] += [step for step in steps if normalize(step['name']) not in existing_step_keys][:max(0, 50 - len(proposal['steps']))]
    proposal['requirements'] += [item for item in requirements if normalize(item['name']) not in existing_requirement_keys][:max(0, 100 - len(proposal['requirements']))]
    for index, item in enumerate(proposal['requirements']):
        item['display_order'] = index
    existing_link = next((link for link in proposal['documents'] if link['document_id'] == document.id), None)
    ids = [chunk.id for chunk in chunks]
    if ids:
        if existing_link:
            existing_link['chunk_ids'] = sorted(set(existing_link['chunk_ids']) | set(ids))
        else:
            proposal['documents'].append({'document_id': document.id, 'chunk_ids': ids, 'role': 'guidance'})
    # A single source field backs all details. Do not mix new details into an
    # already-sourced block from another document.
    if details and proposal.get('details_source_document_id') in (None, document.id):
        for field, value in details.items():
            if not proposal.get(field):
                proposal[field] = value
        proposal['details_source_document_id'] = document.id
    warnings = result['warnings']
    if not ids:
        warnings.append('Chưa chọn được đoạn liên quan. Không có nguồn mới để áp dụng; kiểm tra tên/aliases hoặc tài liệu.')
    if not steps:
        warnings.append('Chưa nhận diện được các dòng Bước trong nguồn đã chọn.')
    if not requirements:
        warnings.append('Chưa nhận diện được danh sách giấy tờ có cấu trúc trong nguồn đã chọn.')
    if details and proposal.get('details_source_document_id') not in (None, document.id):
        warnings.append('Thông tin giải quyết hiện có nguồn từ tài liệu khác nên được giữ nguyên; đối chiếu các đoạn mới nếu muốn thay đổi.')
    try:
        proposal = ProcedureProposal.model_validate(proposal).model_dump(mode='json')
    except ValidationError:
        raise EmbeddingProtocolError('Đề xuất Colab không khớp cấu trúc thủ tục; chưa lưu bản nháp.') from None
    draft = ProcedureDraft(procedure_id=procedure.id, document_id=document.id, created_by=g.user.id,
        proposal=proposal, method=result['method'], warnings=warnings,
        evidence={'chunks': [{'chunk_id': chunk.id, 'document_id': document.id, 'title': document.title, 'page_number': chunk.page_number,
                   'section': chunk.section, 'content': chunk.content} for chunk in chunks], 'groups': groups}, base_fingerprint=baseline)
    db.session.add(draft)
    db.session.commit()
    current_app.logger.info('[extraction] Draft %s saved: %d proposed steps, %d requirements; pending review', draft.id, len(steps), len(requirements))
    return draft
