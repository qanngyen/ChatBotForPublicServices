"""Exercise the real configured DB through Flask; remove only our own test records."""
import json
import sys
import secrets
from pathlib import Path
from uuid import uuid4
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import create_app
from config import Config
from extensions import db
from models.user import AuthSession, User
from services.auth_service import create_user
from sqlalchemy import delete


class SmokeConfig(Config):
    ANSWER_MODE = 'extractive'
    EMBEDDING_PROVIDER = 'disabled'
    LOCAL_DOCUMENTS_ENABLED = True
    GOOGLE_DRIVE_FOLDER_ID = ''


def main():
    with TemporaryDirectory(prefix='cps-smoke-') as folder:
        class IsolatedConfig(SmokeConfig):
            DATA_DIR = Path(folder)
        run(IsolatedConfig)


def run(config):
    app = create_app(config)
    client = app.test_client()
    document_id = conversation_id = procedure_id = None
    token = 'SMOKE_' + uuid4().hex
    user_ids = []
    citizen_client = app.test_client()
    citizen_conversation_id = None
    try:
        assert client.get('/api/ready').status_code == 200, 'Database not migrated'
        password = secrets.token_urlsafe(24)
        with app.app_context():
            staff = create_user(token.lower(), password, 'Smoke staff', 'staff')
            citizen = create_user(token.lower() + '_citizen', password, 'Smoke citizen', 'citizen')
            user_ids = [staff.id, citizen.id]
            db.session.commit()
        for actor, username in [(client, token.lower()), (citizen_client, token.lower() + '_citizen')]:
            login = actor.post('/api/auth/login', json={'username':username, 'password':password})
            assert login.status_code == 200, 'Login failed'
            actor.environ_base['HTTP_X_CSRF_TOKEN'] = login.json['csrf_token']
        assert citizen_client.get('/api/documents').status_code == 403, 'Citizen received staff access'
        response = client.post('/api/documents', json={'title': token, 'content': token + '\nDữ liệu kiểm thử kỹ thuật, không phải quy định dịch vụ công.'})
        assert response.status_code == 201, 'Ingestion failed'
        document_id = response.json['document']['id']
        source_url = response.json['document']['file_url']
        assert citizen_client.get(source_url).status_code == 403, 'Unpublished source was exposed'
        response = client.post('/api/procedures', json={'code':token, 'name':token, 'documents':[{'document_id':document_id}], 'steps':[{'step_number':1, 'name':'Bước mô phỏng', 'source_document_id':document_id}], 'requirements':[{'name':'Giấy tờ mô phỏng', 'source_document_id':document_id}]})
        assert response.status_code == 201, 'Procedure creation failed'
        procedure_id = response.json['procedure']['id']
        assert citizen_client.get(source_url).status_code == 200, 'Local source download failed'
        response = client.post('/api/search', json={'message': token})
        assert any(source['document_id'] == document_id for source in response.json['sources']), 'Retrieval failed'
        response = client.post('/api/chat', json={'message': token})
        body = response.get_data(as_text=True)
        events = [json.loads(line[6:]) for line in body.splitlines() if line.startswith('data: ') and line != 'data: [DONE]']
        conversation_id = events[0]['conversation_id']
        assert citizen_client.get(f'/api/conversations/{conversation_id}').status_code == 404, 'Cross-user history leak'
        assert body.endswith('data: [DONE]\n\n'), 'Chat did not complete'
        saved = client.get(f'/api/conversations/{conversation_id}').json['messages'][-1]
        assert saved['status'] == 'completed' and saved['sources'], 'Persistence failed'
        assert source_url in saved['content'] and saved['answer_data']['steps'] and saved['answer_data']['requirements'], 'Structured citations failed'
        assert client.patch(f'/api/documents/{document_id}', json={'status': 'archived'}).status_code == 200
        assert not any(source['document_id'] == document_id for source in client.post('/api/search', json={'message': token}).json['sources']), 'Archived document still retrieved'
        citizen_response = citizen_client.post('/api/chat', json={'message':token})
        citizen_response.get_data()
        citizen_conversation_id = citizen_client.get('/api/conversations').json['conversations'][0]['id']
        assert client.get(f'/api/conversations/{citizen_conversation_id}').status_code == 404
        print('PASS: login, citizen/staff permissions, private history, procedure resolution, local source citations, archive.')
    finally:
        if conversation_id:
            assert client.delete(f'/api/conversations/{conversation_id}').status_code == 204
        if citizen_conversation_id:
            assert citizen_client.delete(f'/api/conversations/{citizen_conversation_id}').status_code == 204
        if procedure_id:
            assert client.delete(f'/api/procedures/{procedure_id}').status_code == 204
        if document_id:
            assert client.delete(f'/api/documents/{document_id}').status_code == 204
        if user_ids:
            with app.app_context():
                db.session.execute(delete(AuthSession).where(AuthSession.user_id.in_(user_ids)))
                db.session.execute(delete(User).where(User.id.in_(user_ids)))
                db.session.commit()
        print('Smoke-test records cleaned up.')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main()
