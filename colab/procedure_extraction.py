"""Colab-only procedure analysis: BERT source selection plus structural parsing.

This does not claim a fine-tuned extraction head. No Flask or local DB imports.
"""
import math
import re
import unicodedata
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

CONTRACT = 'procedure-extraction-v1'
METHOD = 'vilegalbert_embeddings_structure_v1'


class StrictInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, strict=True)


class ProcedureTarget(StrictInput):
    name: str = Field(min_length=1, max_length=500)
    aliases: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(default_factory=list, max_length=50)


class SourceChunk(StrictInput):
    id: str = Field(min_length=1, max_length=64)
    position: int = Field(ge=0)
    content: str = Field(min_length=1, max_length=16000)
    section: str | None = Field(default=None, max_length=500)
    embedding: list[float] | None = Field(default=None, max_length=8192)


class ExtractionRequest(StrictInput):
    contract: str
    model: str = Field(min_length=1, max_length=200)
    profile_id: str = Field(pattern=r'^[0-9a-f]{64}$')
    procedure: ProcedureTarget
    document_id: str = Field(min_length=1, max_length=64)
    chunks: list[SourceChunk] = Field(min_length=1, max_length=10000)

    @model_validator(mode='after')
    def unique_chunks(self):
        if len({chunk.id for chunk in self.chunks}) != len(self.chunks):
            raise ValueError('Duplicate source IDs')
        if len({chunk.position for chunk in self.chunks}) != len(self.chunks):
            raise ValueError('Duplicate source positions')
        if sum(len(chunk.content) for chunk in self.chunks) > 3_000_000:
            raise ValueError('Source text limit exceeded')
        return self


def _normalize(text):
    value = unicodedata.normalize('NFD', text.casefold()).replace('\u0111', 'd')
    return re.sub(r'\s+', ' ', ''.join(char for char in value if unicodedata.category(char) != 'Mn')).strip()


def _classify_section(section):
    heading = _normalize(section or '')
    labels = {'requirements': ('thanh phan ho so', 'ho so can', 'giay to can'),
              'steps': ('trinh tu', 'cac buoc', 'buoc ', 'quy trinh')}
    return next((kind for kind, names in labels.items() if any(name in heading for name in names)), 'general')


def extract_fields(chunks, document_id, next_step=1):
    steps, requirements, details = [], [], {}
    seen = set()
    labels = {
        'processing_agency': r'cơ quan (?:thực hiện|giải quyết)',
        'receiving_agency': r'(?:nơi|cơ quan) tiếp nhận',
        'processing_time': r'thời (?:hạn|gian) giải quyết',
        'fee': r'(?:lệ phí|phí)', 'result_description': r'kết quả(?: thực hiện)?',
    }
    for chunk in chunks:
        kind = _classify_section(chunk.section)
        matches = list(re.finditer(r'(?im)^\s*(?:[-•]\s*)?Bước\s+\d+\s*[:.)-]?\s*(.+)', chunk.content))
        for index, match in enumerate(matches):
            text = chunk.content[match.start():matches[index + 1].start() if index + 1 < len(matches) else len(chunk.content)].strip()
            key = ('step', _normalize(match.group(1)))
            if key in seen or len(steps) >= 50:
                continue
            seen.add(key)
            steps.append({'step_number': next_step + len(steps), 'name': match.group(1).strip()[:500],
                          'description': text[:4000], 'source_document_id': document_id, 'source_chunk_id': chunk.id})
        if kind == 'requirements':
            for line in chunk.content.splitlines():
                match = re.match(r'^\s*(?:[-•+]\s+|\d+[.)]\s+)(.+)', line)
                if not match:
                    continue
                text = match.group(1).strip()
                key = ('requirement', _normalize(text))
                if key in seen or len(requirements) >= 100 or _classify_section(text) == 'requirements':
                    continue
                seen.add(key)
                quantity = re.search(r'\b(\d{1,3})\s*(?:bản|bộ)\b', text, re.I)
                document_format = re.search(r'\bbản\s+(?:chính|sao)\b', text, re.I)
                requirements.append({'name': text[:500], 'description': text[:4000],
                    'quantity': int(quantity.group(1)) if quantity and int(quantity.group(1)) > 0 else None,
                    'document_format': document_format.group(0) if document_format else None,
                    'is_required': None, 'notes': None,
                    'display_order': len(requirements), 'source_document_id': document_id, 'source_chunk_id': chunk.id})
        for field, label in labels.items():
            match = re.search(r'(?im)^\s*(?:[-•]\s*)?(?:' + label + r')\s*:\s*([^\n]+)', chunk.content)
            if match and field not in details:
                limit = 2000 if field in {'fee', 'result_description'} else 300 if field.endswith('agency') else 500
                details[field] = match.group(1).strip()[:limit]
    return steps, requirements, details


