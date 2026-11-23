import io
import json

from extensions import db
from models.procedure import Procedure
from models.procedure_draft import ProcedureDraft


SOURCE = 'Trình tự thực hiện\nBước 1: Nộp hồ sơ ALPHA.\nThành phần hồ sơ\n- Đơn đề nghị ALPHA, 01 bản chính'


def upload(client, code='UPLOAD-ALPHA', source=SOURCE):
    return client.post('/api/procedures/import', data={
        'procedure': json.dumps({'code': code, 'name': 'Thủ tục ALPHA'}),
        'metadata': json.dumps({'title': 'Nguồn ALPHA'}),
        'file': (io.BytesIO(source.encode()), 'alpha.txt'),
    })


def test_new_procedure_requires_document(client):
    assert client.post('/api/procedures', json={'code': 'EMPTY', 'name': 'No document'}).status_code == 400
    response = client.post('/api/procedures/import', data={'procedure': json.dumps({'code': 'EMPTY', 'name': 'No document'})})
    assert response.status_code == 400
    assert client.get('/api/procedures').json['total'] == 0


def test_import_upload_remote_draft_review_publish(client, app, tmp_path, colab_rpc):
    app.config.update(LOCAL_DOCUMENTS_ENABLED=True, DATA_DIR=tmp_path)
    response = upload(client)
    assert response.status_code == 201, response.json
    result = response.json
    procedure, draft = result['procedure'], result['draft']
    assert procedure['status'] == 'archived' and procedure['documents'] == []
    assert draft['proposal']['status'] == 'active'
    files = client.get(f"/api/procedures/{procedure['id']}/documents").json['documents']
    assert len(files) == 1 and files[0]['id'] == result['document']['id']
    assert client.post('/api/search', json={'message': 'UPLOAD-ALPHA'}).json['sources'] == []
    payload = draft['proposal']
    for item in payload['requirements']:
        item['is_required'] = True
    assert client.post(f"/api/procedure-drafts/{draft['id']}/approve", json=payload).status_code == 200
    assert client.get('/api/procedures').json['procedures'][0]['status'] == 'active'
    assert client.post('/api/search', json={'message': 'UPLOAD-ALPHA'}).json['sources']


def test_old_colab_missing_api_keeps_upload_private_and_retryable(client, app, tmp_path, colab_rpc):
    app.config.update(LOCAL_DOCUMENTS_ENABLED=True, DATA_DIR=tmp_path)
    colab_rpc.router.routes[:] = [route for route in colab_rpc.router.routes if getattr(route, 'path', None) != '/v1/extract']
    response = upload(client)
    assert response.status_code == 202, response.json
    result = response.json
    assert '/v1/extract' in result['extraction_error'] and result['draft'] is None
    assert result['procedure']['status'] == 'archived'
    assert client.get(f"/api/procedures/{result['procedure']['id']}/documents").json['documents']
    with app.app_context():
        assert db.session.query(ProcedureDraft).count() == 0


def test_invalid_file_does_not_create_empty_procedure(client, app, tmp_path, colab_rpc):
    app.config.update(LOCAL_DOCUMENTS_ENABLED=True, DATA_DIR=tmp_path)
    response = client.post('/api/procedures/import', data={
        'procedure': json.dumps({'code': 'BAD', 'name': 'Bad file'}),
        'file': (io.BytesIO(b'not-a-pdf'), 'bad.pdf'),
    })
    assert response.status_code == 400
    with app.app_context():
        assert db.session.query(Procedure).count() == 0


def test_citizen_cannot_import_or_read_procedure_uploads(client, app, tmp_path, colab_rpc):
    from tests.test_auth import citizen
    app.config.update(LOCAL_DOCUMENTS_ENABLED=True, DATA_DIR=tmp_path)
    result = upload(client).json
    public = citizen(app)
    assert public.get('/api/procedures').json['procedures'] == []
    assert public.get(result['document']['file_url']).status_code == 403
    assert public.get(f"/api/procedures/{result['procedure']['id']}/documents").status_code == 403
    assert upload(public, 'DENIED').status_code == 403
