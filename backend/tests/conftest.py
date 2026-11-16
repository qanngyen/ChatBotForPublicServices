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
