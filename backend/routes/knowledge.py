import json
import re
from datetime import date, datetime, timedelta, timezone
from io import BytesIO

from flask import Blueprint, Response, abort, g, jsonify, request, send_file
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from extensions import db
from ingestion.layout import LAYOUT_KEY, chunk_location
from models.knowledge import Chunk, Conversation, Document, Message, Procedure
from rag.extraction import FIELDS
from rag.intent import chat_intent
from rag.pipeline import active_procedures, answer_fields
from rag.remote import progress
from rag.retrieval import evidence, visible_rows
from services.auth_service import require_staff

bp = Blueprint("knowledge", __name__)


def body():
    payload = request.get_json()
    if not isinstance(payload, dict):
        abort(400, description="Yêu cầu phải là một đối tượng JSON.")
    return payload


def page(rows):
    offset = max(0, request.args.get("offset", 0, type=int))
    limit = min(100, max(1, request.args.get("limit", 50, type=int)))
    return rows[offset:offset+limit]


def commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, description="Dữ liệu trùng hoặc đã thay đổi. Vui lòng tải lại.")


def require_document_access(doc):
    pending = doc.metadata_fields.get("pending_upload") and LAYOUT_KEY not in doc.metadata_fields
    if doc.metadata_fields["status"] != "active" or pending:
        require_staff()


@bp.get("/documents/<document_id>/file")
def document_file(document_id):
    doc = db.get_or_404(Document, document_id)
    require_document_access(doc)
    is_pdf = doc.filename.lower().endswith(".pdf") and doc.file.startswith(b"%PDF-")
    response = send_file(BytesIO(doc.file), download_name=doc.filename, as_attachment=not is_pdf,
                         mimetype="application/pdf" if is_pdf else "application/octet-stream")
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.get("/sources/<chunk_id>/preview")
def source_preview(chunk_id):
    chunk = db.get_or_404(Chunk, chunk_id)
    doc = db.get_or_404(Document, chunk.document_id)
    require_document_access(doc)
    span, _ = chunk_location(doc, chunk.position)
    text = doc.text
    offset = span.get("start")
    if not isinstance(offset, int) or not text.startswith(chunk.content, offset):
        offset = text.find(chunk.content)
    if offset < 0:
        return jsonify(before="", highlight=chunk.content, after="")
    end = offset + len(chunk.content)
    size = 650
    before = text[max(0, offset - size):offset]
    after = text[end:end + size]
    return jsonify(before=("… " if offset > size else "") + before,
                   highlight=chunk.content, after=after + (" …" if end + size < len(text) else ""))


@bp.get("/procedures")
def procedures():
    rows = db.session.scalars(select(Procedure).where(Procedure.fields["status"].as_string() == "active")
                             .order_by(Procedure.name, Procedure.id)).all()
    return jsonify(procedures=[p.public() for p in page(rows)], total=len(rows))


@bp.get("/procedures/<procedure_id>/summary")
def summary(procedure_id):
    procedure = db.get_or_404(Procedure, procedure_id)
    if procedure.fields["status"] != "active":
        require_staff()
    detail = procedure.public()
    refs = detail.get("field_sources") or {}
    ids = list(dict.fromkeys(ref["chunk_id"] for group in refs.values() for ref in group))
    chunks = [db.session.get(Chunk, chunk_id) for chunk_id in ids]
    sources = evidence([chunk for chunk in chunks if chunk and
                        db.session.get(Document, chunk.document_id).metadata_fields["status"] == "active"])
    citations = {source["chunk_id"]: source["citation"] for source in sources}

    def facts(field):
        return [{"text": ref["quote"], "citation": citations[ref["chunk_id"]]}
                for ref in refs.get(field, []) if ref.get("quote") and ref["chunk_id"] in citations]

    def field_fact(field):
        proven = facts(field)
        value = detail.get(field)
        if not value:
            return proven[0] if proven else None
        numbers = list(dict.fromkeys(citations[ref["chunk_id"]]
                                     for ref in refs.get(field, []) if ref["chunk_id"] in citations))
        return {"text": value, "citation": numbers[0] if numbers else None, "citations": numbers}

    rows = detail.get("process_steps") or []
    if not rows and detail.get("process_description"):
        rows = [{"action": re.sub(r"^(?:bước\s+)?\d+[.):\s-]+", "", line.strip(), flags=re.I)}
                for line in detail["process_description"].splitlines() if line.strip()]
    if not rows:
        rows = detail.get("steps", [])
    process_refs = list(dict.fromkeys(citations[ref["chunk_id"]] for ref in refs.get("process_description", [])
                                     if ref["chunk_id"] in citations))
    common_citation = process_refs[0] if len(process_refs) == 1 else None
    steps = [{"number": i, "name": row.get("action") or row.get("name"), "description": row.get("description"),
              "responsible_agency": row.get("responsible_agency"), "processing_time": None,
              "citation": citations.get(row.get("source_chunk_id"), common_citation)}
             for i, row in enumerate(rows, 1) if row.get("action") or row.get("name")]
    timing = field_fact("processing_time")
    if not timing:
        legacy = [(row, row.get("duration") or row.get("processing_time"))
                  for row in [*(detail.get("process_steps") or []), *detail.get("steps", [])]]
        lines = dict.fromkeys(f"Bước {row.get('step_number', index)} · {duration}"
                              for index, (row, duration) in enumerate(legacy, 1) if duration)
        if lines:
            numbers = list(dict.fromkeys(citations[row["source_chunk_id"]] for row, duration in legacy
                                         if duration and row.get("source_chunk_id") in citations))
            timing = {"text": "\n".join(lines), "citation": numbers[0] if numbers else None, "citations": numbers}
    today = datetime.now(timezone(timedelta(hours=7))).date().isoformat()
    conditions = field_fact("prerequisites")
    return jsonify(summary={"procedure": detail, "as_of": today, "explanation": field_fact("description"),
                            "conditions": [conditions] if detail.get("prerequisites") else facts("prerequisites"),
                            "fee": field_fact("fee"),
                            "processing_time": timing,
                            "steps": steps, "sources": sources})


