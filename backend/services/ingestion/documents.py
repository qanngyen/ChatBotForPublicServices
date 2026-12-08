import re
from io import BytesIO
from pathlib import Path

from docx import Document as WordDocument
from pypdf import PdfReader
from werkzeug.exceptions import abort

from services.ingestion.layout import LAYOUT_KEY, build_layout
from models import Chunk, db, new_id
from services.rag.remote import embed, progress


def read_source(filename, data):
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx", ".txt", ".md"}:
        abort(415, description="Hãy chọn tệp PDF, DOCX, TXT hoặc MD.")
    progress("Đọc văn bản", 0, 1)
    pages, headings = [], set()
    try:
        if suffix == ".pdf":
            parts, offset = [], 0
            for index, page in enumerate(PdfReader(BytesIO(data)).pages, 1):
                pages.append(offset)
                part = (page.extract_text(extraction_mode="layout") or "").strip()
                if (not part or re.fullmatch(r"\d+", part)) and len(page.images):
                    raise ValueError(f"Trang {index} cần OCR.")
                parts.append(part)
                offset += len(part) + 2
            text = "\n\n".join(parts)
        elif suffix == ".docx":
            parts, offset = [], 0
            for item in WordDocument(BytesIO(data)).iter_inner_content():
                if hasattr(item, "rows"):
                    part = "\n".join(" | ".join(cell.text for cell in row.cells) for row in item.rows)
                else:
                    part = item.text
                    if item.style and item.style.name.casefold().startswith(("heading", "title", "tiêu đề")):
                        headings.add(offset)
                parts.append(part)
                offset += len(part) + 1
            text = "\n".join(parts)
        else:
            text = data.decode("utf-8-sig")
    except Exception:
        abort(422, description="Không đọc được văn bản trong tệp. Với PDF ảnh, hãy thực hiện OCR trước.")
    text = text.replace("\x00", "")
    if not text.strip() or len(text) > 300_000:
        abort(422, description="Tệp phải có văn bản và tối đa 300.000 ký tự.")
    progress("Đọc văn bản", 1, 1)
    return text, pages, headings


def split_unit(text, size=650, overlap=75):
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            space = text.rfind(" ", start + size // 2, end)
            if space >= 0:
                end = space + 1
        segment = text[start:end]
        if segment.strip():
            yield start + len(segment) - len(segment.lstrip()), segment.strip()
        if end == len(text):
            break
        start = end - overlap


def structure(document, pages, headings):
    progress("Xác định cấu trúc và chia đoạn", 0, 1)
    layout, passages = build_layout(document.text, pages, split_unit, headings)
    document.metadata_fields = {**document.metadata_fields, LAYOUT_KEY: layout}
    document.chunks = [
        Chunk(position=index, content=text, scope=region["kind"], vector=[],
              contextual_description=" · ".join(filter(None, (region["title"], span.get("section"))))[:300])
        for index, (span, text) in enumerate(zip(layout["spans"], passages, strict=True))
        for region in [layout["regions"][span["region"]]]
    ]
    progress("Xác định cấu trúc và chia đoạn", 1, 1)


def vectorize(document):
    pending = [chunk for chunk in document.chunks if not chunk.vector]
    total = len(document.chunks)
    done = total - len(pending)
    progress("Vector hóa đoạn", done, total)
    for start in range(0, len(pending), 16):
        batch = pending[start:start + 16]
        vectors = embed([f"{chunk.contextual_description}\n{chunk.content}" for chunk in batch])
        for chunk, vector in zip(batch, vectors, strict=True):
            chunk.vector = vector
        db.session.commit()
        done += len(batch)
        progress("Vector hóa đoạn", done, total)
    document.metadata_fields = {key: value for key, value in document.metadata_fields.items() if key != "pending_upload"}
    document.metadata_fields = {**document.metadata_fields, "status": "active", "_knowledge_revision": new_id()}
    db.session.commit()
