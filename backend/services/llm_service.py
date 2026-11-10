"""DUY NHẤT nơi gọi API LLM. Đổi nhà cung cấp (Claude/OpenAI...) chỉ cần sửa file này."""
from collections.abc import Iterator

from anthropic import Anthropic
from flask import current_app

_client = None


def _get_client() -> Anthropic:
    global _client
    if _client is None:
        api_key = current_app.config["LLM_API_KEY"]
        if not api_key:
            raise RuntimeError("Thiếu LLM_API_KEY trong backend/.env")
        _client = Anthropic(api_key=api_key)
    return _client


def stream_completion(system: str, messages: list[dict]) -> Iterator[str]:
    """Gọi LLM và trả về từng đoạn văn bản (streaming)."""
    client = _get_client()
    with client.messages.stream(
        model=current_app.config["LLM_MODEL"],
        max_tokens=current_app.config["LLM_MAX_TOKENS"],
        system=system,
        messages=messages,
    ) as stream:
        yield from stream.text_stream
