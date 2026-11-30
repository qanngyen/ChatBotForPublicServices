import os
from pathlib import Path

from dotenv import load_dotenv

from flask import Flask, jsonify
from flask_cors import CORS
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from extensions import db
from models.user import AuthSession, User
from routes.auth import auth_bp
from routes.knowledge import bp as knowledge_bp
from routes.manage import bp as manage_bp
from services.auth_service import guard_request, hash_password, renew_permanent_cookie


def create_app(config=None):
    load_dotenv(Path(__file__).with_name(".env"))
    app = Flask(__name__)
    frontend_origins = {
        os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"),
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    }
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///auth.sqlite3"),
        AUTH_COOKIE_NAME="cps_backend_session",
        AUTH_COOKIE_SECURE=os.getenv("AUTH_COOKIE_SECURE", "false").lower() == "true",
        AUTH_SESSION_HOURS=int(os.getenv("AUTH_SESSION_HOURS", "0")),
        AUTH_ALLOWED_ORIGINS=frontend_origins,
        PASSWORD_HASH_METHOD="scrypt",
        MAX_CONTENT_LENGTH=20 * 1024 * 1024,
        COLAB_URL=os.getenv("COLAB_URL", ""),
        COLAB_API_KEY=os.getenv("COLAB_API_KEY", ""),
    )
    if config is not None:
        app.config.update(config)

    db.init_app(app)
    with app.app_context():
        db.create_all()
        app.extensions["dummy_password_hash"] = hash_password("not-an-account-password")

    CORS(app, resources={r"/api/*": {"origins": list(app.config["AUTH_ALLOWED_ORIGINS"])}},
         supports_credentials=True)
    app.before_request(guard_request)
    app.after_request(renew_permanent_cookie)
    app.register_blueprint(auth_bp, url_prefix="/api")
    app.register_blueprint(knowledge_bp, url_prefix="/api")
    app.register_blueprint(manage_bp, url_prefix="/api")

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "answer_mode": "llm",
            "embedding_provider": "colab_http",
            "llm_configured": bool(app.config["COLAB_URL"] and app.config["COLAB_API_KEY"]),
        }

    @app.get("/api/ready")
    def ready():
        try:
            db.session.execute(select(User.id).limit(1))
            db.session.execute(select(AuthSession.token_hash).limit(1))
        except SQLAlchemyError:
            db.session.rollback()
            return jsonify(status="unavailable", database="unavailable_or_unmigrated"), 503
        return jsonify(status="ok", database="connected")

    @app.errorhandler(ValidationError)
    def validation_error(error):
        return jsonify(
            error="invalid_request",
            details=error.errors(include_url=False, include_context=False, include_input=False),
        ), 400

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.name, message=error.description), error.code

    @app.errorhandler(500)
    def server_error(_error):
        db.session.rollback()
        return jsonify(error="server_error", message="Không thể xử lý yêu cầu. Kiểm tra log backend."), 500

    return app
