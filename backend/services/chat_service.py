"""Retrieve grounded context, generate a response and persist the completed turn."""
import json

from flask import current_app

from extensions import db
from models.conversation import Message
from services import llm_service, retrieval_service, procedure_service, answer_service


def load_prompt(name):
    return (current_app.config["PROMPTS_DIR"] / name).read_text(encoding="utf-8")


def prepare_context(sources):
    budget = current_app.config["CONTEXT_CHAR_BUDGET"]
    blocks = []
    for source in sources:
        header = f"[{source['citation']}] {source['title']}; địa bàn: {source['jurisdiction'] or 'toàn quốc/chưa khai báo'}; nguồn: {source.get('google_file_url') or source.get('source_url')}\n"
        remaining = budget - sum(len(block) for block in blocks) - len(header) - 2
        if remaining < 100:
            break
        content = source["content"][:remaining]
        blocks.append(header + content)
    return "\n\n".join(blocks)


def stream_reply(payload, conversation_id, assistant_id, history):
    completed = False
    pieces = []
    sources = []
    answer_data = {}
    procedure_id = None
    try:
        yield {"conversation_id": conversation_id, "message_id": assistant_id, "mode": current_app.config["ANSWER_MODE"]}
        resolution = procedure_service.resolve_chat(payload.message, history, procedure_id=payload.procedure_id, jurisdiction=payload.jurisdiction)
        procedure = resolution["procedure"]
        if not procedure:
            answer_data = {"resolution_status": resolution["status"], "candidates": resolution["candidates"]}
        yield {"procedure": procedure.summary() if procedure else None, "procedure_candidates": resolution["candidates"], "resolution_status": resolution["status"]}
        if procedure:
            procedure_id = procedure.id
            chunks = retrieval_service.search(payload.message, procedure_id=procedure.id, jurisdiction=payload.jurisdiction, as_of=payload.as_of)
            sources, answer_data = answer_service.build(procedure, chunks, jurisdiction=payload.jurisdiction, as_of=payload.as_of)
        context = prepare_context(sources)
        location_missing = bool(procedure and sources and not payload.jurisdiction and (procedure.jurisdiction or any(source["jurisdiction"] for source in sources)))
        if location_missing:
            answer_data = {"procedure": procedure.summary(), "steps": [], "requirements": [], "details": {}, "requires_jurisdiction": True}
        yield {"sources": sources}
        yield {"answer_data": answer_data}
        if resolution["status"] == "ambiguous":
            choices = "; ".join(f"{item['name']} ({item['code']})" for item in resolution["candidates"])
            iterator = iter(["Có nhiều thủ tục phù hợp: " + choices + ". Bạn hãy chọn hoặc nêu rõ thủ tục. Chưa tìm trong kho vector và chưa có nguồn để trả lời nội dung."])
        elif not procedure:
            iterator = iter(["Chưa xác định được thủ tục từ câu hỏi. Bạn hãy cung cấp tên/mã thủ tục hoặc chọn thủ tục trong bộ lọc. Chưa tìm thấy tài liệu nguồn vì chưa xác định thủ tục; tôi không tự tạo nguồn tài liệu."])
        elif not sources:
            reply = "Chưa tìm thấy tài liệu phù hợp với câu hỏi, địa bàn và thời điểm bạn chọn. Vui lòng bổ sung tài liệu nguồn hoặc làm rõ tên thủ tục; tôi chưa đủ dữ liệu để xác nhận hồ sơ, thời hạn hay lệ phí."
            iterator = iter([reply])
        elif location_missing:
            places = sorted({source["jurisdiction"] for source in sources if source["jurisdiction"]} | ({procedure.jurisdiction} if procedure.jurisdiction else set()))
            iterator = iter(["Tài liệu tìm được có phạm vi áp dụng theo địa phương: " + ", ".join(places) + ". Bạn hãy chọn địa bàn ở bộ lọc trước khi tra cứu nội dung áp dụng."])
        elif current_app.config["ANSWER_MODE"] == "extractive":
            reply = answer_service.render(answer_data, sources)
            iterator = (reply[index:index + 100] for index in range(0, len(reply), 100))
        else:
            system = load_prompt("system.md") + "\n\n" + load_prompt("rag_answer.md").format(context=context)
            system += "\nThủ tục đã xác định: " + procedure.name + ". Chỉ viết nhận xét ngắn theo tài liệu. Máy chủ sẽ ghép các mục bước thực hiện, hồ sơ và thông tin chi tiết từ dữ liệu có nguồn; không tự bịa các mục này hoặc URL."
            system += "\nPhạm vi truy vấn: " + json.dumps({"jurisdiction": payload.jurisdiction, "as_of": str(payload.as_of) if payload.as_of else "hiện tại"}, ensure_ascii=False)
            selected_history = []
            remaining = current_app.config["HISTORY_CHAR_BUDGET"]
            for message in reversed(history):
                if len(message["content"]) > remaining:
                    break
                selected_history.insert(0, {"role": message['role'], "content": message['content']})
                remaining -= len(message["content"])
            iterator = llm_service.stream_completion(system, [*selected_history, {"role": "user", "content": payload.message}])
        for piece in iterator:
            pieces.append(piece)
            yield {"delta": piece}
        if sources:
            if current_app.config["ANSWER_MODE"] == "llm" and not location_missing:
                canonical = "\n\n" + answer_service.render(answer_data, sources)
                pieces.append(canonical)
                yield {"delta": canonical}
            footer = answer_service.source_footer(sources)
            pieces.append(footer)
            yield {"delta": footer}
        if not pieces:
            raise RuntimeError("Model không trả về nội dung")
        assistant = db.session.get(Message, assistant_id)
        assistant.sources = sources
        assistant.procedure_id = procedure_id
        assistant.answer_data = answer_data
        assistant.content = "".join(pieces)
        assistant.status = "completed"
        db.session.commit()
        completed = True
        yield {"saved": True, "message_id": assistant_id}
    finally:
        if not completed:
            db.session.rollback()
            assistant = db.session.get(Message, assistant_id)
            assistant.sources = sources
            assistant.procedure_id = procedure_id
            assistant.answer_data = answer_data
            assistant.content = "".join(pieces)
            assistant.status = "interrupted"
            db.session.commit()
