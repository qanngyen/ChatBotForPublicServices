"""Kết nối server local qua Chat Completions tương thích OpenAI."""
import json
from collections.abc import Iterator

import httpx
from flask import current_app


def stream_completion(system: str, messages: list[dict]) -> Iterator[str]:
    config = current_app.config
    if not config["LLM_MODEL"]:
        raise RuntimeError("Chưa cấu hình LLM_MODEL")
    headers = {"Accept": "text/event-stream"}
    if config["LLM_API_KEY"]:
        headers["Authorization"] = f"Bearer {config['LLM_API_KEY']}"
    payload = {
        "model": config["LLM_MODEL"],
        "messages": [{"role": "system", "content": system}, *messages],
        "max_tokens": config["LLM_MAX_TOKENS"],
        "stream": True,
    }
    url = config["LLM_BASE_URL"].rstrip("/") + "/chat/completions"
    with httpx.Client(timeout=config["LLM_TIMEOUT_SECONDS"]) as client:
        with client.stream("POST", url, headers=headers, json=payload) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                event = json.loads(data)
                if event.get("error"):
                    raise RuntimeError("Server model trả về lỗi")
                choices = event.get("choices", [])
                if choices:
                    content = choices[0].get("delta", {}).get("content")
                    if content:
                        yield content
            raise RuntimeError("Stream model kết thúc trước tín hiệu [DONE]")
