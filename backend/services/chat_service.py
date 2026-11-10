"""Nhạc trưởng: ghép lịch sử + (tuỳ chọn) dữ liệu tìm được + prompt rồi gọi LLM."""
from collections.abc import Iterator

from flask import current_app

from schemas.chat import HistoryMessage
from services import llm_service


def _load_prompt(name: str) -> str:
    return (current_app.config["PROMPTS_DIR"] / name).read_text(encoding="utf-8")


def stream_chat_reply(message: str, history: list[HistoryMessage]) -> Iterator[str]:
    system = _load_prompt("system.md")

    # TODO (RAG): context = retrieval_service.search(message); nối vào system hoặc message.

    messages = [{"role": m.role, "content": m.content} for m in history]
    messages.append({"role": "user", "content": message})

    # TODO (lưu lịch sử): gom các chunk lại rồi lưu vào models/conversation.py
    yield from llm_service.stream_completion(system, messages)
