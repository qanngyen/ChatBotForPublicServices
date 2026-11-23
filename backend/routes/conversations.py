from flask import Blueprint, abort, g, jsonify
from sqlalchemy import exists, select

from extensions import db
from models.conversation import Conversation, Message
from routes.pagination import pagination
from services.conversation_service import get_conversation, serialize_message

conversations_bp = Blueprint("conversations", __name__)


@conversations_bp.get("/conversations")
def list_conversations():
    limit, offset = pagination()
    conversations = db.session.scalars(select(Conversation).where(Conversation.user_id == g.user.id).order_by(Conversation.id.desc()).limit(limit).offset(offset))
    return jsonify(conversations=[{"id": c.id, "title": c.title, "created_at": c.created_at.isoformat()} for c in conversations])


@conversations_bp.get("/conversations/<int:conversation_id>")
def detail(conversation_id):
    conversation = get_conversation(conversation_id)
    messages = db.session.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id))
    return jsonify(conversation={"id": conversation.id, "title": conversation.title}, messages=[serialize_message(message) for message in messages])


@conversations_bp.delete("/conversations/<int:conversation_id>")
def delete(conversation_id):
    conversation = get_conversation(conversation_id)
    pending = db.session.scalar(select(exists().where(Message.conversation_id == conversation_id, Message.status == "pending")))
    if pending:
        abort(409, description="Không thể xóa hội thoại đang xử lý")
    db.session.delete(conversation)
    db.session.commit()
    return "", 204
