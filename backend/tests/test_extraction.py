import pytest

from extensions import db
from models.procedure_draft import ProcedureDraft


@pytest.fixture
def extraction(client, app, tmp_path, colab_rpc):
    app.config.update(LOCAL_DOCUMENTS_ENABLED=True, DATA_DIR=tmp_path, EMBEDDING_PROVIDER='colab_http')
    from models.procedure import Procedure
    with app.app_context():
        procedure = Procedure(code='ALPHA', name='Thủ tục ALPHA')
        db.session.add(procedure)
        db.session.commit()
        procedure = {'id': procedure.id}
    document = client.post('/api/documents', json={'title': 'ALPHA source', 'content':
        'Trình tự thực hiện\nBước 1: Nộp hồ sơ ALPHA\nNộp tại nơi tiếp nhận.\n'
        'Thành phần hồ sơ\n- Đơn đề nghị ALPHA, 01 bản chính\n'
        'Thời hạn giải quyết: 5 ngày theo dữ liệu mô phỏng.'}).json['document']
    return procedure, document


def draft(client, extraction):
    procedure, document = extraction
    response = client.post(f"/api/procedures/{procedure['id']}/extract", json={'document_id': document['id']})
    assert response.status_code == 201, response.json
    return response.json['draft']


def reviewed_payload(result):
    payload = result['proposal']
    for item in payload['requirements']:
        item['is_required'] = True
    return payload


def test_extract_is_pending_and_keeps_source_evidence(client, extraction):
    procedure, document = extraction
    result = draft(client, extraction)
    assert result['status'] == 'pending' and result['method'] == 'vilegalbert_embeddings_structure_v1'
    assert result['proposal']['steps'] and result['proposal']['requirements']
    requirement = result['proposal']['requirements'][0]
    assert requirement['quantity'] == 1 and requirement['is_required'] is None
    evidence = {chunk['chunk_id']: chunk for chunk in result['evidence']['chunks']}
    assert requirement['source_document_id'] == document['id']
    assert requirement['name'] in evidence[requirement['source_chunk_id']]['content']
    assert len(result['evidence']['groups']) == 6
    approved = client.get(f"/api/procedures/{procedure['id']}").json['procedure']
    assert approved['steps'] == [] and approved['documents'] == []
    assert client.post('/api/search', json={'message': 'ALPHA'}).json['sources'] == []
    assert client.get('/api/procedure-drafts').json['drafts'][0]['id'] == result['id']


def test_review_edits_then_approves_once(client, extraction):
    result = draft(client, extraction)
    payload = reviewed_payload(result)
    payload['steps'][0]['name'] = 'Tên bước đã được nhân sự duyệt'
    response = client.post(f"/api/procedure-drafts/{result['id']}/approve", json=payload)
    assert response.status_code == 200, response.json
    assert response.json['procedure']['steps'][0]['name'] == 'Tên bước đã được nhân sự duyệt'
    assert client.post('/api/search', json={'message': 'ALPHA'}).json['sources']
    assert client.get('/api/procedure-drafts').json['drafts'] == []
    assert client.post(f"/api/procedure-drafts/{result['id']}/approve", json=payload).status_code == 409


def test_unknown_required_status_must_be_reviewed(client, extraction):
    result = draft(client, extraction)
    response = client.post(f"/api/procedure-drafts/{result['id']}/approve", json=result['proposal'])
    assert response.status_code == 400
    assert client.get(f"/api/procedure-drafts/{result['id']}").json['draft']['status'] == 'pending'


def test_reject_does_not_publish(client, extraction):
    result = draft(client, extraction)
    assert client.post(f"/api/procedure-drafts/{result['id']}/reject").status_code == 204
    assert client.post('/api/search', json={'message': 'ALPHA'}).json['sources'] == []
    assert client.post(f"/api/procedure-drafts/{result['id']}/approve", json=reviewed_payload(result)).status_code == 409


def test_concurrent_edit_is_not_overwritten(client, extraction):
    result = draft(client, extraction)
    procedure, _ = extraction
    assert client.put(f"/api/procedures/{procedure['id']}", json={'code': 'ALPHA', 'name': 'Tên mới đã lưu', 'status': 'archived'}).status_code == 200
    assert client.post(f"/api/procedure-drafts/{result['id']}/approve", json=reviewed_payload(result)).status_code == 409
    assert client.get(f"/api/procedures/{procedure['id']}").json['procedure']['name'] == 'Tên mới đã lưu'


def test_citizen_cannot_access_drafts(client, app, extraction):
    from services.auth_service import create_user
    result = draft(client, extraction)
    with app.app_context():
        create_user('review-citizen', 'citizen-password', 'Citizen', 'citizen')
        db.session.commit()
    response = client.post('/api/auth/login', json={'username': 'review-citizen', 'password': 'citizen-password'})
    client.environ_base['HTTP_X_CSRF_TOKEN'] = response.json['csrf_token']
    assert client.get('/api/procedure-drafts').status_code == 403
    assert client.get(f"/api/procedure-drafts/{result['id']}").status_code == 403
    assert client.post(f"/api/procedure-drafts/{result['id']}/approve", json=reviewed_payload(result)).status_code == 403


def test_extraction_failure_leaves_no_draft_or_scope(client, app, extraction, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError('Colab failed')
    monkeypatch.setattr('services.extraction_service.remote_extract', fail)
    procedure, document = extraction
    response = client.post(f"/api/procedures/{procedure['id']}/extract", json={'document_id': document['id']})
    assert response.status_code == 500
    with app.app_context():
        assert db.session.query(ProcedureDraft).count() == 0
    assert client.get(f"/api/procedures/{procedure['id']}").json['procedure']['documents'] == []


def test_save_draft_edits_survive_reload_without_publishing(client, extraction):
    result = draft(client, extraction)
    payload = result['proposal']
    payload['steps'][0]['name'] = 'Edited draft only'
    response = client.put(f"/api/procedure-drafts/{result['id']}", json=payload)
    assert response.status_code == 200, response.json
    saved = client.get(f"/api/procedure-drafts/{result['id']}").json['draft']
    assert saved['proposal']['steps'][0]['name'] == 'Edited draft only'
    assert saved['proposal']['requirements'][0]['is_required'] is None
    assert client.post('/api/search', json={'message': 'ALPHA'}).json['sources'] == []


def test_requires_colab_no_silent_model_fallback(client, app, extraction):
    app.config['EMBEDDING_PROVIDER'] = 'disabled'
    procedure, document = extraction
    response = client.post(f"/api/procedures/{procedure['id']}/extract", json={'document_id': document['id']})
    assert response.status_code == 503
    assert client.get('/api/procedure-drafts').json['drafts'] == []


def test_existing_approved_facts_are_preserved_in_new_draft(client, extraction):
    result = draft(client, extraction)
    payload = reviewed_payload(result)
    assert client.post(f"/api/procedure-drafts/{result['id']}/approve", json=payload).status_code == 200
    second = draft(client, extraction)
    assert len(second['proposal']['steps']) == len(payload['steps'])
    assert len(second['proposal']['requirements']) == len(payload['requirements'])
    assert second['proposal']['requirements'][0]['is_required'] is True
