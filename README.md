# Chatbot tra cứu dịch vụ công với RAG

Ứng dụng giúp người dân tra cứu thủ tục, các bước thực hiện, hồ sơ cần chuẩn bị, cơ quan xử lý, thời hạn và lệ phí từ tài liệu do nhân sự hành chính công cung cấp. Câu trả lời có nguồn để đối chiếu; thông tin chưa có trong tài liệu được ghi rõ là thiếu dữ liệu.

Kiến trúc hiện tại: **React + Flask + PostgreSQL trên máy local; ViLegalBERT trên Google Colab**. Tài liệu gốc lưu local. Google Drive tạm tắt, giữ mã tích hợp để bật lại sau.

`ntphuc149/ViLegalBERT` tạo embedding, không sinh câu trả lời như LLM. Với `ANSWER_MODE=extractive`, backend ghép dữ liệu có cấu trúc và trích đoạn có nguồn. Vector lưu dạng JSON trong PostgreSQL, tìm cosine chính xác trong bộ nhớ; chưa dùng pgvector hay chỉ mục ANN.

## 1. Luồng tổng thể

```mermaid
flowchart TD
    Staff[Nhân sự hành chính công] --> Upload[Tải tệp hoặc dán văn bản]
    Upload --> Extract[Kiểm tra, trích xuất, làm sạch, chia đoạn]
    Extract --> Embed[Colab: ViLegalBERT tạo embedding]
    Embed --> Store[Lưu tệp local; lưu metadata, chunk, vector vào PostgreSQL]
    Store --> Catalog[Gắn nguồn vào thủ tục; nhập bước và hồ sơ]
    Citizen[Người dân đặt câu hỏi] --> Auth[Xác thực và lấy lịch sử riêng]
    Auth --> Resolve[Xác định thủ tục từ mã, tên, aliases hoặc ngữ cảnh]
    Resolve -->|Chưa rõ hoặc mơ hồ| Clarify[Hỏi lại, chưa tìm vector]
    Resolve -->|Đã xác định| Scope[Lọc chunk theo thủ tục, trạng thái, địa bàn, hiệu lực]
    Catalog --> Scope
    Scope --> Retrieval[BM25 và cosine vector câu hỏi từ Colab]
    Retrieval --> Fuse[Hợp nhất RRF và lấy dữ kiện có nguồn]
    Fuse --> Reply[Trả lời có trích dẫn qua SSE]
    Reply --> History[Lưu câu trả lời và snapshot nguồn]
```

### Đăng nhập và phân quyền

| Vai trò | Quyền |
|---|---|
| `citizen` — người dân | Hỏi chatbot, mở nguồn đang hoạt động, quản lý hội thoại của mình |
| `staff` — nhân sự hành chính công | Tra cứu và quản lý tài liệu, thủ tục, bước, hồ sơ, chỉ mục |

Backend kiểm tra quyền trên API. Phiên dùng cookie HttpOnly và bảng `auth_sessions`; request thay đổi dữ liệu cần `X-CSRF-Token`. Hội thoại được kiểm tra theo chủ tài khoản, kể cả khi gọi API trực tiếp. Đăng ký trên UI chỉ tạo tài khoản người dân.

### Nhập tài liệu và lập chỉ mục

1. Nhân sự tải TXT/MD UTF-8, PDF có văn bản, DOCX hoặc dán văn bản. Giới hạn request 16 MB, nội dung trích xuất 2 triệu ký tự; PDF tối đa 1.000 trang. PDF scan cần OCR bên ngoài trước.
2. Flask kiểm tra metadata, trích xuất, làm sạch và chia chunk theo mục/trang. Mặc định chunk 900 ký tự, overlap 120 ký tự.
3. Tính checksum từ nội dung, metadata và dữ liệu tệp ở chế độ local. Bản trùng đã nhập thành công được tái sử dụng.
4. Backend gửi nội dung chunk tới Colab theo batch. Colab dùng cùng pipeline tách từ/tokenize/ViLegalBERT/pooling cho tài liệu và câu hỏi, trả vector 768 chiều. Backend kiểm tra model, profile, kích thước và chuẩn hóa vector.
5. Tệp gốc lưu tại `data/raw/<checksum>`. PostgreSQL lưu metadata, chunk, embedding và mã model/profile trong một transaction. Embedding lỗi thì không ghi tài liệu/chunk dở dang.
6. UI thông báo kết quả; terminal backend ghi giai đoạn, thời gian và tiến độ từng batch, không ghi nội dung tài liệu hoặc API key.

