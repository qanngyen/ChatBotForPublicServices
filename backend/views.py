"""Serializers and event-stream responses for the Flask API."""

import json

from flask import Response, current_app, stream_with_context
from werkzeug.exceptions import HTTPException

from models import db
from services.ingestion.layout import LAYOUT_KEY
from services.management import draft_values
from services.rag.knowledge import FIELDS, KNOWLEDGE_KEY


def document_item(doc):
    return {"id": doc.id, "title": doc.title, "filename": doc.filename,
            "status": "indexing" if doc.metadata_fields.get("pending_upload") else doc.metadata_fields.get("status"),
            "file_url": f"/api/documents/{doc.id}/file"}


def document_outline(doc, positions):
    layout = doc.metadata_fields.get(LAYOUT_KEY, {})
    regions, spans = layout.get("regions", []), layout.get("spans", [])
    ranges = {}
    for position in positions:
        if position >= len(spans):
            continue
        span = spans[position]
        region_id = span["region"]
        while region_id is not None:
            entry = ranges.setdefault(region_id, {"first": position, "last": position, "page": span.get("page")})
            entry["last"] = position
            region_id = regions[region_id].get("parent")

    roots, children = [], {}
    for region_id, region in enumerate(regions):
        parent = children.get(region.get("parent"), roots)
        if region_id not in ranges or not region.get("title"):
            children[region_id] = parent
            continue
        entry = {"id": region_id, "title": region["title"], **ranges[region_id], "children": []}
        parent.append(entry)
        children[region_id] = entry["children"]
    return roots


def document_reference(reference):
    target = reference["document"]
    return {**reference, "document": document_item(target) if target else None}


def draft_item(draft):
    return {"id": draft.id, "completed": draft.evidence["completed"], "total": len(FIELDS),
            "values": draft_values(draft), "field_warnings": draft.evidence.get("field_warnings", {})}


def knowledge_summary(procedure):
    stored = procedure.fields.get(KNOWLEDGE_KEY) or {}
    groups = list(stored.get("chunks", {}).values())
    return {"procedure": groups.count("procedure"), "shared": groups.count("shared")} if groups else None


def event_response(events, *, streaming=False):
    def frame(event):
        return "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"

    def frames():
        try:
            for event in events:
                yield frame(event)
        except HTTPException as error:
            db.session.rollback()
            yield frame({"error": str(error.description)})
            return
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Không thể hoàn tất lượt tra cứu")
            yield frame({"error": "Không thể hoàn tất lượt tra cứu. Vui lòng thử lại."})
            return
        yield "data: [DONE]\n\n"

    body = stream_with_context(frames()) if streaming else "".join(frames())
    return Response(body, mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
