import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from config import Config
from extensions import db
from services.auth_service import create_user


@pytest.fixture
def app():
    class TestConfig(Config):
        TESTING = True
        GOOGLE_DRIVE_FOLDER_ID = ''
        LOCAL_DOCUMENTS_ENABLED = False
        SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
        LLM_MODEL = "test-local-model"
        LLM_API_KEY = ""
        LLM_BASE_URL = "http://model.test/v1"
        EMBEDDING_PROVIDER = "disabled"
        ANSWER_MODE = "extractive"
        PASSWORD_HASH_METHOD = 'scrypt:1024:8:1'

    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
        user = create_user('staff-test', 'test-password-123', 'Test staff', 'staff')
        db.session.commit()
        application.config['TEST_USER_ID'] = user.id
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    client = app.test_client()
    response = client.post('/api/auth/login', json={'username':'staff-test','password':'test-password-123'})
    assert response.status_code == 200
    client.environ_base['HTTP_X_CSRF_TOKEN'] = response.json['csrf_token']
    return client


@pytest.fixture
def colab_rpc(app, monkeypatch):
    """Real FastAPI endpoints with fake weights, connected by HTTP transport."""
    import asyncio
    import httpx
    from tests.test_colab_embeddings import PROFILE, profile_id, load_colab_module
    from ai import colab_embeddings, colab_extraction
    expected_profile_id = profile_id(PROFILE)

    class Encoder:
        profile = PROFILE
        profile_id = expected_profile_id
        def encode(self, texts):
            return [[1.0, 0.0, 0.0] for _ in texts]
    server = load_colab_module().create_app(Encoder(), 'test-api-key-not-a-real-secret')
    app.config.update(EMBEDDING_PROVIDER='colab_http', EMBEDDING_MODEL=PROFILE['model'],
        EMBEDDING_BASE_URL='https://colab.example/v1', EMBEDDING_API_KEY='test-api-key-not-a-real-secret',
        EMBEDDING_PROFILE_ID=profile_id(PROFILE), EMBEDDING_DIMENSIONS=3)
    async def forward(request):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server), base_url='https://colab.example') as remote:
            response = await remote.request(request.method, request.url.path, content=request.content, headers=dict(request.headers))
            return httpx.Response(response.status_code, content=response.content)
    real_client = httpx.Client
    factory = lambda: real_client(transport=httpx.MockTransport(lambda request: asyncio.run(forward(request))), headers={'Authorization': 'Bearer test-api-key-not-a-real-secret'})
    monkeypatch.setattr(colab_embeddings, 'new_client', factory)
    monkeypatch.setattr(colab_extraction, 'new_client', factory)
    return server