File local và database không có giao dịch chung: lỗi database sau khi ghi tệp có thể để lại tệp chưa được tham chiếu. Xóa bản ghi tài liệu giữ tệp gốc; API mở tệp vẫn cần bản ghi tài liệu còn tồn tại.

### Biên tập danh mục thủ tục

Upload tài liệu chưa đủ để chatbot nhận diện thủ tục. Nhân sự vào **Danh mục thủ tục**, nhập mã, tên, tên thường gọi (`aliases`), địa bàn và trạng thái; gắn tài liệu và phạm vi chunk. Để trống phạm vi nghĩa là dùng toàn bộ chunk; tài liệu chứa nhiều thủ tục nên chọn đúng các chunk tương ứng.

Sau đó nhập bước thực hiện, giấy tờ, số lượng, hình thức, điều kiện, cơ quan, thời hạn, lệ phí, cách nộp và kết quả nếu nguồn có. Mỗi bước/giấy tờ/thông tin giải quyết phải chọn tài liệu nguồn đã gắn với thủ tục, có thể chỉ rõ chunk. Đây là thao tác biên tập theo nguồn, chưa có model tự trích xuất dữ kiện thủ tục đã được kiểm chứng.

### Xử lý câu hỏi và trả lời

1. Tạo/lấy hội thoại thuộc người đang đăng nhập; lưu câu hỏi và message trả lời `pending`.
2. **Xác định thủ tục trước khi tìm chunk/vector**: ưu tiên thủ tục được chọn trên UI, sau đó mã/tên/aliases trong catalog. Câu hỏi tiếp dạng chung có thể dùng thủ tục từ câu trả lời gần nhất trong lịch sử server. Câu hỏi nêu rõ thủ tục mới sẽ chuyển ngữ cảnh.
3. Không xác định được hoặc có nhiều thủ tục phù hợp: yêu cầu làm rõ, không tìm vector toàn kho để đoán thủ tục.
4. Lấy chunk đã gắn với thủ tục; lọc trạng thái, ngày hiệu lực, địa bàn và nguồn có thể tham chiếu. File local bị thiếu không được dùng làm nguồn.
5. Chạy BM25. Khi bật `colab_http`, tạo vector câu hỏi trên Colab và tìm cosine trên tập chunk đã lọc; hợp nhất thứ hạng bằng RRF. Điểm RRF không phải xác suất đúng.
6. Lấy bước, hồ sơ và thông tin giải quyết có nguồn thuộc cùng phạm vi hợp lệ. Thiếu nguồn thì báo thiếu; nguồn địa phương mà chưa chọn địa bàn thì hỏi địa bàn trước.
7. Ghép câu trả lời và mã trích dẫn `[1]`, `[2]`… Link nguồn local là `/api/documents/<id>/file`, yêu cầu đăng nhập. URL do backend cấp, không do model tự tạo.
8. Stream về React bằng SSE; lưu nội dung, thủ tục, dữ liệu trả lời và snapshot nguồn. Lỗi/ngắt stream lưu `interrupted`. Snapshot còn trong lịch sử dù nguồn sau đó thay đổi; link có thể không mở được nếu bản ghi nguồn đã bị xóa.

## 2. Cấu trúc repo

