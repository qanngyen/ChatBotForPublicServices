"""Bảng lưu hội thoại. Chưa dùng ở MVP; bật khi làm bước lưu lịch sử rồi chạy migration."""
from datetime import datetime, timezone

from extensions import db


def _now():
    return datetime.now(timezone.utc)


class Conversation(db.Model):
    __tablename__ = "conversations"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), default="Cuộc trò chuyện mới")
    created_at = db.Column(db.DateTime, default=_now)
    messages = db.relationship("Message", backref="conversation", cascade="all, delete-orphan")


class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id"), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # "user" | "assistant"
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=_now)
