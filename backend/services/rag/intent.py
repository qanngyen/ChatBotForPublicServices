"""Keep chat proposals separate from confirmed retrieval requests."""

import json
import re

from werkzeug.exceptions import HTTPException, abort

from services.rag.knowledge import FIELDS, PROCESS_FIELD, procedure_context, procedure_evidence
from services.rag.prompts import read_prompt
from services.rag.remote import generate, progress
from services.rag.retrieval import contains_phrase, terms

FIELD_PHRASES = {
    "applicable_subjects": ("đối tượng", "ai được", "ai có thể"),
    "prerequisites": ("điều kiện", "yêu cầu gì"),
    "fee": ("phí", "lệ phí", "bao nhiêu tiền", "mất tiền", "miễn phí"),
    "processing_time": ("bao lâu", "thời hạn", "thời gian", "mấy ngày", "hạn nộp", "ngày hẹn"),
    "required_documents": ("hồ sơ", "giấy tờ", "biểu mẫu", "mẫu đơn"),
    "receiving_agency": ("cơ quan", "nộp ở đâu", "nộp tại đâu", "cách nộp", "nộp như thế nào"),
}
CHAT_FIELDS = FIELDS.keys() - {PROCESS_FIELD}
CLARIFY_PROCEDURE = "Bạn muốn thực hiện việc gì và trong trường hợp nào? Nếu biết, bạn có thể gửi tên hoặc mã thủ tục."


def proposal(procedure, fields, details, as_of, jurisdiction):
    fields = [field for field in fields if field in CHAT_FIELDS]
    return {"procedure_id": procedure.id if procedure else None,
            "procedure_name": procedure.name if procedure else None,
            "fields": fields, "details": details, "as_of": as_of, "jurisdiction": jurisdiction}


def procedure_candidates(question, history, catalog, selected, *, details="", as_of=None, jurisdiction=None):
    previous = next((msg.procedure_id for msg in reversed(history) if msg.procedure_id), None)
    search_text = f"{question}\n{details}" if details else question
    query = set(terms(search_text))
    evidence = procedure_evidence(search_text, catalog, as_of=as_of, jurisdiction=jurisdiction)
    ranked, contexts = [], {}
    for procedure in catalog:
        context = procedure_context(procedure)
        situations = context["common_situations"]
        case = context["applicable_subjects"] or (situations[0] if situations else "")
        metadata = set(terms(" ".join((context["group"], context["applicable_subjects"], *situations))))
        contexts[procedure.id] = {
            **context,
            "applicable_subjects": context["applicable_subjects"][:600],
            "common_situations": sorted(situations, key=lambda item: -len(query & set(terms(item))))[:3],
        }
        names = [procedure.name, procedure.code, *procedure.fields.get("aliases", [])]
        exact = any(contains_phrase(search_text, name) for name in names)
        name_terms = set(terms(" ".join(names)))
        score = (100 * (procedure == selected) + 50 * exact + 4 * len(query & name_terms)
                 + len(query & metadata) + 3 * (procedure.id == previous))
        (similarity, overlap), excerpt = evidence.get(procedure.id, ((0, 0), ""))
        # Prefer strong vector matches, with exact identifiers and explicit selection first.
        priority = 3 if procedure == selected else 2 if exact else 1 if similarity >= 0.55 else 0
        rank = (priority, similarity, overlap, score) if priority else (priority, overlap, score, similarity)
        ranked.append((rank, {"id": procedure.id, "name": procedure.name, "case": case[:400]}, excerpt))
    ranked.sort(key=lambda entry: entry[0], reverse=True)
    shortlist = ranked[:12]
    options = {item["id"]: item for _, item, _ in shortlist}
    if not options:
        return [], None
    progress(f"Nhận diện thủ tục — Đang gửi {len(options)} mục danh mục cho Qwen", 0, 1)
    try:
        raw = generate(
            read_prompt("chat", "identify_procedure"),
            {"question": question, "details": details, "previous_procedure_id": previous,
             "procedures": [{**item, **contexts[item["id"]], "excerpt": excerpt}
                            for _, item, excerpt in shortlist]},
            max_tokens=1200,
        )
        result = json.loads(raw.removeprefix("```json").removesuffix("```").strip())
        if not isinstance(result, dict) or not isinstance(result.get("candidates"), list):
            raise ValueError
        clarification = result.get("clarification")
        if isinstance(clarification, str) and clarification.strip():
            return [], clarification.strip()[:500]
        matches = {}
        for item in result["candidates"]:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                continue
            candidate = options.get(item["id"])
            case = item.get("case")
            if candidate and isinstance(case, str) and case.strip():
                matches.setdefault(candidate["id"], {**candidate, "case": case.strip()[:400]})
        if matches:
            candidates = list(matches.values())[:5]
            progress(f"Nhận diện thủ tục — Qwen đề xuất {len(candidates)} thủ tục", 1, 1)
            return candidates, None
        if not result["candidates"]:
            return [], CLARIFY_PROCEDURE
    except HTTPException as error:
        if error.code not in (502, 503):
            raise
    except ValueError:
        pass
    candidates = [{**item, "case": item["case"] or item["name"]}
                  for rank, item, _ in shortlist[:5] if rank[0] >= 2]
    progress(f"Nhận diện thủ tục — Dùng xếp hạng truy xuất, tìm được {len(candidates)} đề xuất", 1, 1)
    return candidates, None if candidates else CLARIFY_PROCEDURE


