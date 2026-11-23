"""End-to-end test with real Colab embeddings and real configured PostgreSQL.

Only synthetic technical text is sent; test records are deleted in finally.
"""
import json
import argparse
import math
from pathlib import Path
import secrets
import sys
from uuid import uuid4
from urllib.parse import urlparse

import httpx

from sqlalchemy import delete, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import create_app
from ai import colab_embeddings, embeddings
from config import Config
from extensions import db
from models.chunk import Chunk
from models.conversation import Conversation
from models.document import Document
from models.procedure import Procedure
from models.user import AuthSession, User
from services.auth_service import create_user


class SmokeConfig(Config):
    ANSWER_MODE = 'extractive'


class HttpResponse:
    def __init__(self, response):
        self.response = response
        self.status_code = response.status_code

    @property
    def json(self):
        return self.response.json()

    def get_data(self, as_text=False):
        return self.response.text if as_text else self.response.content


class HttpClient:
    def __init__(self, base_url):
        parsed = urlparse(base_url)
        if parsed.scheme not in {'http', 'https'} or parsed.hostname not in {'127.0.0.1', 'localhost', '::1'} or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in {'', '/'}:
            raise ValueError('HTTP smoke test supports a local loopback base URL only')
        self.client = httpx.Client(base_url=base_url, timeout=180, headers={'Origin':base_url.rstrip('/')})
        self.environ_base = {}

    def request(self, method, path, **kwargs):
        token = self.environ_base.get('HTTP_X_CSRF_TOKEN')
        headers = {'X-CSRF-Token':token} if token else {}
        return HttpResponse(self.client.request(method, path, headers=headers, **kwargs))

    def get(self, path, **kwargs):
        return self.request('GET', path, **kwargs)

    def post(self, path, **kwargs):
        return self.request('POST', path, **kwargs)

    def patch(self, path, **kwargs):
        return self.request('PATCH', path, **kwargs)

    def put(self, path, **kwargs):
        return self.request('PUT', path, **kwargs)

    def delete(self, path, **kwargs):
        return self.request('DELETE', path, **kwargs)


