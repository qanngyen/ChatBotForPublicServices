from ingestion.chunker import chunk_pages
from ingestion.document_extractor import extract_pages
from ingestion.text_cleaner import clean_text


def prepare_document(filename, data, *, max_characters, chunk_size, overlap):
    try:
        extracted = extract_pages(filename, data, max_characters)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Không đọc được tệp; kiểm tra tệp có đúng định dạng và không bị hỏng") from exc
    pages = [(page, clean_text(text)) for page, text in extracted]
    chunks = chunk_pages(pages, chunk_size, overlap)
    if not chunks:
        raise ValueError("Tài liệu không có nội dung có thể lập chỉ mục")
    return pages, chunks
