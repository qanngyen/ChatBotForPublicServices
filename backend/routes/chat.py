import json

from flask import Blueprint, Response, current_app, request, stream_with_context

from schemas.chat import ChatRequest
from services.chat_service import stream_reply
from services.conversation_service import start_turn
from ai.embedding_contract import EmbeddingServiceError

chat_bp = Blueprint("chat", __name__)


@chat_bp.post("/chat")
def chat():
    payload = ChatRequest.model_validate(request.get_json(silent=True))
    conversation, assistant, history = start_turn(payload)

    def events():
        try:
            for event in stream_reply(payload, conversation, assistant, history):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except EmbeddingServiceError as error:
            yield f"data: {json.dumps({'error': str(error)}, ensure_ascii=False)}\n\n"
        except Exception:
            current_app.logger.exception("Không thể hoàn tất câu trả lời")
            yield f"data: {json.dumps({'error': 'Không thể tạo câu trả lời. Kiểm tra cấu hình model/embedding và log backend.'}, ensure_ascii=False)}\n\n"

    return Response(stream_with_context(events()), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
