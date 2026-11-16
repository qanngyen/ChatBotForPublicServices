from datetime import timedelta

from flask import Blueprint, abort, current_app, g, jsonify, request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from extensions import db
from models.user import AuthSession, User
from schemas.auth import LoginRequest, PasswordRequest, RegisterRequest
from services.auth_service import aware, create_user, hash_password, issue_session, now

auth_bp = Blueprint('auth', __name__)


def logged_in_response(user, status=200):
    response = jsonify(user=user.public())
    csrf = issue_session(user, response)
    response.set_data(current_app.json.dumps({'user': user.public(), 'csrf_token': csrf}))
    response.status_code = status
    return response


@auth_bp.post('/auth/login')
def login():
    payload = LoginRequest.model_validate(request.get_json(silent=True))
    user = db.session.scalar(select(User).where(User.username == payload.username))
    if user and user.locked_until and aware(user.locked_until) > now():
        abort(429, description='Tạm khóa đăng nhập do nhập sai nhiều lần. Thử lại sau vài phút.')
    # Also run a hash check for unknown names to reduce username timing differences.
    password_hash = user.password_hash if user else current_app.extensions['dummy_password_hash']
    valid = check_password_hash(password_hash, payload.password)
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
    return logged_in_response(user)


@auth_bp.post('/auth/register')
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


@auth_bp.get('/auth/me')
def me():
    return jsonify(user=g.user.public(), csrf_token=g.auth_session.csrf_token)


@auth_bp.post('/auth/logout')
def logout():
    db.session.delete(g.auth_session)
    db.session.commit()
    response = current_app.response_class(status=204)
    response.delete_cookie(current_app.config['AUTH_COOKIE_NAME'], path='/')
    return response


@auth_bp.post('/auth/password')
def password():
    payload = PasswordRequest.model_validate(request.get_json(silent=True))
    if not check_password_hash(g.user.password_hash, payload.current_password):
        abort(400, description='Mật khẩu hiện tại không đúng')
    g.user.password_hash = hash_password(payload.new_password)
    db.session.execute(delete(AuthSession).where(AuthSession.user_id == g.user.id))
    return logged_in_response(g.user)
