import re
from urllib.parse import parse_qs, urlparse


def drive_reference(value: str) -> tuple[str, str]:
    """Accept document links only, never arbitrary hosts or Drive folders."""
    parsed = urlparse(value.strip())
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Link Drive phải dùng HTTPS và không chứa thông tin đăng nhập")
    file_id = None
    if parsed.hostname == "drive.google.com":
        match = re.fullmatch(r"/file/d/([\w-]+)(?:/.*)?", parsed.path)
        if match:
            file_id = match.group(1)
        elif parsed.path.rstrip("/") in {"/open", "/uc"}:
            file_id = parse_qs(parsed.query).get("id", [None])[0]
    elif parsed.hostname == "docs.google.com":
        match = re.fullmatch(r"/(?:document|spreadsheets|presentation)/d/([\w-]+)(?:/.*)?", parsed.path)
        if match:
            file_id = match.group(1)
    if not file_id or not re.fullmatch(r"[A-Za-z0-9_-]{5,200}", file_id):
        raise ValueError("Cần link tệp Google Drive/Google Docs cụ thể, không dùng link thư mục")
    return value.strip(), file_id
