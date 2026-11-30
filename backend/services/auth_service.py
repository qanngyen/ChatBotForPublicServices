import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from flask import abort, current_app, g, request
from sqlalchemy import delete
from werkzeug.security import generate_password_hash

from extensions import db
from models.user import AuthSession, User


def now():
    return datetime.now(timezone.utc)


def aware(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def hash_password(password):
    return generate_password_hash(password, method=current_app.config['PASSWORD_HASH_METHOD'])


def create_user(username, password, full_name, role='citizen'):
    if role not in {'citizen', 'staff'}:
        raise ValueError('Vai trò không hợp lệ')
    user = User(username=username.strip().lower(), full_name=full_name, password_hash=hash_password(password), role=role)
    db.session.add(user)
    db.session.flush()
    return user


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def load_auth():
    g.user = None
    g.auth_session = None
    token = request.cookies.get(current_app.config['AUTH_COOKIE_NAME'], '')
    if not token or len(token) > 128:
        return
    session = db.session.get(AuthSession, token_digest(token))
    if session and (session.expires_at is None or aware(session.expires_at) > now()) and session.user.is_active:
        g.user = session.user
        g.auth_session = session


def require_staff():
    if not g.user or g.user.role != 'staff':
        abort(403, description='Chỉ nhân sự hành chính công được quản lý tài liệu và thủ tục')


def guard_request():
    if not request.path.startswith('/api/') or request.method == 'OPTIONS':
        return
    if request.path in {'/api/health', '/api/ready'}:
        return
    if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        origin = request.headers.get('Origin')
        allowed = {request.host_url.rstrip('/'), *current_app.config['AUTH_ALLOWED_ORIGINS']}
        if origin and origin not in allowed:
            abort(403, description='Nguồn gửi yêu cầu không được phép')
    if request.path in {'/api/auth/login', '/api/auth/register'}:
        return
    load_auth()
    if not g.user:
        abort(401, description='Vui lòng đăng nhập')
    if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        supplied = request.headers.get('X-CSRF-Token', '')
        if not secrets.compare_digest(supplied, g.auth_session.csrf_token):
            abort(403, description='CSRF token không hợp lệ; vui lòng tải lại trang')


def issue_session(user, response):
    token = secrets.token_urlsafe(32)
    hours = current_app.config['AUTH_SESSION_HOURS']
    record = AuthSession(token_hash=token_digest(token), user_id=user.id, csrf_token=secrets.token_hex(32), expires_at=now() + timedelta(hours=hours) if hours > 0 else None)
    old = request.cookies.get(current_app.config['AUTH_COOKIE_NAME'])
    if old:
        db.session.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest(old)))
    db.session.execute(delete(AuthSession).where(AuthSession.expires_at <= now()))
    db.session.add(record)
    db.session.commit()
    set_session_cookie(response, token, hours * 3600 if hours > 0 else 34560000)
    return record.csrf_token


def set_session_cookie(response, token, max_age):
    response.set_cookie(current_app.config['AUTH_COOKIE_NAME'], token, max_age=max_age, httponly=True,
        secure=current_app.config['AUTH_COOKIE_SECURE'], samesite='Lax', path='/')


def renew_permanent_cookie(response):
    session = getattr(g, 'auth_session', None)
    # Do not restore a cookie explicitly revoked or replaced by this response.
    if session and session.expires_at is None and not response.headers.getlist('Set-Cookie'):
        token = request.cookies.get(current_app.config['AUTH_COOKIE_NAME'])
        if token:
            set_session_cookie(response, token, 34560000)
    return response