```text
backend/
  app.py, config.py, extensions.py   Khởi tạo Flask, cấu hình, database
  routes/, schemas/                 HTTP/SSE và kiểm tra request
  services/                         Điều phối nhập tài liệu, RAG, phân quyền
  ingestion/                        Đọc, trích xuất, làm sạch, chia đoạn, index
  ai/                               Client Colab, hợp đồng embedding, cosine, prompt
  models/, repositories/            Schema SQLAlchemy và query
  migrations/                       Lịch sử Alembic, cần giữ để nâng cấp DB
  tests/                            Kiểm thử backend và tích hợp
frontend/src/
  App.tsx                           Chat, lịch sử, bộ lọc, điều hướng
  pages/, components/               Tài liệu, thủ tục, đăng nhập, tài khoản, nguồn
  services/, types/                 HTTP/CSRF, parser SSE và hợp đồng TypeScript
colab/
  ViLegalBERT_Colab_API.ipynb         Các cell nối tiếp model/tokenizer đã nạp
  embedding_server.py                Server độc lập và kiểm thử hợp đồng Colab
scripts/                            DB, tài khoản, model, reindex, smoke test
evals/                              Corpus mô phỏng và baseline offline
docs/                               API, tài khoản, UAT, Drive để sau
data/raw/                           Tệp nguồn local, không đưa vào Git
```

File `.env`, token, log, tệp nguồn, virtualenv và dependency/build được Git bỏ qua. Không đưa mật khẩu hay API key thật vào file mẫu.

## 3. Database

Ứng dụng dùng database theo `DATABASE_URL` trong `backend/.env`; không tự chuyển sang database khác chỉ vì nó có sẵn trên máy.

| Bảng | Dữ liệu |
|---|---|
| `users`, `auth_sessions` | Tài khoản, vai trò, mật khẩu hash, phiên và CSRF |
| `documents` | Tên tệp, checksum, metadata, trạng thái, hiệu lực, tham chiếu nguồn |
| `chunks` | Văn bản, vị trí, trang/mục, loại nội dung, embedding JSON, model/profile |
| `procedures` | Mã, tên, aliases, địa bàn, thông tin giải quyết |
| `procedure_documents`, `procedure_chunks` | Tài liệu và phạm vi chunk của thủ tục |
| `procedure_steps` | Bước thực hiện và tài liệu/chunk nguồn |
| `procedure_requirements` | Giấy tờ, số lượng, hình thức, điều kiện và nguồn |
| `conversations`, `messages` | Chủ hội thoại, nội dung, trạng thái, thủ tục, snapshot nguồn |

Colab chỉ tính embedding; PostgreSQL local lưu vector. Các trường Drive giữ trong schema để hỗ trợ dữ liệu cũ và tích hợp sau này. Backup cần gồm **PostgreSQL và `data/raw/`**.

## 4. Cấu hình

Giữ cấu hình riêng đã có. Khi cài mới, tạo `backend/.env` từ `.env.example` và `backend/.env.colab` từ `backend/.env.colab.example`.

| File | Nội dung |
|---|---|
| `backend/.env` | `DATABASE_URL`, origin, lưu local, phiên đăng nhập, retrieval |
| `backend/.env.colab` | Provider, URL Colab, API key, model, profile, dimensions, batch, timeout |

Với `EMBEDDING_*` và `ANSWER_MODE`, ưu tiên **biến môi trường tiến trình → `.env.colab` → `.env`**. Database và đăng nhập chỉ lấy từ biến môi trường/`.env`. Sửa cấu hình cần restart backend.

```dotenv
# backend/.env
LOCAL_DOCUMENTS_ENABLED=true
GOOGLE_DRIVE_FOLDER_ID=
```

Colab: lấy giá trị thật từ ô cuối notebook, không tự đoán profile.

```dotenv
# backend/.env.colab
EMBEDDING_PROVIDER=colab_http
EMBEDDING_BASE_URL=https://YOUR-ENDPOINT.ngrok-free.dev/v1
EMBEDDING_API_KEY=YOUR_PRIVATE_API_KEY
EMBEDDING_MODEL=ntphuc149/ViLegalBERT
EMBEDDING_PROFILE_ID=PROFILE_ID_FROM_NOTEBOOK
EMBEDDING_DIMENSIONS=768
EMBEDDING_BATCH_SIZE=8
EMBEDDING_TIMEOUT_SECONDS=120
ANSWER_MODE=extractive
```

