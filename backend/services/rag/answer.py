"""Answer with source passages."""

import re

from werkzeug.exceptions import HTTPException

from services.rag.knowledge import load_knowledge, procedure_text
from services.rag.prompts import read_prompt
from services.rag.remote import generate, progress
from services.rag.retrieval import retrieve_field

CITATION = r"\[\s*(?:số\s+)?\d+(?:\s*[,;]\s*(?:số\s+)?\d+)*\s*\](?!\()"
CITATION_GROUP = re.compile(rf"{CITATION}(?:[ \t]*(?:[,;][ \t]*)?{CITATION})*", re.IGNORECASE)


def remap_citations(text, passages, sources):
    local = {int(source["citation"]): source for source in passages}
    cited = list(dict.fromkeys(int(number) for group in CITATION_GROUP.finditer(text)
                              for number in re.findall(r"\d+", group[0])))
    invalid = any(number not in local for number in cited)
    # Keep the retrieved passages available if Qwen cannot cite them.
    for source in passages if invalid or not cited else (local[number] for number in cited):
        chunk_id = source["chunk_id"]
        if chunk_id not in sources:
            sources[chunk_id] = {**source, "citation": len(sources) + 1}
    if invalid:
        return None

    def replace(group):
        numbers = dict.fromkeys(sources[local[int(number)]["chunk_id"]]["citation"]
                                for number in re.findall(r"\d+", group[0]))
        return " ".join(f"[{number}]" for number in numbers)

    return CITATION_GROUP.sub(replace, text)


def answer_fields(procedure, question, details, as_of, jurisdiction, fields):
    progress("Bộ tri thức thủ tục — Đang nạp chunk", 0, 1)
    search, roles = load_knowledge(procedure, as_of=as_of, jurisdiction=jurisdiction)
    progress(f"Bộ tri thức thủ tục — Đã nạp {len(search.items)} chunk hợp lệ", 1, 1)
    title = procedure_text(procedure)
    sources = {}
    for index, (field, label) in enumerate(fields, 1):
        task = f"Trường {index}/{len(fields)} — {label}"
        status = {"field": label, "index": index, "total": len(fields)}
        yield {"progress": {**status, "stage": "searching"}}
        progress(f"{task} — Đang truy xuất chunk", 0, 2)
        focus = f"{label}. {details}" if details else label
        passages = retrieve_field(search, roles, title, field, focus)
        text = "Chưa tìm thấy nguồn phù hợp cho mục này trong bộ tri thức của thủ tục."
        if passages:
            yield {"progress": {**status, "stage": "thinking"}}
            progress(f"{task} — Tìm được {len(passages)} chunk, đang chờ Qwen", 1, 2)
            instruction = "\n\n".join((read_prompt("chat", "answer"), read_prompt("chat", field),
                                       f"Tên thủ tục đã xác định: {procedure.name}"))
            result = "Đã nhận câu trả lời từ Qwen"
            try:
                text = generate(
                    instruction, {"question": question, "requested_field": label,
                                  "procedure": procedure.name, "details": details, "as_of": as_of,
                                  "jurisdiction": jurisdiction or procedure.fields.get("jurisdiction"),
                                  "sources": passages},
                    max_tokens=4096,
                )
            except HTTPException as error:
                if error.code not in (502, 503):
                    raise
                result = f"Qwen trả lỗi HTTP {error.code}"
                text = "Qwen chưa trả được kết quả cho mục này. Bạn có thể xem các đoạn nguồn bên dưới."
            text = remap_citations(text, passages, sources)
            if text is None:
                result = "Qwen trả trích dẫn không hợp lệ"
                text = "Mục này chưa có trích dẫn hợp lệ. Bạn có thể xem các đoạn nguồn bên dưới."
        else:
            result = "Không tìm thấy chunk phù hợp"
        progress(f"{task} — {result}", 2, 2)
        separator = "\n\n***\n\n" if index > 1 else ""
        yield {"progress": {**status, "stage": "answering"},
               "delta": f"{separator}### {label}\n\n{text}", "sources": list(sources.values())}
        progress("Tra cứu — Số trường đã xử lý", index, len(fields))
