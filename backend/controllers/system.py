from flask import current_app, jsonify
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from models import AuthSession, User, db


def health():
    return {
        "status": "ok",
        "answer_mode": "llm",
        "embedding_provider": "colab_http",
        "llm_configured": bool(current_app.config["COLAB_URL"] and current_app.config["COLAB_API_KEY"]),
    }


def ready():
    try:
        db.session.execute(select(User.id).limit(1))
        db.session.execute(select(AuthSession.token_hash).limit(1))
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(status="unavailable", database="unavailable_or_unmigrated"), 503
    return jsonify(status="ok", database="connected")
