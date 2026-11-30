import json
import math
import unicodedata
from datetime import datetime, timedelta, timezone

import httpx
from flask import abort, current_app

def progress(task, done, total):
    now = datetime.now(timezone(timedelta(hours=7)))
    line = f"[{now:%Y-%m-%d %H:%M:%S %z}] {task} {done}/{total}"
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        plain = unicodedata.normalize("NFKD", line.replace("Đ", "D").replace("đ", "d"))
        print(plain.encode("ascii", "ignore").decode(), flush=True)


def call(path, payload=None):
    base = current_app.config["COLAB_URL"]
    key = current_app.config["COLAB_API_KEY"]
    if not base or not key:
        abort(503, description="Hãy cấu hình COLAB_URL và COLAB_API_KEY trong backend/.env.")
    headers = {"Authorization": f"Bearer {key}", "ngrok-skip-browser-warning": "1"}
    try:
        timeout = httpx.Timeout(300.0, read=600.0) if path == "/generate" else 300.0
        with httpx.Client(base_url=base.rstrip("/"), headers=headers, timeout=timeout) as client:
            reply = client.get(path) if payload is None else client.post(path, json=payload)
            reply.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        ngrok_error = exc.response.headers.get("ngrok-error-code")
        if path == "/generate" and status == 502 and not ngrok_error and "<p>Qwen trả kết quả trống.</p>" in exc.response.text:
            return {"text": ""}
        current_app.logger.warning("Colab %s returned HTTP %s (ngrok=%s)", path, status, ngrok_error)
        if ngrok_error:
            abort(502, description=f"Ngrok trả HTTP {status} khi gọi {path}. Hãy kiểm tra tunnel trong Colab.")
        abort(502, description=f"Colab trả HTTP {status} khi gọi {path}. Hãy xem lỗi trong ô chạy API trên Colab.")
    except httpx.TimeoutException as exc:
        current_app.logger.warning("Colab %s timed out (%s)", path, type(exc).__name__)
        abort(502, description=f"Hết thời gian chờ khi gọi Colab {path}. Hãy kiểm tra tiến trình trong notebook.")
    except (httpx.RequestError, httpx.InvalidURL, ValueError) as exc:
        current_app.logger.warning("Colab %s failed (%s)", path, type(exc).__name__)
        abort(502, description=f"Không kết nối được đến Colab {path}. Hãy kiểm tra COLAB_URL và tunnel ngrok.")
    try:
        result = reply.json()
        if not isinstance(result, dict):
            raise ValueError("Expected object")
        return result
    except ValueError:
        current_app.logger.warning("Colab %s returned invalid JSON (%s)", path, reply.headers.get("content-type"))
        abort(502, description=f"Phản hồi từ Colab {path} không phải đối tượng JSON. Hãy kiểm tra COLAB_URL.")


def embed(texts):
    vectors = call("/embed", {"texts": texts}).get("vectors")
    if (not isinstance(vectors, list) or len(vectors) != len(texts) or not vectors
            or not isinstance(vectors[0], list) or not vectors[0]
            or any(not isinstance(v, list) or len(v) != len(vectors[0])
                   or any(type(x) not in (int, float) or not math.isfinite(x) for x in v)
                   or not any(v) for v in vectors)):
        abort(502, description="Kết quả embedding không hợp lệ.")
    return vectors


def generate(instruction, data, *, thinking=False, max_tokens=650, allow_empty=False):
    result = call("/generate", {"instruction": instruction, "data": json.dumps(data, ensure_ascii=False),
                                "thinking": thinking, "max_tokens": max_tokens}).get("text")
    if not isinstance(result, str) or not result.strip():
        if allow_empty:
            return "" if result is None or isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        abort(502, description="Qwen trả kết quả trống.")
    return result.strip()
