import json
import re

from rag.pipeline import procedure_text
from rag.prompts import read_prompt
from rag.remote import generate, progress
from rag.retrieval import optional_embed

FIELDS = {
    "applicable_subjects": "Đối tượng được đăng ký thực hiện thủ tục",
    "prerequisites": "Điều kiện thực hiện thủ tục",
    "fee": "Lệ phí, mức thu, điều kiện miễn giảm và thời điểm nộp nếu có",
    "processing_time": "Các mốc thời gian từ lúc tiếp nhận đến khi trả kết quả cuối cùng",
    "required_documents": "Hồ sơ cần chuẩn bị, giấy tờ và biểu mẫu",
    "receiving_agency": "Cơ quan nhận hồ sơ và cách nộp nếu nguồn quy định",
    "process_description": "Tổng hợp quy trình thực hiện từ chuẩn bị hồ sơ đến nhận kết quả",
}


def recover_value(raw):
    match = re.match(r'\s*(?:```(?:json)?\s*)?\{\s*"value"\s*:\s*', raw, re.I)
    if match:
        try:
            value, _ = json.JSONDecoder().raw_decode(raw, match.end())
            if value is None or isinstance(value, str):
                return value
        except ValueError:
            pass
    return raw


def extract_field(procedure, search, roles, index, values):
    field, label = list(FIELDS.items())[index]
    is_process = field == "process_description"
    if is_process:
        prior_fields = {key: recover_value(values[key]) for key in FIELDS
                        if key != field and values.get(key)}
        data = {"extracted_fields": {FIELDS[key]: value for key, value in prior_fields.items() if value}}
        sources = []
        instruction = read_prompt("process_description")
        progress("Ghép nội dung các trường đã điền", index, len(FIELDS))
    else:
        title = procedure_text(procedure)
        query = f"{title}. {label}"
        progress(f"Tìm nguồn cho {label}", index, len(FIELDS))
        vector, = optional_embed([query])
        sources = search.context(query, vector, roles, focus=label, field=field)
        data = {"procedure": title, "field": label, "sources": sources}
        details = read_prompt(field) if field in {"required_documents", "processing_time", "fee"} else ""
        instruction = f"{title}\n{label}\n{read_prompt('extraction')}\n{details}"
    if not (data["extracted_fields"] if is_process else sources):
        progress(f"{label}: không tìm được nguồn, không có phản hồi Qwen", index + 1, len(FIELDS))
        return field, None, [], "no_sources"
    progress(f"Qwen điền {label}", index, len(FIELDS))
    raw = generate(instruction, data,
                   max_tokens=1600 if field in {"process_description", "required_documents"} else 800,
                   allow_empty=True)
    if not raw:
        progress(f"{label}: phản hồi Qwen rỗng {raw!r}", index + 1, len(FIELDS))
        return field, None, [], "empty"
    result = None
    try:
        result = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        value = result["value"]
        chunk_ids = [] if is_process else result["chunk_ids"]
        if not isinstance(chunk_ids, list) or (value is not None and not isinstance(value, str)):
            raise ValueError
    except (ValueError, TypeError, KeyError):
        progress(f"{label}: phản hồi Qwen sai định dạng {raw!r}", index + 1, len(FIELDS))
        value = result.get("value") if isinstance(result, dict) else None
        value = value if isinstance(value, str) and value.strip() else recover_value(raw)
        return field, value.strip()[:10000] if value else None, [], "invalid_format"
    allowed = {source["chunk_id"]: source["document_id"] for source in sources}
    selected = dict.fromkeys(chunk_id for chunk_id in chunk_ids
                             if isinstance(chunk_id, str) and chunk_id in allowed)
    refs = [{"chunk_id": chunk_id, "document_id": allowed[chunk_id]} for chunk_id in selected]
    value = value.strip()[:10000] if value else None
    if not value:
        progress(f"{label}: phản hồi Qwen không có giá trị {raw!r}", index + 1, len(FIELDS))
        return field, None, [], "empty"
    if not is_process and not refs:
        progress(f"{label}: phản hồi Qwen thiếu ID chunk hợp lệ {raw!r}", index + 1, len(FIELDS))
        return field, value, [], "unverified"
    progress(f"Hoàn thành {label}", index + 1, len(FIELDS))
    return field, value, refs, None
