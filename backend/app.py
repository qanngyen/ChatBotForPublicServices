"""Điểm khởi động của backend: tạo app Flask và đăng ký các route (blueprint)."""
from flask import Flask, jsonify
import logging
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from config import Config
from extensions import cors, db, migrate


def create_app(config_object=Config):
    app = Flask(__name__)
    app.logger.setLevel(logging.INFO)
    app.config.from_object(config_object)
    if app.config["ANSWER_MODE"] not in {"extractive", "llm"}:
        raise ValueError("ANSWER_MODE phải là extractive hoặc llm")
    if app.config["EMBEDDING_PROVIDER"] not in {"disabled", "sentence_transformers", "local_http", "colab_http"}:
        raise ValueError("EMBEDDING_PROVIDER không hợp lệ")
    if not 1 <= app.config['EMBEDDING_BATCH_SIZE'] <= 32 or app.config['EMBEDDING_TIMEOUT_SECONDS'] <= 0:
        raise ValueError('Embedding batch size phải từ 1–32 và timeout phải dương')
    if app.config['EMBEDDING_PROVIDER'] in {'sentence_transformers', 'local_http'} and 'vilegalbert' in app.config['EMBEDDING_MODEL'].lower():
        raise ValueError('ViLegalBERT chạy trên Colab: dùng EMBEDDING_PROVIDER=colab_http')
    if not 1 <= app.config["RETRIEVAL_TOP_K"] <= 20:
        raise ValueError("RETRIEVAL_TOP_K phải từ 1 đến 20")

    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["FRONTEND_ORIGIN"]}})
    from services.auth_service import guard_request, hash_password
    with app.app_context():
        app.extensions['dummy_password_hash'] = hash_password('not-an-account-password')
    app.before_request(guard_request)

    from routes.chat import chat_bp
    from routes.conversations import conversations_bp
    from routes.documents import documents_bp
    from routes.procedures import procedures_bp
    from routes.auth import auth_bp
    from routes.embeddings import embeddings_bp
    from routes.procedure_drafts import drafts_bp

    app.register_blueprint(chat_bp, url_prefix="/api")
    app.register_blueprint(conversations_bp, url_prefix="/api")
    app.register_blueprint(documents_bp, url_prefix="/api")
    app.register_blueprint(procedures_bp, url_prefix="/api")
    app.register_blueprint(auth_bp, url_prefix="/api")
    app.register_blueprint(embeddings_bp, url_prefix='/api')
    app.register_blueprint(drafts_bp, url_prefix='/api')

    import models.conversation  # noqa: F401 - đăng ký metadata migration
    import models.document  # noqa: F401
    import models.chunk  # noqa: F401
    import models.procedure  # noqa: F401
    import models.user  # noqa: F401
    import models.procedure_draft  # noqa: F401
    import models.procedure_upload  # noqa: F401

    @app.get("/api/health")
    def health():
        return {"status": "ok", "answer_mode": app.config["ANSWER_MODE"], "embedding_provider": app.config["EMBEDDING_PROVIDER"], "llm_configured": bool(app.config["LLM_MODEL"])}

    @app.errorhandler(ValidationError)
    def validation_error(error):
        return jsonify(error="invalid_request", details=error.errors(include_url=False, include_context=False, include_input=False)), 400

    @app.errorhandler(ValueError)
    def value_error(error):
        db.session.rollback()
        return jsonify(error="invalid_request", message=str(error)), 400

    from ai.embedding_contract import EmbeddingServiceError

    @app.errorhandler(EmbeddingServiceError)
    def embedding_error(error):
        db.session.rollback()
        return jsonify(error='embedding_service_error', message=str(error)), error.status_code

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.name, message=error.description), error.code

    @app.errorhandler(Exception)
    def server_error(error):
        db.session.rollback()
        app.logger.exception("Request failed")
        return jsonify(error="server_error", message="Không thể xử lý yêu cầu. Kiểm tra log backend."), 500

    @app.get("/api/ready")
    def ready():
        from sqlalchemy import text
        try:
            for table in ("documents", "chunks", "conversations", "messages", "procedures", "procedure_steps", "procedure_requirements", "procedure_chunks", "users", "auth_sessions", "procedure_drafts", "procedure_uploads"):
                db.session.execute(text(f"SELECT 1 FROM {table} LIMIT 1"))
        except SQLAlchemyError:
            db.session.rollback()
            return jsonify(status="unavailable", database="unavailable_or_unmigrated"), 503
        return jsonify(status="ok", database="connected")

    return app


# Flask CLI tự gọi create_app(), không tạo kết nối DB khi import module.
