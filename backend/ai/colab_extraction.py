"""Remote analysis client. Local code only validates and persists its proposals."""
from flask import current_app
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai.colab_embeddings import settings, new_client, request_json, validate_info, model_key
from ai.embedding_contract import EmbeddingProtocolError, EmbeddingProfileMismatch, EmbeddingServiceError
from schemas.procedure import StepInput, ProposedRequirement

CONTRACT = 'procedure-extraction-v1'


class Candidate(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    chunk_id: str
    score: float = Field(ge=-1.000001, le=1.000001)


class EvidenceGroup(BaseModel):
    model_config = ConfigDict(extra='forbid')
    field: Literal['steps', 'requirements', 'processing_time', 'fee', 'agency', 'result']
    label: str = Field(min_length=1, max_length=100)
    candidates: list[Candidate] = Field(max_length=4)


class RemoteResult(BaseModel):
    model_config = ConfigDict(extra='forbid')
    contract: str
    method: str
    model: str
    profile_id: str
    selected_chunk_ids: list[str] = Field(max_length=40)
    steps: list[StepInput] = Field(max_length=50)
    requirements: list[ProposedRequirement] = Field(max_length=100)
    details: dict[str, str]
    groups: list[EvidenceGroup] = Field(min_length=6, max_length=6)
    warnings: list[Annotated[str, Field(max_length=1000)]] = Field(max_length=20)


def extract(procedure, document):
    if current_app.config['EMBEDDING_PROVIDER'] != 'colab_http':
        raise EmbeddingServiceError('Cần API ViLegalBERT trên Colab để bóc tách tài liệu.')
    url = settings()
    chunks = {chunk.id: chunk for chunk in document.chunks}
    key = model_key()
    if not chunks or any(chunk.embedding_model != key or not chunk.embedding for chunk in chunks.values()):
        raise EmbeddingProfileMismatch('Tài liệu chưa có embedding đúng profile; cần lập lại chỉ mục.')
    payload = {'contract': CONTRACT, 'model': current_app.config['EMBEDDING_MODEL'],
               'profile_id': current_app.config['EMBEDDING_PROFILE_ID'], 'document_id': document.id,
               'procedure': {'name': procedure.name, 'aliases': procedure.aliases},
               'chunks': [{'id': chunk.id, 'position': chunk.position, 'content': chunk.content,
                           'section': chunk.section, 'embedding': chunk.embedding} for chunk in chunks.values()]}
    current_app.logger.info('[Colab extraction] Sending %d source chunks for procedure %s', len(chunks), procedure.id)
    with new_client() as client:
        validate_info(request_json(client, 'GET', url + '/info'))
        body = request_json(client, 'POST', url + '/extract', json=payload,
                            missing_message='Colab chưa có /v1/extract. Chạy ô API bóc tách mới trong notebook; không có xử lý thay thế ở local.')
    try:
        result = RemoteResult.model_validate(body)
    except ValidationError:
        raise EmbeddingProtocolError('Kết quả bóc tách Colab không đúng hợp đồng.') from None
    if result.contract != CONTRACT or result.method != 'vilegalbert_embeddings_structure_v1':
        raise EmbeddingProtocolError('Phiên bản bóc tách Colab không được hỗ trợ.')
    if result.model != payload['model'] or result.profile_id != payload['profile_id']:
        raise EmbeddingProfileMismatch('Profile bóc tách không khớp cấu hình local.')
    selected = set(result.selected_chunk_ids)
    if len(selected) != len(result.selected_chunk_ids) or not selected <= chunks.keys():
        raise EmbeddingProtocolError('Colab trả ID nguồn không thuộc tài liệu đã gửi.')
    for item in [*result.steps, *result.requirements]:
        if item.source_document_id != document.id or item.source_chunk_id not in selected:
            raise EmbeddingProtocolError('Dữ kiện bóc tách dẫn nguồn không hợp lệ.')
        if item.name not in chunks[item.source_chunk_id].content:
            raise EmbeddingProtocolError('Tên dữ kiện bóc tách không có trong đoạn nguồn.')
        if item.description and item.description not in chunks[item.source_chunk_id].content:
            raise EmbeddingProtocolError('Mô tả bóc tách không có trong đoạn nguồn.')
    allowed_details = {'processing_agency', 'receiving_agency', 'processing_time', 'fee', 'result_description'}
    if not result.details.keys() <= allowed_details:
        raise EmbeddingProtocolError('Colab trả trường thông tin không được hỗ trợ.')
    for value in result.details.values():
        if not any(value in chunks[chunk_id].content for chunk_id in selected):
            raise EmbeddingProtocolError('Thông tin giải quyết không có trong đoạn nguồn.')
    for group in result.groups:
        if any(candidate.chunk_id not in selected for candidate in group.candidates):
            raise EmbeddingProtocolError('Nhóm chứng cứ Colab không hợp lệ.')
    if len({group.field for group in result.groups}) != 6:
        raise EmbeddingProtocolError('Nhóm chứng cứ Colab trùng lặp.')
    current_app.logger.info('[Colab extraction] Received %d steps, %d requirements', len(result.steps), len(result.requirements))
    return result.model_dump()
