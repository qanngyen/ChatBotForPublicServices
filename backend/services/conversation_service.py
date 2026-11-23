from datetime import datetime, timezone

from flask import abort, g
from sqlalchemy import select

from extensions import db
from models.conversation import Conversation, Message


def get_conversation(conversation_id):
    conversation = db.session.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != g.user.id:
        abort(404, description="Không tìm thấy hội thoại")
    return conversation


def serialize_message(message):
    return {"id": message.id, "role": message.role, "content": message.content, "sources": message.sources, "procedure_id": message.procedure_id, "answer_data": message.answer_data, "status": message.status, "created_at": message.created_at.isoformat()}


def title_from_question(question):
    return ' '.join(question.split())


def start_turn(payload):
    if payload.conversation_id:
        conversation = db.session.scalar(select(Conversation).where(Conversation.id == payload.conversation_id, Conversation.user_id == g.user.id).with_for_update())
        if conversation is None:
            abort(404, description="Không tìm thấy hội thoại")
        pending = db.session.scalar(select(Message).where(Message.conversation_id == conversation.id, Message.status == "pending"))
        if pending:
            # Recover turns left behind by a crashed backend after ten minutes.
            created = pending.created_at.replace(tzinfo=timezone.utc) if pending.created_at.tzinfo is None else pending.created_at
            if (datetime.now(timezone.utc) - created).total_seconds() < 600:
                abort(409, description="Hội thoại đang có câu trả lời được xử lý")
            pending.status = "interrupted"
    else:
        conversation = Conversation(title=title_from_question(payload.message)[:200], user_id=g.user.id)
        db.session.add(conversation)
        db.session.flush()
    history = list(db.session.scalars(select(Message).where(Message.conversation_id == conversation.id, Message.status == "completed").order_by(Message.id.desc()).limit(12)))
    history.reverse()
    user = Message(conversation_id=conversation.id, role="user", content=payload.message)
    assistant = Message(conversation_id=conversation.id, role="assistant", content="", status="pending")
    db.session.add_all([user, assistant])
    db.session.commit()
    return conversation.id, assistant.id, [{"role": message.role, "content": message.content, "procedure_id": message.procedure_id} for message in history]