Chi tiết: [hướng dẫn Colab](colab/README.md). Không cần Torch/Transformers hoặc trọng số BERT trên máy backend. Nội dung chunk/câu hỏi cần embedding được gửi tới Colab; database, mật khẩu và phiên người dùng ở local.

## 5. Cài đặt và chạy trên Windows

Yêu cầu: Python 3.12+, Node.js 22.12+ hoặc 24, PostgreSQL đang chạy. Lệnh dưới dùng **PowerShell**, bắt đầu từ gốc repo. Trong Git Bash, dùng đường dẫn `./.venv/Scripts/python.exe` thay cho `.\.venv\Scripts\python.exe`.

### Chuẩn bị dependency và database

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
# Chỉ tạo file nếu chưa có; giữ cấu hình hiện tại:
if (!(Test-Path backend/.env)) { Copy-Item .env.example backend/.env }
```

Sửa `DATABASE_URL` theo database, port và mật khẩu PostgreSQL của bạn. Ký tự đặc biệt trong mật khẩu cần URL-encode. Sau đó:

```powershell
.\.venv\Scripts\python.exe scripts/database.py
# Chỉ thêm --create nếu database cấu hình chưa tồn tại.
cd backend
..\.venv\Scripts\python.exe -m flask --app app:create_app db upgrade
cd ..
.\.venv\Scripts\python.exe scripts/bootstrap_accounts.py
```

Bootstrap tạo `nguoidan` và `hanhchinh` nếu chưa có, in mật khẩu ngẫu nhiên một lần; chạy lại không thay mật khẩu tài khoản đã có. Mật khẩu đã đổi trong database local không được hardcode vào repo.

### Colab

Chạy notebook model hiện có, sau đó các cell nối tiếp trong [notebook API](colab/ViLegalBERT_Colab_API.ipynb). Lưu cấu hình ô cuối vào `backend/.env.colab`, kiểm tra:

```powershell
.\.venv\Scripts\python.exe scripts/check_embeddings.py
```

### Terminal 1 — backend

```powershell
cd backend
..\.venv\Scripts\python.exe -u -X utf8 -m flask --app app:create_app run --host 127.0.0.1 --port 5000 --no-reload
```

Terminal hiển thị tiến độ nhập tài liệu, batch Colab và lỗi. Nếu muốn ghi file log, dùng lệnh thay thế sau từ `backend/` (không chạy đồng thời hai backend):

```powershell
New-Item -ItemType Directory -Force logs | Out-Null
..\.venv\Scripts\python.exe -u -X utf8 -m flask --app app:create_app run --host 127.0.0.1 --port 5000 --no-reload 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath logs/backend.log -Append
```

### Terminal 2 — frontend

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Mở **http://127.0.0.1:5173**. Vite proxy `/api` tới Flask cổng 5000. `/api/health` kiểm tra tiến trình, `/api/ready` kiểm tra database/schema; cả hai không khẳng định Colab đang hoạt động.

### Thử trên UI

1. Đăng nhập `hanhchinh`, kiểm tra Colab trong Kho tài liệu.
2. Nhập tài liệu thật và kiểm tra nội dung trích xuất.
3. Tạo thủ tục, gắn nguồn, nhập bước/hồ sơ/thông tin giải quyết.
4. Dùng trình duyệt khác hoặc cửa sổ ẩn danh đăng nhập `nguoidan`.
5. Hỏi theo tên/mã, hỏi tiếp về hồ sơ, mở trích dẫn và kiểm tra lịch sử.

Checklist: [UAT](docs/UAT.md).

## 6. Kiểm thử và công cụ vận hành

Từ gốc repo:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-test.txt
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe evals/run_eval.py
cd frontend
npm.cmd test
npm.cmd run build
```