FIELD_QUERIES = {
    'steps': 'Trình tự thực hiện, các bước thực hiện',
    'requirements': 'Thành phần hồ sơ, giấy tờ cần chuẩn bị',
    'processing_time': 'Thời hạn giải quyết', 'fee': 'Phí, lệ phí',
    'agency': 'Cơ quan thực hiện, nơi tiếp nhận hồ sơ', 'result': 'Kết quả thực hiện thủ tục',
}


def _unit(vector, dimensions):
    if len(vector) != dimensions or any(isinstance(x, bool) or not math.isfinite(x) for x in vector):
        raise ValueError('Invalid embedding')
    norm = math.hypot(*vector)
    if not norm:
        raise ValueError('Zero embedding')
    return [x / norm for x in vector]


def analyze(payload, encode, dimensions):
    chunks = sorted(payload.chunks, key=lambda chunk: chunk.position)
    missing = [chunk for chunk in chunks if chunk.embedding is None]
    for start in range(0, len(missing), 8):
        batch = missing[start:start + 8]
        vectors = encode([chunk.content for chunk in batch])
        if len(vectors) != len(batch):
            raise ValueError('Wrong embedding count')
        for chunk, vector in zip(batch, vectors):
            chunk.embedding = vector
    vectors = {chunk.id: _unit(chunk.embedding, dimensions) for chunk in chunks}
    query = ' '.join([payload.procedure.name, *payload.procedure.aliases])
    queries = [query, *[payload.procedure.name + ': ' + label for label in FIELD_QUERIES.values()]]
    query_vectors = encode(queries)
    if len(query_vectors) != len(queries):
        raise ValueError('Wrong query count')
    query_vectors = [_unit(vector, dimensions) for vector in query_vectors]

    def ranking(vector, pool):
        scored = [(chunk, sum(a * b for a, b in zip(vector, vectors[chunk.id]))) for chunk in pool]
        return sorted([(chunk, score) for chunk, score in scored if score >= 0.35], key=lambda pair: (-pair[1], pair[0].position))

    top = ranking(query_vectors[0], chunks)[:12]
    positions = {chunk.position + offset for chunk, _ in top for offset in (-1, 0, 1)}
    selected = [chunk for chunk in chunks if chunk.position in positions][:40]
    groups = []
    for index, (field, label) in enumerate(FIELD_QUERIES.items(), 1):
        groups.append({'field': field, 'label': label, 'candidates': [
            {'chunk_id': chunk.id, 'score': score} for chunk, score in ranking(query_vectors[index], selected)[:4]]})
    steps, requirements, details = extract_fields(selected, payload.document_id)
    warnings = ['Đề xuất được xử lý trên Colab: ViLegalBERT chọn đoạn; bộ xử lý cấu trúc điền các trường nhận diện được. Checkpoint chưa có đầu bóc tách trường đã fine-tune.',
                'Cần đối chiếu nguồn, sửa và duyệt; mục chưa xác định không được tự suy đoán.']
    if not selected:
        warnings.append('Chưa chọn được đoạn phù hợp với thủ tục.')
    return {'contract': CONTRACT, 'method': METHOD, 'selected_chunk_ids': [chunk.id for chunk in selected],
            'steps': steps, 'requirements': requirements, 'details': details,
            'groups': groups, 'warnings': warnings}


def register_procedure_extraction(app, encode, profile, profile_id, authorized, lock):
    from fastapi import Depends, HTTPException

    # Allow rerunning the appended cell without accumulating duplicate routes.
    app.router.routes[:] = [route for route in app.router.routes if getattr(route, 'path', None) != '/v1/extract']

    @app.post('/v1/extract', dependencies=[Depends(authorized)])
    def extract(payload: ExtractionRequest):
        if payload.contract != CONTRACT or payload.model != profile['model'] or payload.profile_id != profile_id:
            raise HTTPException(status_code=409, detail='Contract/model/profile mismatch')
        try:
            with lock:
                result = analyze(payload, encode, profile['dimensions'])
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail='Invalid extraction input or model output') from None
        return {**result, 'model': profile['model'], 'profile_id': profile_id}