def owned_conversation(conversation_id, *, lock=False):
    query = select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == g.user.id)
    conversation = db.session.scalar(query.with_for_update() if lock else query)
    if conversation is None:
        abort(404, description="Không tìm thấy hội thoại.")
    return conversation


@bp.get("/conversations")
def conversations():
    query = select(Conversation).where(Conversation.user_id == g.user.id).order_by(Conversation.id.desc())
    term = request.args.get("q", "").strip()
    if term:
        query = query.where(or_(Conversation.title.icontains(term, autoescape=True),
                                Conversation.messages.any(Message.content.icontains(term, autoescape=True))))
    rows = db.session.scalars(query).all()
    return jsonify(conversations=[conversation.public() for conversation in page(rows)])


@bp.route("/conversations/<int:conversation_id>", methods=["GET", "DELETE"])
def conversation_detail(conversation_id):
    conversation = owned_conversation(conversation_id)
    if request.method == "GET":
        return jsonify(conversation=conversation.public(), messages=[m.public() for m in conversation.messages])
    db.session.delete(conversation)
    commit()
    return "", 204


@bp.post("/chat")
def chat():
    payload = body()
    question = payload.get("message")
    if not isinstance(question, str) or not question.strip() or len(question) > 4000:
        abort(400, description="Câu hỏi phải có từ 1 đến 4.000 ký tự.")
    question = question.strip()
    selected = None
    if payload.get("procedure_id") is not None:
        if not isinstance(payload["procedure_id"], str):
            abort(400)
        selected = db.get_or_404(Procedure, payload["procedure_id"])
        if selected.fields["status"] != "active":
            abort(404)
    cid = payload.get("conversation_id")
    if cid is not None and (type(cid) is not int or not 0 < cid < 2**31):
        abort(400, description="ID hội thoại không hợp lệ.")
    conversation = (owned_conversation(cid, lock=True) if cid is not None
                    else Conversation(user_id=g.user.id, title=question[:100]))
    as_of, jurisdiction = payload.get("as_of"), payload.get("jurisdiction")
    if as_of is not None:
        try:
            as_of = date.fromisoformat(as_of).isoformat()
        except (TypeError, ValueError):
            abort(400, description="Ngày tra cứu không hợp lệ.")
    if jurisdiction is not None and (not isinstance(jurisdiction, str) or len(jurisdiction) > 200):
        abort(400, description="Địa bàn tra cứu không hợp lệ.")
    stage = "Hội thoại xác nhận" if payload.get("intent_action") else "Hội thoại đề xuất"
    progress(f"{stage} — Đọc danh mục thủ tục", 0, 3)
    catalog = active_procedures()
    progress(f"{stage} — Đã đọc {len(catalog)} thủ tục đang công bố", 1, 3)
    procedure, intent, confirmed = chat_intent(
        payload, question, conversation.messages, selected, catalog, as_of, jurisdiction)
    if confirmed:
        fields = [(field, FIELDS[field]) for field in intent["fields"]]
        progress(f"Tra cứu — Đang xử lý {len(fields)} trường cho thủ tục {procedure.code}", 0, len(fields))
        original_question = intent.get("question") or next(
            (message.content for message in reversed(conversation.messages) if message.role == "user"), "")
        text, sources = answer_fields(procedure, original_question, intent["details"],
                                      intent["as_of"], intent["jurisdiction"], fields)
        procedure_id = procedure.id
        answer_data = {"procedure": procedure.public(), "confirmed_intent": intent}
    else:
        if not catalog:
            text = "Chưa có thủ tục trong danh mục để tra cứu."
        elif "candidates" not in intent:
            text = "Chọn các mục cần tra cứu, rồi xác nhận."
        elif intent["candidates"]:
            text = "Bạn muốn tra cứu thủ tục nào?"
        else:
            text = "Chưa tìm được thủ tục phù hợp. Bạn có thể bổ sung tên thủ tục hoặc mô tả nhu cầu."
        sources, procedure_id = [], None
        answer_data = {"pending_intent": intent} if catalog else {}
    assistant = Message(role="assistant", content=text, sources=sources, procedure_id=procedure_id,
                        answer_data=answer_data)
    conversation.messages.extend([Message(role="user", content=question), assistant])
    db.session.add(conversation)
    progress(f"{stage} — Đang lưu hội thoại", 2, 3)
    commit()
    if confirmed:
        result = f"Đã lưu câu trả lời và {len(sources)} đoạn nguồn"
    elif intent.get("candidates"):
        result = f"Đã lưu {len(intent['candidates'])} đề xuất, chờ người dùng chọn và xác nhận"
    elif catalog and "candidates" not in intent:
        result = "Đã lưu nội dung, chờ người dùng xác nhận"
    else:
        result = "Đã lưu thông báo chưa tìm được thủ tục"
    progress(f"{stage} #{conversation.id} — {result}", 3, 3)
    event = {"conversation_id": conversation.id, "message_id": assistant.id, "delta": text,
             "sources": sources, "answer_data": answer_data, "saved": True}
    return Response("data: " + json.dumps(event, ensure_ascii=False) + "\n\ndata: [DONE]\n\n",
                    mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
