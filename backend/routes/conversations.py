from flask import Blueprint, abort, g, jsonify, request
from sqlalchemy import exists, or_, select

from extensions import db
from models.conversation import Conversation, Message
from routes.pagination import pagination
from services.conversation_service import get_conversation, serialize_message, title_from_question

conversations_bp = Blueprint("conversations", __name__)


@conversations_bp.get("/conversations")
def list_conversations():
    limit, offset = pagination()
    query = request.args.get("q", "").strip()
    if len(query) > 200:
        abort(400, description="Search query must not exceed 200 characters")
    first_question = select(Message.content).where(Message.conversation_id == Conversation.id, Message.role == 'user').order_by(Message.id).limit(1).correlate(Conversation).scalar_subquery()
    statement = select(Conversation, first_question).where(Conversation.user_id == g.user.id)
    if query:
        pattern = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(or_(
            Conversation.title.ilike(pattern, escape="\\"),
            exists().where(Message.conversation_id == Conversation.id, Message.content.ilike(pattern, escape="\\")),
        ))
    conversations = db.session.execute(statement.order_by(Conversation.id.desc()).limit(limit).offset(offset))
    return jsonify(conversations=[{"id": c.id, "title": title_from_question(question) if question else c.title, "created_at": c.created_at.isoformat()} for c, question in conversations])


@conversations_bp.get("/conversations/<int:conversation_id>")
def detail(conversation_id):
    conversation = get_conversation(conversation_id)
    messages = list(db.session.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)))
    first = next((message for message in messages if message.role == 'user'), None)
    return jsonify(conversation={"id": conversation.id, "title": title_from_question(first.content) if first else conversation.title}, messages=[serialize_message(message) for message in messages])


@conversations_bp.delete("/conversations/<int:conversation_id>")
def delete(conversation_id):
    conversation = get_conversation(conversation_id)
    pending = db.session.scalar(select(exists().where(Message.conversation_id == conversation_id, Message.status == "pending")))
    if pending:
        abort(409, description="Không thể xóa hội thoại đang xử lý")
    db.session.delete(conversation)
    db.session.commit()
    return "", 204
