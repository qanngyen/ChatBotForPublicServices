"""Authentication, request validation and session handling."""

import secrets

import click
from flask import abort, current_app, g, jsonify, request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from models import User, db
from services.auth import authenticate, change_password, create_user, find_session, issue_session, revoke_session

class LoginRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=64, pattern=r'^[a-zA-Z0-9_.-]+$')
    password: str = Field(min_length=1, max_length=128)

    @field_validator('username', mode='before')
    @classmethod
    def normalized(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class RegisterRequest(LoginRequest):
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=10, max_length=128)

    @field_validator('full_name')
    @classmethod
    def nonempty_name(cls, value):
        if not value.strip():
            raise ValueError('Cần nhập họ tên')
        return value.strip()


class PasswordRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


@click.option('--username', prompt='Tên đăng nhập')
@click.option('--full-name', prompt='Họ tên')
def create_staff(username, full_name):
    password = click.prompt('Mật khẩu', hide_input=True, confirmation_prompt=True)
    try:
        payload = RegisterRequest(username=username, full_name=full_name, password=password)
    except ValidationError as error:
        messages = [item['msg'] for item in error.errors(include_input=False)]
        raise click.ClickException(' '.join(messages)) from error

    try:
        create_user(payload.username, payload.password, payload.full_name, role='staff')
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise click.ClickException('Tên đăng nhập đã tồn tại.') from error
    click.echo(f'Đã tạo tài khoản nhân sự {payload.username}.')


def load_auth():
    g.auth_session = find_session(request.cookies.get(current_app.config['AUTH_COOKIE_NAME'], ''))
    g.user = g.auth_session.user if g.auth_session else None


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


def logged_in_response(user, status=200):
    hours = current_app.config['AUTH_SESSION_HOURS']
    old_token = request.cookies.get(current_app.config['AUTH_COOKIE_NAME'])
    token, csrf = issue_session(user, old_token, hours)
    response = jsonify(user=user.public(), csrf_token=csrf)
    set_session_cookie(response, token, hours * 3600 if hours > 0 else 34560000)
    response.status_code = status
    return response


def login():
    payload = LoginRequest.model_validate(request.get_json(silent=True))
    user = authenticate(payload.username, payload.password, current_app.extensions['dummy_password_hash'])
    return logged_in_response(user)


def register():
    # No client-supplied role; registration can only create citizens.
    payload = RegisterRequest.model_validate(request.get_json(silent=True))
    if db.session.scalar(select(User.id).where(User.username == payload.username)):
        abort(409, description='Tên đăng nhập đã tồn tại')
    try:
        user = create_user(payload.username, payload.password, payload.full_name)
        return logged_in_response(user, 201)
    except IntegrityError:
        db.session.rollback()
        abort(409, description='Tên đăng nhập đã tồn tại')


def me():
    return jsonify(user=g.user.public(), csrf_token=g.auth_session.csrf_token)


def logout():
    revoke_session(g.auth_session)
    response = current_app.response_class(status=204)
    response.delete_cookie(current_app.config['AUTH_COOKIE_NAME'], path='/')
    return response


def password():
    payload = PasswordRequest.model_validate(request.get_json(silent=True))
    change_password(g.user, payload.current_password, payload.new_password)
    return logged_in_response(g.user)