Backend test dùng SQLite tạm và model giả lập; `backend/requirements-test.txt` chứa pytest và FastAPI cho kiểm thử hợp đồng Colab. CI chạy bộ này; hai kiểm thử adapter Drive cần thêm dependency tùy chọn `requirements-drive.txt`, nếu chưa cài sẽ được bỏ qua. Eval chỉ kiểm tra baseline trên corpus mô phỏng, không sửa database người dùng và không chứng minh độ chính xác pháp lý.

Chạy công cụ Python bên dưới bằng `.\.venv\Scripts\python.exe -X utf8` từ gốc repo:

| Công cụ | Mục đích |
|---|---|
| `scripts/database.py` | Kiểm tra DB; `--create` tạo database cấu hình nếu chưa tồn tại |
| `scripts/bootstrap_accounts.py` | Tạo hai tài khoản ban đầu, giữ mật khẩu đã có |
| `scripts/check_embeddings.py` | Kiểm tra Colab thật, profile/vector |
| `scripts/reindex_embeddings.py --all` | Tạo lại vector mọi tài liệu, gồm cả bản lưu trữ |
| `scripts/smoke_postgres.py` | Kiểm tra database thật bằng dữ liệu tạm, không cần Colab |
| `scripts/smoke_colab_rag.py --base-url http://127.0.0.1:5173` | Kiểm tra HTTP + database + Colab thật, rồi dọn dữ liệu thử |

Smoke test dùng dữ liệu kỹ thuật mô phỏng, không phải dữ liệu hành chính thật.

## 7. Cập nhật và xử lý lỗi

| Tình huống | Cách xử lý |
|---|---|
| URL/key Colab đổi, profile giữ nguyên | Sửa `.env.colab`, restart; không cần reindex |
| Model/tokenizer/pooling/profile đổi | Cập nhật profile và reindex trước khi tra cứu semantic |
| Colab lỗi/timeout | Xem log, kiểm tra runtime/endpoint/key; không có fallback model âm thầm |
| Nội dung tài liệu/chunk cần đổi | Nhập bản mới, gắn lại nguồn, lưu trữ bản cũ; reindex chỉ đổi vector |
| Upload xong nhưng chưa tìm được thủ tục | Tạo catalog và gắn tài liệu/chunk trước khi hỏi |
| Không có nguồn phù hợp | Kiểm tra trạng thái, địa bàn, hiệu lực, phạm vi chunk, tệp gốc |
| Cần chạy offline tạm | Đặt `EMBEDDING_PROVIDER=disabled` trong cấu hình có ưu tiên cao nhất; chỉ còn BM25 |

## 8. Tùy chọn và giới hạn

- **Drive:** để sau. Khi bật lại, theo [hướng dẫn Drive](docs/GOOGLE_DRIVE.md), đặt `LOCAL_DOCUMENTS_ENABLED=false` và cấu hình folder/token.
- **LLM sinh văn bản:** giữ adapter `ANSWER_MODE=llm` và prompt. Cần server Chat Completions SSE tương thích cùng `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`; backend không tự tải model. BERT hiện tại không thay thế server này. Dữ kiện cấu trúc và footer nguồn vẫn do backend ghép.
- **Provider khác:** `sentence_transformers` và `local_http` là adapter tùy chọn có kiểm thử, không dùng cho cấu hình ViLegalBERT hiện tại. Dependency model local tách ở `backend/requirements-embeddings.txt`.
- **Quy mô:** truy xuất trong bộ nhớ giới hạn bởi `RETRIEVAL_MAX_CHUNKS`; corpus lớn cần pgvector hoặc chỉ mục chuyên dụng.
- **Vận hành:** nhập đồng bộ, chưa có worker/OCR/crawler/đồng bộ hiệu lực. Colab phụ thuộc runtime. Flask/Vite dev server dùng cho phát triển; triển khai thật cần reverse proxy `/api`, HTTPS và không buffer SSE.

Tham chiếu: [API](docs/api.md), [tài khoản](docs/accounts.md), [Colab](colab/README.md), [UAT](docs/UAT.md).