def chat_intent(payload, question, history, selected, catalog, as_of, jurisdiction):
    last = next((msg for msg in reversed(history) if msg.role == "assistant"), None)
    pending = (last.answer_data or {}).get("pending_intent") if last else None
    action = payload.get("intent_action")
    if action is not None:
        if action not in ("revise", "confirm") or type(payload.get("proposal_id")) is not int:
            abort(400, description="Yêu cầu xác nhận không hợp lệ.")
        if not pending or last.id != payload["proposal_id"]:
            abort(409, description="Đề xuất đã thay đổi. Hãy mở lại hội thoại.")
        if action == "confirm" and "candidates" not in pending and "fields" not in payload:
            procedure = next((p for p in catalog if p.id == pending["procedure_id"]), None)
            fields = [field for field in pending["fields"] if field in CHAT_FIELDS]
            if not fields or not procedure:
                abort(409, description="Hãy chọn thủ tục và ít nhất một trường trước khi xác nhận.")
            if procedure.name == pending["procedure_name"]:
                return procedure, {**pending, "fields": fields}, True
            return procedure, proposal(procedure, fields, pending["details"],
                                       pending["as_of"], pending["jurisdiction"]), False
        if "candidates" in pending:
            if action != "confirm" or not selected or not any(
                item["id"] == selected.id for item in pending["candidates"]
            ):
                abort(409, description="Hãy chọn thủ tục trong danh sách đề xuất.")
        elif action == "confirm" and not selected:
            abort(409, description="Hãy chọn thủ tục cần tra cứu.")
        fields = payload.get("fields")
        details = payload.get("details")
        if not isinstance(fields, list) or any(not isinstance(field, str) or field not in FIELDS for field in fields):
            abort(400, description="Danh sách trường tra cứu không hợp lệ.")
        if PROCESS_FIELD in fields:
            abort(400, description="Hãy mở Tổng hợp thông tin để xem quy trình thực hiện.")
        if not isinstance(details, str) or len(details) > 4000:
            abort(400, description="Bối cảnh tra cứu không hợp lệ.")
        if action == "confirm" and not fields:
            abort(400, description="Hãy chọn ít nhất một trường tra cứu.")
        intent = proposal(selected, list(dict.fromkeys(fields)), details.strip(),
                          pending["as_of"], pending["jurisdiction"])
        # Legacy proposals stored before candidates were introduced have no original question.
        intent["question"] = pending.get("question") or next(
            (msg.content for msg in reversed(history) if msg.role == "user"), "")
        return selected, intent, action == "confirm"
    fields = [field for field, phrases in FIELD_PHRASES.items()
              if any(contains_phrase(question, phrase) for phrase in phrases)]
    if not fields and pending:
        fields = pending["fields"]
    context = re.search(r"\b(?:trong trường hợp|trường hợp|khi|nếu|đối với)\s+[^?!.\n]+", question, re.I)
    details = re.split(r"\s+thì\b", context[0], maxsplit=1, flags=re.I)[0].strip() if context else ""
    if pending:
        as_of = as_of or pending["as_of"]
        jurisdiction = jurisdiction or pending["jurisdiction"]
        details = details or pending["details"]
    original_question = question
    if pending and pending.get("clarification"):
        original_question = pending.get("question") or question
        details = "\n".join(filter(None, (pending["details"], question)))[:4000]
    intent = proposal(None, fields, details, as_of, jurisdiction)
    candidates, clarification = procedure_candidates(
        original_question, history, catalog, selected, details=details, as_of=as_of, jurisdiction=jurisdiction)
    intent.update(question=original_question, candidates=candidates)
    if clarification:
        intent["clarification"] = clarification
    return None, intent, False