def events(response):
    body = response.get_data(as_text=True)
    parsed = [json.loads(line[6:]) for line in body.splitlines() if line.startswith('data: ') and line != 'data: [DONE]']
    assert body.endswith('data: [DONE]\n\n'), 'Chat failed: ' + next((event['error'] for event in parsed if 'error' in event), 'incomplete stream')
    return parsed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', help='Also exercise the live HTTP server, for example http://127.0.0.1:5000')
    args = parser.parse_args()
    app = create_app(SmokeConfig)
    client = HttpClient(args.base_url) if args.base_url else app.test_client()
    user_id = document_id = procedure_id = conversation_id = None
    tag = uuid4().hex
    try:
        assert app.config['EMBEDDING_PROVIDER'] == 'colab_http', 'Configure backend/.env.colab first'
        assert app.config['LOCAL_DOCUMENTS_ENABLED'], 'Run this smoke test with local document storage enabled'
        assert client.get('/api/ready').status_code == 200, 'Database is not ready'
        health = client.get('/api/health').json
        assert health['embedding_provider'] == 'colab_http' and health['answer_mode'] == 'extractive', 'Restart the HTTP backend with the current Colab configuration'
        with app.app_context():
            profile = colab_embeddings.check_connection()
            password = secrets.token_urlsafe(24)
            user = create_user('colab_test_' + tag, password, 'Technical test only', 'staff')
            user_id = user.id
            db.session.commit()
        login = client.post('/api/auth/login', json={'username':'colab_test_' + tag, 'password':password})
        assert login.status_code == 200
        client.environ_base['HTTP_X_CSRF_TOKEN'] = login.json['csrf_token']
        doc = client.post('/api/documents', json={
            'title':'KIỂM THỬ KỸ THUẬT ' + tag,
            'content':'DỮ LIỆU MÔ PHỎNG, KHÔNG PHẢI QUY ĐỊNH HÀNH CHÍNH.\nTrình tự thực hiện\nBước 1: Kiểm tra biểu mẫu thử nghiệm.\nThành phần hồ sơ\n- GIAY_TO_MO_PHONG, 01 bản chính, dùng để kiểm tra hệ thống RAG.',
        })
        assert doc.status_code == 201, 'Real embedding ingestion failed: ' + str(doc.json.get('message', doc.status_code))
        document_id = doc.json['document']['id']
        source_url = doc.json['document']['file_url']
        assert source_url and client.get(source_url).status_code == 200, 'Local source download failed'
        with app.app_context():
            chunks = list(db.session.scalars(select(Chunk).where(Chunk.document_id == document_id)))
            assert chunks and all(chunk.embedding_model == embeddings.model_key() for chunk in chunks)
            assert all(len(chunk.embedding) == profile['dimensions'] for chunk in chunks)
            assert all(abs(math.hypot(*chunk.embedding) - 1) < 1e-5 for chunk in chunks)
            print('PASS real Colab ingestion/vector storage:', len(chunks), 'chunks,', profile['dimensions'], 'dimensions')
        code = 'TEST-' + tag
        procedure = client.post('/api/procedures', json={
            'code':code, 'name':'Thủ tục mô phỏng ' + tag,
            'status': 'archived', 'documents': [{'document_id': document_id}],
        })
        assert procedure.status_code == 201
        procedure_id = procedure.json['procedure']['id']
        draft_response = client.post(f'/api/procedures/{procedure_id}/extract', json={'document_id': document_id})
        assert draft_response.status_code == 201, str(draft_response.json)
        draft = draft_response.json['draft']
        assert draft['method'] == 'vilegalbert_embeddings_structure_v1' and draft['status'] == 'pending'
        assert draft['proposal']['steps'] and draft['proposal']['requirements'], 'Structured proposal missing'
        assert not client.post('/api/search', json={'message': code}).json['sources'], 'Unapproved draft was published'
        proposal = draft['proposal']
        proposal['status'] = 'active'
        for item in proposal['requirements']:
            item['is_required'] = True
        assert client.put(f"/api/procedure-drafts/{draft['id']}", json=proposal).status_code == 200
        assert client.post(f"/api/procedure-drafts/{draft['id']}/approve", json=proposal).status_code == 200
        print('PASS real ViLegalBERT extraction -> editable draft -> explicit approval')
        first = events(client.post('/api/chat', json={'message':'Hướng dẫn thủ tục ' + code}))
        conversation_id = first[0]['conversation_id']
        assert next(event['procedure']['id'] for event in first if event.get('procedure')) == procedure_id
        sources = next(event['sources'] for event in first if event.get('sources'))
        assert all(source['document_id'] == document_id for source in sources)
        body = ''.join(event.get('delta','') for event in first)
        assert 'Các bước thực hiện' in body and 'Hồ sơ cần chuẩn bị' in body and source_url in body
        print('PASS procedure -> real semantic retrieval -> structured answer -> local source citations')
        followup = events(client.post('/api/chat', json={'message':'Hồ sơ cần chuẩn bị gồm những gì?', 'conversation_id':conversation_id}))
        assert next(event['procedure']['id'] for event in followup if event.get('procedure')) == procedure_id
        saved = client.get(f'/api/conversations/{conversation_id}').json['messages']
        assert len(saved) == 4 and saved[-1]['procedure_id'] == procedure_id and saved[-1]['status'] == 'completed'
        print('PASS follow-up context and private saved history')
        assert client.patch(f'/api/documents/{document_id}', json={'status':'archived'}).status_code == 200
        assert not client.post('/api/search', json={'message':code}).json['sources']
        print('PASS archived source excluded')
    finally:
        # Clean by the unique test identity, also if an HTTP response was lost or
        # a stream failed before returning its conversation ID.
        with app.app_context():
            db.session.rollback()
            if user_id:
                for conversation in db.session.scalars(select(Conversation).where(Conversation.user_id == user_id)):
                    db.session.delete(conversation)
                db.session.flush()
            procedure = db.session.scalar(select(Procedure).where(Procedure.code == 'TEST-' + tag))
            if procedure:
                procedure.steps.clear()
                procedure.requirements.clear()
                db.session.flush()
                db.session.delete(procedure)
                db.session.flush()
            document = db.session.scalar(select(Document).where(Document.title == 'KIỂM THỬ KỸ THUẬT ' + tag))
            if document:
                source_path = document.local_path
                db.session.delete(document)
                db.session.flush()
                source_path.unlink(missing_ok=True)
            if user_id:
                db.session.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
                db.session.execute(delete(User).where(User.id == user_id))
            db.session.commit()
        print('Temporary test account/documents/procedure/conversation cleaned up.')
        if isinstance(client, HttpClient):
            client.client.close()


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main()
