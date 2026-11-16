import re


def chunk_pages(pages, size=900, overlap=120):
    if not 0 <= overlap < size:
        raise ValueError("Chunk overlap must be smaller than size")
    chunks = []
    section = None
    headings = re.compile(r"^(?:#{1,6}\s|(?:\d+[.)]|[IVX]+\.)\s|Thành phần hồ sơ|Trình tự|Thời hạn|Lệ phí|Cơ quan|Điều \d)", re.I)
    for page_number, text in pages:
        # Heading boundaries prevent unrelated procedure sections sharing a chunk.
        blocks = []
        current = []
        for line in text.splitlines():
            if headings.match(line.strip()) and current:
                blocks.append((section, "\n".join(current)))
                current = []
            if headings.match(line.strip()):
                section = line.strip()[:300]
            current.append(line)
        if current:
            blocks.append((section, "\n".join(current)))
        for block_section, block in blocks:
            start = 0
            while start < len(block):
                end = min(start + size, len(block))
                if end < len(block):
                    boundary = max(block.rfind("\n", start + size // 2, end), block.rfind(" ", start + size // 2, end))
                    if boundary > start:
                        end = boundary
                content = block[start:end].strip()
                if content:
                    chunks.append({"content": content, "page_number": page_number, "section": block_section})
                if end == len(block):
                    break
                start = max(start + 1, end - overlap)
    return chunks
