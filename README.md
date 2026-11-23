# Chatbot tra cứu dịch vụ công với RAG

React/TypeScript, Flask và PostgreSQL chạy local. Google Colab chạy **ViLegalBERT, chọn đoạn và xử lý bóc tách đề xuất**. Tài liệu gốc đang lưu local; Google Drive là tích hợp tùy chọn, tạm tắt.

## Trạng thái thực tế

| Đã có | Chưa có |
|---|---|
| Upload, trích xuất văn bản, chia đoạn, tạo vector | OCR cho PDF scan |
| Danh mục thủ tục, phạm vi nguồn, bước và hồ sơ | Tự tạo danh mục thủ tục đầy đủ từ tài liệu |
| API `/v1/extract` trên Colab, nháp có nguồn và duyệt/từ chối | Model ViLegalBERT đã fine-tune để bóc tách các trường |
| Màn hình quản lý gộp thủ tục/tài liệu; bắt buộc file khi tạo mới | OCR và bóc tách đã được đánh giá trên dữ liệu thật |
| Trả lời theo nguồn, stream SSE, lịch sử riêng | pgvector/ANN và hàng đợi xử lý nền |

**Colab cung cấp `/v1/info`, `/v1/embeddings`, `/v1/extract`.** Cần chạy ô API bóc tách mới trong [notebook](colab/ViLegalBERT_Colab_API.ipynb); runtime Colab cũ không tự cập nhật khi sửa repo local. Endpoint local `/api/procedures/{id}/extract` chỉ điều phối RPC, kiểm tra nguồn trả về và lưu nháp, không chạy bộ bóc tách dự phòng ở local.

ViLegalBERT chọn đoạn theo ngữ nghĩa; hậu xử lý cấu trúc cũng chạy trên Colab để đưa những trường nhận diện được vào form. Checkpoint chưa được fine-tune bóc tách trường, nên đề xuất cần người dùng đối chiếu, chỉnh sửa và duyệt.

## Luồng hiện tại

Form tạo thủ tục lấy mã đề xuất từ `GET /api/procedures/next-code` (cán bộ). Hệ thống đọc thủ tục có `created_at` mới nhất, kể cả chưa công bố, rồi tăng hậu tố số (`TT-009 → TT-010`) hoặc chữ Latin (`TT-Z → TT-AA`, `TT-AZ → TT-BA`, giữ kiểu chữ thường nếu có). Mã đầu tiên là `TTHC-0001`; mã kết thúc bằng dấu phân cách được nối `001`. Mã trùng được bỏ qua. Người dùng có thể sửa mã trước khi lưu; mỗi lần mở form đọc lại dữ liệu, không đặt chỗ hay tăng mã chỉ vì mở form. Nếu có người tạo đồng thời, kiểm tra mã duy nhất khi lưu vẫn ngăn trùng và báo lỗi để sửa mã.

Nút **Tổng hợp thông tin** cạnh micro mở bản tổng hợp của thủ tục đã xác định, hoặc cho chọn thủ tục đang công bố. API `GET /api/procedures/{id}/summary` tìm nguồn trong phạm vi thủ tục rồi trả giải thích, trích đoạn điều kiện, các bước có cấu trúc và lệ phí. Các bước hiển thị dạng bảng; mỗi dữ kiện có link nguồn. Chỉ dùng tài liệu còn hiệu lực và đang bật, không lấy bản nháp chưa duyệt. Điều kiện hiện là trích nguyên đoạn có tiêu đề điều kiện/yêu cầu thực hiện; mục thiếu dữ liệu được ghi rõ. Chức năng này đọc dữ liệu, không tạo tin nhắn mới trong lịch sử và không cần thêm API model trên Colab.

Biểu tượng chatbot dùng `frontend/public/quoc-huy.svg`, nguồn [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Emblem_of_Vietnam.svg). Tin nhắn không hiển thị nhãn tên người gửi.

