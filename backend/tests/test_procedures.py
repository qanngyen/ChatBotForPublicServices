import json

import pytest

from extensions import db
from sqlalchemy import select
from tests.helpers import DRIVE, catalog


def document(client, **extra):
    response = client.post('/api/documents', json={'title': 'Nguồn mô phỏng', 'content': 'Trình tự thực hiện\nBUOC_ALPHA.\nThành phần hồ sơ\nGIAY_ALPHA.', 'google_file_url': DRIVE, **extra})
    assert response.status_code == 201, response.json
    return response.json['document']


def stream_events(response):
    return [json.loads(line[6:]) for line in response.get_data(as_text=True).splitlines() if line.startswith('data: ') and line != 'data: [DONE]']


def test_unknown_or_ambiguous_procedure_never_searches_vectors(client, monkeypatch):
    catalog(client, [], code='PROC-A', name='Đăng ký khai sinh trong nước', aliases=['Khai sinh'])
    catalog(client, [], code='PROC-B', name='Đăng ký khai sinh có yếu tố nước ngoài', aliases=['Khai sinh'])
    def forbidden(*args, **kwargs):
        pytest.fail('Chunk/vector retrieval must not run before unique procedure resolution')
    monkeypatch.setattr('services.retrieval_service.search', forbidden)
    for question, status in [('Tôi muốn khai sinh', 'ambiguous'), ('thông tin chưa có trong danh mục', 'not_found')]:
        response = client.post('/api/chat', json={'message': question})
        events = stream_events(response)
        assert next(event['resolution_status'] for event in events if 'resolution_status' in event) == status
        assert not any(event.get('sources') for event in events)


def test_code_and_alias_resolution_without_accents(client):
    procedure = catalog(client, [], code='1.001-KS', name='Đăng ký khai sinh', aliases=['Làm giấy khai sinh'])
    for question in ['Toi muon lam giay khai sinh', 'Hướng dẫn mã 1.001-KS']:
        result = client.post('/api/procedures/resolve', json={'message': question}).json
        assert result['procedure']['id'] == procedure['id']


def test_chunk_scope_prevents_cross_procedure_results(client):
    doc = document(client)
    chunks = client.get('/api/documents/' + doc['id'] + '/chunks').json['chunks']
    assert len(chunks) == 2
    a = catalog(client, [], code='A', name='Thủ tục ALPHA', aliases=['ALPHA'], documents=[{'document_id': doc['id'], 'chunk_ids': [chunks[0]['id']]}])
    b = catalog(client, [], code='B', name='Thủ tục BETA', aliases=['BETA'], documents=[{'document_id': doc['id'], 'chunk_ids': [chunks[1]['id']]}])
    for procedure, forbidden in [(a, 'GIAY_ALPHA'), (b, 'BUOC_ALPHA')]:
        response = client.post('/api/search', json={'message': forbidden, 'procedure_id': procedure['id']})
        assert response.json['sources'] == []


def test_structured_answer_has_per_item_citations_drive_links_and_snapshot(client):
    doc = document(client)
    procedure = catalog(client, [doc['id']], steps=[{'step_number': 1, 'name': 'Bước mô phỏng', 'source_document_id': doc['id']}], requirements=[{'name': 'Hồ sơ mô phỏng', 'quantity': 2, 'document_format': 'Bản mô phỏng', 'source_document_id': doc['id']}], processing_time='Thời gian mô phỏng', details_source_document_id=doc['id'])
    response = client.post('/api/chat', json={'message': 'ALPHA'})
    events = stream_events(response)
    answer = ''.join(event.get('delta', '') for event in events)
    assert '1. Các bước thực hiện' in answer and '2. Hồ sơ cần chuẩn bị' in answer
    assert 'Bước mô phỏng' in answer and 'số lượng: 2' in answer and 'Thời gian mô phỏng' in answer
    assert DRIVE in answer
    snapshot = next(event['answer_data'] for event in events if event.get('answer_data'))
    sources = next(event['sources'] for event in events if event.get('sources'))
    assert all(source['google_file_url'] == DRIVE for source in sources)
    assert snapshot['steps'][0]['citation'] <= len(sources)
    conversation_id = events[0]['conversation_id']
    saved = client.get(f'/api/conversations/{conversation_id}').json['messages'][-1]
    assert saved['procedure_id'] == procedure['id'] and saved['answer_data'] == snapshot


