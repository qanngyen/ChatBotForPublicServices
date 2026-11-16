"""Persistent conversation turns, source snapshots and generation status."""
from datetime import datetime, timezone

from extensions import db


def _now():
    return datetime.now(timezone.utc)


class Conversation(db.Model):
    __tablename__ = "conversations"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), default="Cuộc trò chuyện mới")
    user_id = db.Column(db.String(36), db.ForeignKey('users.id', name='fk_conversation_user'), nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=_now)
    messages = db.relationship("Message", backref="conversation", cascade="all, delete-orphan")


class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id"), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # "user" | "assistant"
    content = db.Column(db.Text, nullable=False)
    sources = db.Column(db.JSON, nullable=False, default=list)
    procedure_id = db.Column(db.String(36), db.ForeignKey("procedures.id", ondelete="SET NULL", name="fk_message_procedure"))
    answer_data = db.Column(db.JSON, nullable=False, default=dict, server_default="{}")
    status = db.Column(db.String(20), nullable=False, default="completed")
    created_at = db.Column(db.DateTime, default=_now)
