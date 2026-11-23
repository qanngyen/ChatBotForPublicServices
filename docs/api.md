# Hợp đồng API hiện tại

API local: `http://127.0.0.1:5000/api`. Frontend dùng `/api` qua Vite proxy. Ngoại trừ health/ready và login/register, cần cookie đăng nhập. POST/PUT/PATCH/DELETE đã đăng nhập cần `X-CSRF-Token`.

## 1. Backend Flask local

| Method | Đường dẫn sau `/api` | Quyền và chức năng |
|---|---|---|
| GET | `/health` | Công khai; tiến trình và cấu hình, không gọi model |
| GET | `/ready` | Công khai; database/schema, gồm bảng bản nháp |
| POST | `/auth/login`, `/auth/register` | Đăng nhập/đăng ký citizen |
| GET | `/auth/me` | Tài khoản và CSRF hiện tại |
| POST | `/auth/logout`, `/auth/password` | Đăng xuất/đổi mật khẩu |
| GET | `/documents/facets` | Địa bàn tài liệu/thủ tục active |
| GET | `/documents/{id}/file` | Citizen chỉ mở file active thuộc thủ tục công bố; staff mở cả file chưa duyệt/archived |
| GET/POST | `/documents` | Staff liệt kê hoặc nhập tài liệu |
| GET | `/documents/storage` | Staff xem cấu hình nơi lưu; authorized chỉ phản ánh file token tồn tại, không kiểm tra quyền Google thực tế |
| GET | `/documents/{id}`, `/documents/{id}/chunks` | Staff xem metadata/chunk |
| PATCH | `/documents/{id}` | Staff đổi active/archived |
| DELETE | `/documents/{id}` | Staff xóa bản ghi/chunk; giữ tệp gốc |
| POST | `/documents/{id}/reindex` | Staff tạo lại vector của chunk hiện có |
| GET | `/procedures` | Citizen xem active; staff xem cả archived |
| POST | `/procedures` | Staff tạo từ tài liệu nguồn đã có; từ chối nếu không có documents |
| POST | `/procedures/import` | Staff tạo mới kèm file bắt buộc và gọi Colab bóc tách |
| GET/POST | `/procedures/{id}/documents` | Staff xem tài liệu của thủ tục hoặc upload bổ sung và bóc tách |
| GET/PUT/DELETE | `/procedures/{id}` | Staff xem/thay thế cấu hình/xóa thủ tục |
| POST | `/procedures/resolve` | Nhận diện thủ tục, chưa tìm chunk/vector |
| POST | `/procedures/{id}/extract` | Staff gọi Colab bóc tách tài liệu đã lưu rồi lưu bản nháp |
| GET | `/procedure-drafts` | Staff xem pending, lọc `procedure_id` tùy chọn |
| GET/PUT | `/procedure-drafts/{id}` | Staff xem/lưu sửa nháp |
| POST | `/procedure-drafts/{id}/approve` | Staff duyệt và áp dụng payload đã sửa |
| POST | `/procedure-drafts/{id}/reject` | Staff từ chối; trả 204 |
| GET | `/embeddings/status` | Staff xem cấu hình và số chunk khớp profile, không gọi Colab |
| POST | `/embeddings/check` | Staff kiểm tra Colab thật và vector thử |
| POST | `/search` | Truy xuất nguồn sau khi nhận diện thủ tục |
| POST | `/chat` | Trả SSE và lưu turn |
| GET | `/conversations`, `/conversations/{id}` | Chỉ hội thoại của mình |
| DELETE | `/conversations/{id}` | Xóa hội thoại của mình, chặn nếu đang pending |

Danh sách tài liệu/thủ tục/hội thoại/chunk và nháp dùng `limit` mặc định 50 (1–100), `offset` từ 0. Danh sách nháp trả `drafts`, không có tổng số.

## 2. Nhập tài liệu

JSON tối thiểu trong chế độ local:

```json
{"title":"Tên tài liệu","content":"Nội dung nguyên văn"}
```

Metadata tùy chọn: `source_url`, `procedure_code`, `jurisdiction`, `issuer`, `category`, `version`, `effective_from`, `effective_until`. Ngày dùng ISO `YYYY-MM-DD`, có thể null. `source_url` là URL tham chiếu, không được tải/crawl tự động.

Multipart gửi `file` và chuỗi JSON `metadata`, không có trường content. Giới hạn request 16 MB, văn bản 2 triệu ký tự, PDF 1.000 trang. Tài liệu trùng đã lưu trả 200/created=false, mới trả 201/created=true; response chứa document và chunk_count.

Local trả `file_url=/api/documents/{id}/file`, `google_file_url=null`. Khi bật managed Drive sau này, backend tự tạo link Drive; không yêu cầu nhập link thủ công trên UI hiện tại. API cũ vẫn hỗ trợ tham chiếu Drive hợp lệ khi không bật local/managed storage để tương thích dữ liệu cũ.

## 3. Thủ tục và bản nháp

Luồng tạo mới trên UI dùng multipart `POST /procedures/import`:

- `file`: bắt buộc, cùng các giới hạn upload tài liệu.
- `procedure`: JSON code/name/aliases/description/jurisdiction; không nhận trạng thái active từ client.
- `metadata`: JSON tùy chọn cho tài liệu; title mặc định theo tên thủ tục.

Trả 201 với procedure/document/draft/extraction_error=null khi thành công. Procedure lưu ở trạng thái archived/chưa công bố; proposal.status=active để cán bộ duyệt. Nếu file đã lưu nhưng Colab chưa có API hoặc lỗi phân tích, trả 202 với draft=null, extraction_error và file gắn với thủ tục; có thể thử lại bằng `/procedures/{id}/extract`. File hỏng hoặc không có file không tạo thủ tục rỗng.

