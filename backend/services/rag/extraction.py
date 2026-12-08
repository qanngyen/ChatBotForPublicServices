import json
import re

from services.rag.knowledge import FIELDS, PROCESS_FIELD, procedure_text
from services.rag.prompts import read_prompt
from services.rag.remote import generate, progress
from services.rag.retrieval import retrieve_field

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


def extract_process(values, *, workflow="extraction"):
    prior_fields = {
        FIELDS[key]: recover_value(values[key])
        for key in FIELDS
        if key != PROCESS_FIELD and isinstance(values.get(key), str) and values[key].strip()
    }
    data = {"extracted_fields": {label: value for label, value in prior_fields.items() if value}}
    index = len(FIELDS) - 1
    progress("Ghép nội dung các trường đã điền", index, len(FIELDS))
    return generate_field(PROCESS_FIELD, index, read_prompt(workflow, PROCESS_FIELD), data, [])


def extract_field(procedure, search, roles, index, values):
    field, label = list(FIELDS.items())[index]
    if field == PROCESS_FIELD:
        return extract_process(values)

    title = procedure_text(procedure)
    progress(f"Tìm nguồn cho {label}", index, len(FIELDS))
    sources = retrieve_field(search, roles, title, field, label)
    data = {"procedure": title, "field": label, "sources": sources}
    instruction = "\n\n".join((title, label, read_prompt("extraction", "extraction"),
                               read_prompt("extraction", field)))
    return generate_field(field, index, instruction, data, sources)


def generate_field(field, index, instruction, data, sources):
    label = FIELDS[field]
    is_process = field == PROCESS_FIELD
    if not (data["extracted_fields"] if is_process else sources):
        progress(f"{label}: không tìm được nguồn, không có phản hồi Qwen", index + 1, len(FIELDS))
        return field, None, [], "no_sources"
    progress(f"Qwen điền {label}", index, len(FIELDS))
    raw = generate(instruction, data,
                   max_tokens=1600 if field in {PROCESS_FIELD, "required_documents"} else 800,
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
