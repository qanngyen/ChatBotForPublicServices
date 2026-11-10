# Library AI Chatbot

Web chatbot AI: backend Flask + frontend web, gọi LLM qua một service duy nhất.

## Công nghệ sử dụng

| Tầng | Công nghệ | Ghi chú |
|---|---|---|
| Backend | Flask, Flask-SQLAlchemy, Flask-Migrate, Pydantic | Streaming bằng SSE |
| Frontend | React, Vite, TypeScript, Tailwind CSS | Chạy ở cổng 5173 |
| LLM | Claude (thư viện `anthropic`) | Gọi qua `services/llm_service.py` |
| Database | SQLite (dev), PostgreSQL (chạy thật) | Đổi qua biến `DATABASE_URL` |
| RAG (giai đoạn 2) | Chroma, embedding đa ngôn ngữ hỗ trợ tiếng Việt | Chuyển pgvector khi lên PostgreSQL |
| Test | pytest (backend), Vitest (frontend) | |
| Chất lượng code | Ruff (Python), ESLint + Prettier (JS) | |
| CI | GitHub Actions | Chạy pytest khi push và mở PR |
| Triển khai (sau MVP) | Docker Compose, gunicorn, Nginx | Hosting: Railway/Render hoặc VPS |

**Lộ trình:**
1. **MVP:** Flask + React + Claude API + SQLite, chat có streaming.
2. **Giai đoạn 2:** lưu lịch sử hội thoại, RAG với Chroma, bộ `evals`.
3. **Giai đoạn 3:** PostgreSQL (+ pgvector), Docker Compose, deploy, đăng nhập.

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

## Làm việc nhóm với Git
Đọc [docs/GIT_GUIDE.md](docs/GIT_GUIDE.md) trước khi bắt đầu.

Tóm tắt: `git checkout main` → `git pull` → `git checkout -b feat/ten-viec` → code → `git add .` → `git commit` → `git push` → mở Pull Request, chọn **Quang** làm Reviewer. Quang là người merge và xử lý xung đột.

## 3 quy tắc của nhóm
1. Route mỏng, service dày. (Viết xử lý logic trong route ít, ưu tiên chỉ nhận đầu vào và đầu ra - Service thì xử lý nhiều logic)
2. Mọi lệnh gọi LLM đi qua `services/llm_service.py`.
3. Prompt là file trong `backend/ai/prompts/`, không viết cứng trong code.