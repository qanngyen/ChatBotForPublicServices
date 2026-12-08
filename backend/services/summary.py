"""Assemble a procedure summary from published fields and source citations."""

import re
from datetime import datetime, timedelta, timezone

from werkzeug.exceptions import HTTPException

from models import Chunk, Document, db
from services.rag.extraction import extract_process
from services.rag.retrieval import evidence


def generate_summary(procedure):
    summary = procedure_summary(procedure)
    detail = summary["procedure"]
    try:
        _, text, _, warning = extract_process(detail, workflow="chat")
    except HTTPException as error:
        if error.code not in (502, 503):
            raise
        text, warning = None, "unavailable"

    if warning is None and text:
        summary["process_description"] = text
    else:
        published = detail.get("process_description")
        summary["process_description"] = published
        has_published_process = bool(published or summary["steps"])
        if has_published_process and warning != "no_sources":
            summary["process_notice"] = "Chưa thể tạo quy trình mới. Đang hiển thị nội dung đã công bố."
        elif not has_published_process:
            summary["process_notice"] = ("Chưa có đủ dữ liệu để tổng hợp quy trình."
                                         if warning == "no_sources" else "Chưa thể tổng hợp quy trình lúc này.")
    return summary


def procedure_summary(procedure):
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
    return {"procedure": detail, "as_of": today, "explanation": field_fact("description"),
                            "conditions": [conditions] if detail.get("prerequisites") else facts("prerequisites"),
                            "fee": field_fact("fee"),
                            "processing_time": timing,
                            "steps": steps, "sources": sources}