Màu chủ đạo xanh navy/xanh dương; nền trống đồng trang trí mờ, câu hỏi bên phải và trả lời bên trái. Ảnh nền lưu tại `frontend/public/trong-dong.png`, tham khảo [họa tiết trống đồng](https://3axis.co/trống-đồng-trống-đồng-vector-cdr-file/91jddm81/).

Giao diện tối giản: mở vào lời chào và ô chat; nút góc trái bật/tắt lịch sử, nút Công cụ góc phải mở Quản lý thủ tục (cán bộ), Đổi mật khẩu và Đăng xuất. Micro trong ô chat là vị trí dự kiến cho speech-to-text, hiện chưa khả dụng; nguồn mở khi bấm trích dẫn. Quản lý hiển thị danh sách trước, form chỉ mở bằng nút. Các vùng nội dung chỉ cuộn khi vượt khung, cửa sổ nhập liệu giới hạn theo chiều cao màn hình.

```mermaid
flowchart TD
    A[Tạo thủ tục trong màn hình quản lý] --> B[Upload tài liệu bắt buộc]
    B --> C[Local trích xuất và chia đoạn]
    C --> D[Colab tạo embedding]
    D --> E[Lưu tệp local và dữ liệu PostgreSQL]
    E --> F[API extract trên Colab chọn đoạn và bóc tách]
    F --> G[Nhân sự đối chiếu, sửa và duyệt]
    G --> H[Áp dụng nguồn và dữ kiện vào thủ tục]
    Q[Câu hỏi của người dân] --> R[Xác định thủ tục từ catalog hoặc ngữ cảnh]
    R -->|Chưa rõ| S[Hỏi lại]
    R -->|Đã xác định| T[Lọc nguồn của thủ tục]
    H --> T
    T --> U[BM25 và cosine; hợp nhất RRF]
    U --> V[Ghép câu trả lời có nguồn; stream và lưu lịch sử]
```

Người dân đăng nhập vào Chat; cán bộ có Chat và **Quản lý thủ tục**, không có màn hình Kho tài liệu riêng. Quản lý bắt đầu bằng danh sách thư mục; mở thủ tục mới xem chi tiết ở chế độ đọc. Tạo mới, sửa, thêm tài liệu, duyệt và xóa được mở bằng các nút riêng, không trình bày form sẵn trên trang danh sách. Form tạo mới gồm mã/tên và file bắt buộc. File được gắn với thủ tục qua `procedure_uploads`; thủ tục mới chưa công bố cho đến khi duyệt. Tài liệu và bản nháp nằm trong các mục của thủ tục tương ứng.

Nếu đã lưu được file nhưng Colab bóc tách lỗi, API trả 202 kèm `extraction_error`; thủ tục chưa công bố và file vẫn còn để thử lại. Không có nháp giả hay fallback ở local. Bản nháp mới chưa duyệt không tự thêm nguồn vào phạm vi tra cứu.

## Cấu trúc code

| Vị trí | Trách nhiệm |
|---|---|
| `backend/routes/`, `backend/schemas/` | HTTP/SSE, phân quyền endpoint, kiểm tra đầu vào |
| `backend/services/` | Nghiệp vụ nhập tài liệu, thủ tục, bản nháp, chat, tài khoản |
| `backend/ingestion/` | Đọc tệp, làm sạch và chia đoạn; không chạy model hoặc bóc tách trường |
| `backend/ai/` | Client Colab, hợp đồng embedding, chọn đoạn, cosine, prompt tùy chọn |
| `backend/models/`, `backend/repositories/` | Schema và truy cập database |
| `backend/migrations/` | Lịch sử schema; giữ để nâng cấp database hiện có |
| `frontend/src/pages/` | Các màn hình chính |
| `frontend/src/hooks/` | State và thao tác biên tập thủ tục/bản nháp |
| `frontend/src/components/` | Form, đối chiếu nguồn, đăng nhập và chat |
| `frontend/src/services/`, `frontend/src/types/` | HTTP/SSE, tạo payload và hợp đồng TypeScript |
| `colab/` | Notebook nối tiếp, API embedding và bộ bóc tách chạy trên Colab |
| `scripts/`, `evals/` | Công cụ vận hành, smoke test và baseline mô phỏng |
| `data/raw/` | Tệp nguồn local, Git bỏ qua |

Chi tiết trách nhiệm, database và luồng lỗi: [quy trình hệ thống](docs/QUY_TRINH_HE_THONG.md).

## Cấu hình

| File riêng tư | Nội dung |
|---|---|
| `backend/.env` | `DATABASE_URL`, origin, lưu tài liệu, phiên, retrieval |
| `backend/.env.colab` | `EMBEDDING_*`, `ANSWER_MODE` |

Với cấu hình model, ưu tiên **biến môi trường tiến trình → `.env.colab` → `.env`**. Database và đăng nhập không bị ghi đè bởi `.env.colab`. Sau mỗi lần sửa file cấu hình, dừng và chạy lại backend.

```dotenv
# backend/.env — luồng hiện tại
LOCAL_DOCUMENTS_ENABLED=true
GOOGLE_DRIVE_FOLDER_ID=
```

Colab: copy cấu hình thật từ ô cuối notebook vào `.env.colab`, gồm provider `colab_http`, URL có `/v1`, API key, model `ntphuc149/ViLegalBERT`, profile ID và dimensions 768. Không tự đoán profile, không ghi khóa vào `.example`.

## Chạy trên Windows

Yêu cầu: Python 3.12+, Node.js 22.12+ hoặc 24, PostgreSQL và API Colab đang chạy. Ví dụ dưới dùng **PowerShell**, bắt đầu tại gốc repo. Trong Git Bash, thay đường dẫn executable bằng `./.venv/Scripts/python.exe`.

### Cài đặt lần đầu

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
if (!(Test-Path backend/.env)) { Copy-Item .env.example backend/.env }
if (!(Test-Path backend/.env.colab)) { Copy-Item backend/.env.colab.example backend/.env.colab }
```

Sửa `DATABASE_URL` trong `.env` theo PostgreSQL của bạn, điền cấu hình thật từ Colab. File mẫu dùng SQLite để có thể khởi động khi chưa cấu hình; ứng dụng không tự chọn database khác đang tồn tại trên máy.

```powershell
.\.venv\Scripts\python.exe scripts/database.py
# Chỉ dùng --create nếu database cấu hình chưa tồn tại.
cd backend
..\.venv\Scripts\python.exe -m flask --app app:create_app db upgrade
cd ..
.\.venv\Scripts\python.exe scripts/bootstrap_accounts.py
.\.venv\Scripts\python.exe scripts/check_embeddings.py
```

Bootstrap tạo `nguoidan` và `hanhchinh` nếu chưa có; mật khẩu ngẫu nhiên chỉ in lúc tạo. Chạy lại giữ mật khẩu tài khoản hiện có. Không lưu mật khẩu database local trong README.

### Terminal 1: backend

```powershell
cd backend
..\.venv\Scripts\python.exe -u -X utf8 -m flask --app app:create_app run --host 127.0.0.1 --port 5000 --no-reload
```

Lệnh này chạy từ **`backend/`**. Giữ terminal mở để theo dõi các giai đoạn và từng batch Colab. Dòng cảnh báo development server không phải lỗi khởi động.

### Terminal 2: frontend

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Mở **http://127.0.0.1:5173**. Vite proxy `/api` tới backend cổng 5000. Mỗi cổng chỉ chạy một tiến trình server của dự án.

## Kiểm thử và vận hành

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-test.txt
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe evals/run_eval.py
cd frontend
npm.cmd test
npm.cmd run build
```

Backend test dùng SQLite tạm và model giả lập. Các test adapter Drive cần thêm dependency tùy chọn `backend/requirements-drive.txt`. Eval dùng corpus mô phỏng, không kết luận độ chính xác pháp lý.

Chạy script bằng `.\.venv\Scripts\python.exe -X utf8` từ gốc repo:

| Script | Công dụng |
|---|---|
| `scripts/database.py` | Kiểm tra database cấu hình |
| `scripts/check_embeddings.py --extraction` | Kiểm tra Colab thật, embedding và API bóc tách mới |
| `scripts/reindex_embeddings.py --all` | Tạo lại vector mọi tài liệu, cả bản lưu trữ |
| `scripts/smoke_postgres.py` | Smoke test DB thật, không cần Colab |
| `scripts/smoke_colab_rag.py --base-url http://127.0.0.1:5173` | Smoke test HTTP, embedding, nháp, duyệt và chat với Colab thật |

Smoke test tự tạo/dọn dữ liệu kỹ thuật riêng. Không chạy Colab smoke khi endpoint chưa sẵn sàng. Sao lưu cần cả **PostgreSQL và `data/raw/`**.

## Giới hạn và tùy chọn giữ lại

- Embedding đang lưu JSON, cosine/BM25 chạy trong bộ nhớ trên nguồn đã lọc; không phải vector index pgvector. Có giới hạn `RETRIEVAL_MAX_CHUNKS`.
- PDF scan chưa có OCR; nhập và tạo nháp chạy đồng bộ, chưa có worker. Mỗi bản nháp chỉ xét một tập đoạn được chọn, không bảo đảm đầy đủ nội dung văn bản.
- `ANSWER_MODE=extractive` ghép dữ kiện đã biên tập và trích đoạn. Adapter LLM, `sentence_transformers`, `local_http` được giữ để tương thích nhưng không phải cấu hình ViLegalBERT hiện tại.
- Google Drive giữ như tích hợp tùy chọn; không cần kết nối để dùng local. Xem [hướng dẫn Drive](docs/GOOGLE_DRIVE.md) khi làm phần này sau.
- Colab phụ thuộc runtime. Đổi URL/key cùng profile thì chỉ cần restart backend; đổi profile/model cần reindex. Không có fallback model âm thầm.

Tài liệu: [quy trình](docs/QUY_TRINH_HE_THONG.md), [API](docs/api.md), [tài khoản](docs/accounts.md), [Colab](colab/README.md), [UAT](docs/UAT.md).