POST `/procedures/{id}/documents` nhận multipart file/metadata, bổ sung file cho đúng thủ tục và gọi phân tích. GET trả tài liệu upload, tài liệu đã gắn nguồn và tài liệu liên quan tới nháp của thủ tục; các file upload chưa duyệt không tự trở thành nguồn tra cứu.

`POST /procedures` và `PUT /procedures/{id}` nhận `ProcedureInput`. PUT thay thế toàn bộ cấu hình, không phải PATCH. Không gửi nguyên response GET: trường chỉ đọc như id/title trong phần tử con phải được bỏ.

| Nhóm | Các trường chính |
|---|---|
| Nhận diện | code, name, aliases, description, jurisdiction, status |
| documents | document_id, chunk_ids, role; null/bỏ chunk_ids là toàn bộ, [] không hợp lệ khi lưu chính thức |
| steps | step_number, name, description, responsible_agency, processing_time, source_document_id, source_chunk_id |
| requirements | name, description, quantity, document_format, is_required, notes, display_order, source_document_id, source_chunk_id |
| Thông tin giải quyết | processing_agency, receiving_agency, processing_time, fee, submission_methods, result_description, details_source_document_id |

Số bước phải dương và duy nhất. Nguồn phải thuộc tài liệu và phạm vi chunk được gắn với đúng thủ tục. Thông tin giải quyết có nội dung cần details_source_document_id. Mã trùng trả 409.

Tạo nháp:

```http
POST /api/procedures/PROCEDURE_UUID/extract
Content-Type: application/json

{"document_id":"DOCUMENT_UUID"}
```

Response 201 chứa `draft`: id, procedure_id, document_id, status, method, proposal, evidence, warnings, created_at. `evidence` gồm chunks nguyên văn và các nhóm candidates được xếp hạng. Nháp mới có method=`vilegalbert_embeddings_structure_v1`, xử lý chọn đoạn và hậu xử lý cấu trúc trên Colab. Nháp cũ có thể giữ method lịch sử khác, không tự bị chuyển đổi.

`PUT /procedure-drafts/{id}` nhận proposal đầy đủ; is_required có thể null và giữ pending. `POST .../approve` nhận ProcedureInput đầy đủ, is_required phải boolean. Người duyệt gửi lại cả các mục muốn giữ vì payload thay thế cấu hình. Nếu nháp đã xử lý hoặc thủ tục khác fingerprint gốc, trả 409. Validation lỗi không công bố nội dung; lưu nháp chỉ kiểm tra cấu trúc, các quan hệ nguồn được kiểm tra khi áp dụng.

## 4. Truy xuất và SSE

```json
{"message":"Hồ sơ của thủ tục…","conversation_id":null,"procedure_id":null,"jurisdiction":null,"as_of":null}
```

`/search` dùng message/procedure_id/jurisdiction/as_of; trả status matched/ambiguous/not_found, procedure, candidates, sources. Sources có source_url (local hoặc Drive), google_file_url nullable, chunk/document/procedure ID, content, title, page_number, section, content_kind và metadata phạm vi. Điểm RRF không phải xác suất đúng.

`/chat` chỉ dùng hội thoại thuộc người đăng nhập. Lịch sử lấy từ server. SSE lần lượt gửi metadata turn, kết quả nhận diện, sources, answer_data, các delta, saved rồi `[DONE]`:

```text
data: {"conversation_id":1,"message_id":2,"mode":"extractive"}

data: {"procedure":null,"procedure_candidates":[],"resolution_status":"not_found"}

data: {"sources":[]}

data: {"answer_data":{"resolution_status":"not_found","candidates":[]}}

data: {"delta":"Bạn hãy cung cấp tên hoặc mã thủ tục…"}

data: {"saved":true,"message_id":2}

data: [DONE]
```

Lỗi trong stream gửi event error rồi đóng, không gửi DONE; message được lưu interrupted. Lỗi trước stream trả HTTP/JSON. 401/403 là phiên/quyền; 400 validation; 404 không tồn tại hoặc không thuộc chủ; 409 xung đột. Lỗi dịch vụ embedding báo rõ, không âm thầm fallback.

## 5. API trên Colab — khác với API local

Base URL cấu hình bằng `EMBEDDING_BASE_URL`, thường kết thúc `/v1`.

| Method | Đường dẫn | Chức năng |
|---|---|---|
| GET | `/v1/info` | Model/profile/profile_id |
| POST | `/v1/embeddings` | Tạo vector cho input, input_type=query/document |
| POST | `/v1/extract` | Chọn đoạn, xếp hạng theo trường và tách cấu trúc đề xuất trên Colab |

Cả ba cần `Authorization: Bearer <EMBEDDING_API_KEY>`. `/v1/extract` nhận contract=`procedure-extraction-v1`, model/profile_id, tên/aliases thủ tục, document_id và các chunk (id/position/content/section/embedding). Vector đã lưu có thể được dùng lại khi cùng profile; nếu không có vector, Colab tạo lại.

Kết quả gồm selected_chunk_ids, steps, requirements, details, groups, warnings và contract/model/profile. Local kiểm tra phiên bản, profile, ID thuộc nguồn đã gửi và các tên/mô tả có trong nguồn trước khi lưu. 404 được báo là notebook chưa có API mới; không có fallback local. ViLegalBERT vẫn là encoder, chưa phải head bóc tách fine-tune. Chi tiết notebook: [Colab](../colab/README.md).
