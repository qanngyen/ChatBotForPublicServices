# Library AI Chatbot

Web chatbot AI: backend Flask + frontend web, gọi LLM qua một service duy nhất.

## Cấu trúc nhanh
| Thư mục | Vai trò |
|---|---|
| `backend/routes/` | Nhận request, trả response (không chứa logic) |
| `backend/services/` | Logic nghiệp vụ: `chat_service`, `llm_service`, `retrieval_service` |
| `backend/ai/` | Prompt, embedding, vector store |
| `backend/models/` | Bảng database |
| `backend/schemas/` | Validate dữ liệu vào/ra API |
| `frontend/` | Giao diện web |
| `data/` | Dữ liệu nguồn dùng chung |
| `evals/` | Đo chất lượng chatbot |
| `docs/` | Kiến trúc, API, quyết định thiết kế |

## Chạy backend
```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy ..\.env.example .env      # rồi điền LLM_API_KEY
flask --app app run --debug
```
Kiểm tra: mở http://127.0.0.1:5000/api/health

## Chạy test
```bash
cd backend
pytest -q
```

## 3 quy tắc của nhóm
1. Route mỏng, service dày. (Viết xử lý logic trong route ít, ưu tiên chỉ nhân đầu vào và đầu ra - Service thì xử lý nhiều logic)
2. Mọi lệnh gọi LLM đi qua `services/llm_service.py`. 
3. Prompt là file trong `backend/ai/prompts/`, không viết cứng trong code.
# ChatBotForPublicServices
