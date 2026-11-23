from datetime import timedelta

import pytest
from sqlalchemy import select
from werkzeug.security import check_password_hash

from extensions import db
from models.user import AuthSession, User
from services.auth_service import now, token_digest


def citizen(app, username='citizen-test'):
    client = app.test_client()
    response = client.post('/api/auth/register', json={'username':username, 'password':'citizen-password-123', 'full_name':'Người dân kiểm thử'})
    assert response.status_code == 201
    client.environ_base['HTTP_X_CSRF_TOKEN'] = response.json['csrf_token']
    return client


@pytest.mark.parametrize('path', ['/api/chat', '/api/conversations', '/api/documents', '/api/procedures', '/api/auth/me'])
def test_anonymous_cannot_access_private_api(app, path):
    response = app.test_client().open(path, method='POST' if path == '/api/chat' else 'GET')
    assert response.status_code == 401


def test_registration_cannot_grant_staff_and_password_is_hashed(app):
    client = app.test_client()
    payload = {'username':'new-citizen', 'full_name':'Citizen', 'password':'long password 123'}
    assert client.post('/api/auth/register', json={**payload,'role':'staff'}).status_code == 400
    response = client.post('/api/auth/register', json=payload)
    assert response.status_code == 201 and response.json['user']['role'] == 'citizen'
    assert 'password_hash' not in response.json['user']
    with app.app_context():
        user = db.session.scalar(select(User).where(User.username == 'new-citizen'))
        assert user.password_hash != payload['password'] and check_password_hash(user.password_hash, payload['password'])
    assert client.post('/api/auth/register', json=payload).status_code == 409


@pytest.mark.parametrize('method,path', [
    ('GET','/api/documents'), ('POST','/api/documents'),
    ('GET','/api/documents/unknown/chunks'), ('DELETE','/api/documents/unknown'),
    ('PATCH','/api/documents/unknown'), ('POST','/api/documents/unknown/reindex'),
    ('POST','/api/procedures'), ('PUT','/api/procedures/unknown'),
    ('DELETE','/api/procedures/unknown'), ('GET','/api/procedures/unknown'),
])
def test_citizen_cannot_manage_even_by_calling_api_directly(app, method, path):
    client = citizen(app)
    assert client.open(path, method=method, json={}).status_code == 403


def test_conversation_isolation_includes_staff(app, client):
    first = citizen(app, 'first-citizen')
    second = citizen(app, 'second-citizen')
    response = first.post('/api/chat', json={'message':'Câu hỏi riêng'})
    response.get_data()
    conversation_id = first.get('/api/conversations').json['conversations'][0]['id']
    assert first.get(f'/api/conversations/{conversation_id}').status_code == 200
    for other in [second, client]:
        assert other.get('/api/conversations').json['conversations'] == []
        assert other.get(f'/api/conversations/{conversation_id}').status_code == 404
        assert other.delete(f'/api/conversations/{conversation_id}').status_code == 404
        assert other.post('/api/chat', json={'message':'try other conversation','conversation_id':conversation_id}).status_code == 404


def test_cookie_flags_csrf_and_logout_revoke_token(app):
    client = app.test_client()
    response = client.post('/api/auth/login', json={'username':'staff-test','password':'test-password-123'})
    cookie = response.headers['Set-Cookie']
    assert 'HttpOnly' in cookie and 'SameSite=Lax' in cookie
    token = client.get_cookie('cps_session').value
    assert client.post('/api/chat', json={'message':'test'}).status_code == 403
    assert client.post('/api/chat', json={'message':'test'}, headers={'X-CSRF-Token':'wrong'}).status_code == 403
    headers = {'X-CSRF-Token':response.json['csrf_token']}
    assert client.post('/api/auth/logout', headers=headers).status_code == 204
    client.set_cookie('cps_session', token)
    assert client.get('/api/auth/me').status_code == 401


def test_cross_origin_login_is_rejected(app):
    response = app.test_client().post('/api/auth/login', json={'username':'staff-test','password':'test-password-123'}, headers={'Origin':'https://untrusted.example'})
    assert response.status_code == 403


def test_expired_or_disabled_session_cannot_access_api(app, client):
    token = client.get_cookie('cps_session').value
    with app.app_context():
        record = db.session.get(AuthSession, token_digest(token))
        record.expires_at = now() - timedelta(seconds=1)
        db.session.commit()
    assert client.get('/api/auth/me').status_code == 401
    response = client.post('/api/auth/login', json={'username':'staff-test','password':'test-password-123'})
    assert response.status_code == 200
    with app.app_context():
        user = db.session.get(User, app.config['TEST_USER_ID'])
        user.is_active = False
        db.session.commit()
    assert client.get('/api/auth/me').status_code == 401


def test_password_change_revokes_other_sessions(app, client):
    other = app.test_client()
    assert other.post('/api/auth/login', json={'username':'staff-test','password':'test-password-123'}).status_code == 200
    response = client.post('/api/auth/password', json={'current_password':'test-password-123','new_password':'new-password-456'})
    assert response.status_code == 200
    assert client.get('/api/auth/me').status_code == 200
    assert other.get('/api/auth/me').status_code == 401
    assert other.post('/api/auth/login', json={'username':'staff-test','password':'test-password-123'}).status_code == 401
    assert other.post('/api/auth/login', json={'username':'staff-test','password':'new-password-456'}).status_code == 200


def test_repeated_wrong_password_temporarily_locks_login(app):
    client = app.test_client()
    for _ in range(5):
        assert client.post('/api/auth/login', json={'username':'staff-test','password':'wrong'}).status_code == 401
    assert client.post('/api/auth/login', json={'username':'staff-test','password':'test-password-123'}).status_code == 429


def test_citizen_catalog_only_contains_active_procedures(app, client):
    from models.procedure import Procedure
    with app.app_context():
        db.session.add_all([Procedure(code='ACTIVE', name='Active'), Procedure(code='ARCHIVED', name='Archived', status='archived')])
        db.session.commit()
    public_client = citizen(app)
    result = public_client.get('/api/procedures').json
    assert result['total'] == 1 and result['procedures'][0]['code'] == 'ACTIVE'
    assert public_client.get('/api/documents/facets').status_code == 200
