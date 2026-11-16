"""Extract text from UTF-8 TXT/MD, text PDFs and DOCX; scanned PDFs need OCR."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile


def extract_pages(filename: str, data: bytes, max_characters: int) -> list[tuple[int | None, str]]:
    extension = Path(filename).suffix.lower()
    pages = []
    if extension in {".txt", ".md"}:
        try:
            pages = [(1, data.decode("utf-8-sig"))]
        except UnicodeDecodeError as exc:
            raise ValueError("TXT/MD cần được lưu ở UTF-8") from exc
    elif extension == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Chưa hỗ trợ PDF được mã hóa")
        if len(reader.pages) > 1000:
            raise ValueError("PDF vượt giới hạn 1000 trang")
        total = 0
        for index, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            total += len(text)
            if total > max_characters:
                raise ValueError("Tài liệu vượt giới hạn văn bản")
            pages.append((index, text))
    elif extension == ".docx":
        from docx import Document
        from docx.oxml.ns import qn
        with ZipFile(BytesIO(data)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 64 * 1024 * 1024:
                raise ValueError("DOCX sau giải nén vượt giới hạn")
        document = Document(BytesIO(data))
        # Preserve paragraph/table order; DOCX has no reliable page numbering.
        blocks = [" ".join(element.text or "" for element in node.xpath(".//w:t")) for node in document.element.body if node.tag in {qn("w:p"), qn("w:tbl")}]
        pages = [(None, "\n\n".join(blocks))]
    else:
        raise ValueError("Chỉ hỗ trợ TXT, MD, PDF có văn bản và DOCX")
    if sum(len(text) for _, text in pages) > max_characters:
        raise ValueError("Tài liệu vượt giới hạn văn bản")
    if not any(text.strip() for _, text in pages):
        raise ValueError("Không trích xuất được văn bản; PDF scan cần OCR trước")
    return pages
