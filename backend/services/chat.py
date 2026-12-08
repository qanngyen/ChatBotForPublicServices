"""Recognize, answer and store chat turns."""

from models import Message, db
from services import commit
from services.rag.answer import answer_fields
from services.rag.intent import chat_intent
from services.rag.knowledge import FIELDS, active_procedures
from services.rag.remote import progress


def prepare_turn(payload, question, conversation, selected, as_of, jurisdiction):
    stage = "Hội thoại xác nhận" if payload.get("intent_action") else "Hội thoại đề xuất"
    progress(f"{stage} — Đọc danh mục thủ tục", 0, 3)
    catalog = active_procedures()
    progress(f"{stage} — Đã đọc {len(catalog)} thủ tục đang công bố", 1, 3)
    procedure, intent, confirmed = chat_intent(
        payload, question, conversation.messages, selected, catalog, as_of, jurisdiction)
    if confirmed:
        return answer_turn(conversation, question, procedure, intent, stage), True
    answer = proposal_text(intent, catalog)
    data = {"pending_intent": intent} if catalog else {}
    saved = save_turn(conversation, question, answer, [], None, data, stage)
    return ({**saved, "delta": answer},), False


def proposal_text(intent, catalog):
    if not catalog:
        return "Chưa có thủ tục trong danh mục để tra cứu."
    if "candidates" not in intent:
        return "Chọn các mục cần tra cứu, rồi xác nhận."
    if intent.get("clarification"):
        return intent["clarification"]
    if intent["candidates"]:
        return "Bạn muốn tra cứu thủ tục nào?"
    return "Chưa tìm được thủ tục phù hợp. Bạn có thể bổ sung tên thủ tục hoặc mô tả nhu cầu."


def save_turn(conversation, question, text, sources, procedure_id, answer_data, stage):
    assistant = Message(role="assistant", content=text, sources=sources,
                        procedure_id=procedure_id, answer_data=answer_data)
    conversation.messages.extend([Message(role="user", content=question), assistant])
    db.session.add(conversation)
    progress(f"{stage} — Đang lưu hội thoại", 2, 3)
    commit()
    progress(f"{stage} #{conversation.id} — Đã lưu hội thoại", 3, 3)
    return {"conversation_id": conversation.id, "message_id": assistant.id,
            "sources": sources, "answer_data": answer_data, "saved": True}


def answer_turn(conversation, question, procedure, intent, stage):
    fields = [
        (field, "Thời gian xử lý và các mốc thời gian quan trọng" if field == "processing_time" else FIELDS[field])
        for field in intent["fields"]
    ]
    progress(f"Tra cứu — Đang xử lý {len(fields)} trường cho thủ tục {procedure.code}", 0, len(fields))
    original_question = intent.get("question") or next(
        (message.content for message in reversed(conversation.messages) if message.role == "user"), "")
    answer_data = {"procedure": procedure.public(), "confirmed_intent": intent}
    sections, sources = [], []
    for event in answer_fields(procedure, original_question, intent["details"],
                               intent["as_of"], intent["jurisdiction"], fields):
        if "delta" in event:
            sections.append(event["delta"])
            sources = event["sources"]
        yield event
    yield save_turn(conversation, question, "".join(sections), sources, procedure.id, answer_data, stage)
