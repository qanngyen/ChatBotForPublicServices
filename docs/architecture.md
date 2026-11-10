# Kiến trúc

```
Người dùng -> frontend/hooks/useChat -> routes/chat.py -> services/chat_service.py
                                                           |- retrieval_service (RAG, sau)
                                                           |- llm_service (gọi LLM)
                                                           '- models/conversation (lưu lịch sử, sau)
```

Quyết định thiết kế:
- Giữ Flask (dự án đã có sẵn), streaming bằng SSE.
- Mọi lệnh gọi LLM đi qua `llm_service.py`.
- Prompt là file trong `backend/ai/prompts/`.
