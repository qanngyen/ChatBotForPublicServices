"""Account and session operations used by the authentication controller."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import delete, select
from werkzeug.exceptions import abort
from werkzeug.security import check_password_hash, generate_password_hash

from models import AuthSession, User, db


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


def find_session(token):
    if not token or len(token) > 128:
        return None
    session = db.session.get(AuthSession, token_digest(token))
    if session and (session.expires_at is None or aware(session.expires_at) > now()) and session.user.is_active:
        return session
    return None


def authenticate(username, password, dummy_hash):
    user = db.session.scalar(select(User).where(User.username == username))
    if user and user.locked_until and aware(user.locked_until) > now():
        abort(429, description='Tạm khóa đăng nhập do nhập sai nhiều lần. Thử lại sau vài phút.')
    # Also run a hash check for unknown names to reduce username timing differences.
    password_hash = user.password_hash if user else dummy_hash
    valid = check_password_hash(password_hash, password)
    if not user or not valid or not user.is_active:
        if user:
            user.failed_logins += 1
            if user.failed_logins >= 5:
                user.locked_until = now() + timedelta(minutes=5)
                user.failed_logins = 0
            db.session.commit()
        abort(401, description='Tên đăng nhập hoặc mật khẩu không đúng')
    user.failed_logins = 0
    user.locked_until = None
    return user


def issue_session(user, old_token, hours):
    token = secrets.token_urlsafe(32)
    record = AuthSession(
        token_hash=token_digest(token),
        user_id=user.id,
        csrf_token=secrets.token_hex(32),
        expires_at=now() + timedelta(hours=hours) if hours > 0 else None,
    )
    if old_token:
        db.session.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest(old_token)))
    db.session.execute(delete(AuthSession).where(AuthSession.expires_at <= now()))
    db.session.add(record)
    db.session.commit()
    return token, record.csrf_token


def revoke_session(session):
    db.session.delete(session)
    db.session.commit()


def change_password(user, current_password, new_password):
    if not check_password_hash(user.password_hash, current_password):
        abort(400, description='Mật khẩu hiện tại không đúng')
    user.password_hash = hash_password(new_password)
    db.session.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