def test_expired_or_archived_source_cannot_back_structured_claims(client):
    doc = document(client, effective_until='2020-01-01')
    procedure = catalog(client, [doc['id']], steps=[{'step_number': 1, 'name': 'Must not appear', 'source_document_id': doc['id']}])
    answer = client.post('/api/chat', json={'message': 'ALPHA', 'as_of': '2026-01-01'}).get_data(as_text=True)
    assert 'Must not appear' not in answer and DRIVE not in answer


def test_unlinked_or_wrong_chunk_evidence_is_rejected_atomically(client):
    first = document(client)
    second = document(client, title='Other source')
    chunk = client.get('/api/documents/' + second['id'] + '/chunks').json['chunks'][0]['id']
    for source_doc, source_chunk in [(second['id'], None), (first['id'], chunk)]:
        response = client.post('/api/procedures', json={'code': 'BAD', 'name': 'Invalid', 'documents': [{'document_id': first['id']}], 'steps': [{'step_number': 1, 'name': 'Invalid', 'source_document_id': source_doc, 'source_chunk_id': source_chunk}]})
        assert response.status_code == 400
    assert client.get('/api/procedures').json['total'] == 0


@pytest.mark.parametrize('url', ['https://example.com/document', 'https://drive.google.com.evil.test/file/d/EXAMPLE/view', 'https://drive.google.com/drive/folders/FOLDER', 'http://drive.google.com/file/d/EXAMPLE/view', 'javascript:alert(1)'])
def test_require_real_drive_host_and_document_shape(client, url):
    assert client.post('/api/documents', json={'title': 'Bad', 'content': 'text', 'google_file_url': url}).status_code == 400


def test_google_docs_links_are_supported(client):
    doc = document(client, google_file_url='https://docs.google.com/document/d/TEST_GOOGLE_DOC/edit')
    assert doc['google_file_id'] == 'TEST_GOOGLE_DOC'


def test_source_removed_after_document_delete_and_old_answer_snapshot_retained(client, app):
    doc = document(client)
    procedure = catalog(client, [doc['id']], steps=[{'step_number': 1, 'name': 'Mô phỏng', 'source_document_id': doc['id']}])
    events = stream_events(client.post('/api/chat', json={'message': 'ALPHA'}))
    conversation_id = events[0]['conversation_id']
    assert client.delete('/api/documents/' + doc['id']).status_code == 204
    result = client.get('/api/procedures/' + procedure['id']).json['procedure']
    assert result['steps'] == [] and result['documents'] == []
    assert client.get(f'/api/conversations/{conversation_id}').json['messages'][-1]['sources']


def test_replace_changes_scope_without_stale_steps(client):
    doc = document(client)
    procedure = catalog(client, [doc['id']], steps=[{'step_number': 1, 'name': 'Old', 'source_document_id': doc['id']}])
    response = client.put('/api/procedures/' + procedure['id'], json={'code': procedure['code'], 'name': procedure['name'], 'status': 'archived', 'documents': []})
    assert response.status_code == 200
    assert response.json['procedure']['steps'] == []
    assert client.post('/api/search', json={'message': 'ALPHA'}).json['sources'] == []


def test_semantic_search_checks_embeddings_only_inside_selected_procedure(client, app, monkeypatch):
    from models.chunk import Chunk
    app.config.update(EMBEDDING_PROVIDER='local_http', EMBEDDING_MODEL='test-embedding')
    monkeypatch.setattr('ai.embeddings.embed', lambda texts, **kwargs: [[1.0, 0.0] for _ in texts])
    a = document(client, title='A')
    b = document(client, title='B')
    pa = catalog(client, [a['id']], code='A', name='ALPHA', aliases=[])
    catalog(client, [b['id']], code='B', name='BETA', aliases=[])
    with app.app_context():
        for chunk in db.session.scalars(select(Chunk).where(Chunk.document_id == b['id'])):
            chunk.embedding_model = 'another-model'
        db.session.commit()
    response = client.post('/api/search', json={'message':'semantic only', 'procedure_id':pa['id']})
    assert response.status_code == 200
    assert {source['document_id'] for source in response.json['sources']} == {a['id']}


def test_regional_procedure_requires_location_before_returning_structured_facts(client):
    doc = document(client)
    procedure = catalog(client, [doc['id']], jurisdiction='Địa bàn A', steps=[{'step_number':1, 'name':'Nội dung chỉ áp dụng A', 'source_document_id':doc['id']}])
    events = stream_events(client.post('/api/chat', json={'message':'ALPHA'}))
    data = next(event['answer_data'] for event in events if 'answer_data' in event)
    answer = ''.join(event.get('delta','') for event in events)
    assert data['requires_jurisdiction'] is True and data['steps'] == []
    assert 'chọn địa bàn' in answer and 'Nội dung chỉ áp dụng A' not in answer
