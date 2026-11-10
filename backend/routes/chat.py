"""POST /api/chat: nhận câu hỏi, trả lời streaming (SSE). Route mỏng, logic ở chat_service."""
import json

from flask import Blueprint, Response, jsonify, request, stream_with_context
from pydantic import ValidationError

from schemas.chat import ChatRequest
from services.chat_service import stream_chat_reply

chat_bp = Blueprint("chat", __name__)


@chat_bp.post("/chat")
def chat():
    try:
        payload = ChatRequest.model_validate(request.get_json(silent=True) or {})
    except ValidationError as e:
        return jsonify(error="invalid_request", details=e.errors(include_url=False, include_context=False)), 400

    def event_stream():
        try:
            for chunk in stream_chat_reply(payload.message, payload.history):
                yield f"data: {json.dumps({'delta': chunk}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:  # báo lỗi cho frontend thay vì đứt kết nối im lặng
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

    return Response(
        stream_with_context(event_stream()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
