# API local

Base URL: `http://127.0.0.1:5000/api`. Cần đăng nhập bằng cookie, request thay đổi dữ liệu cần X-CSRF-Token. Kho tri thức dùng chung, hội thoại chỉ thuộc chủ tài khoản. Endpoint quản trị tài liệu/thủ tục chỉ staff được dùng; xem [tài khoản](accounts.md). `limit` mặc định 50 (1–100), `offset` từ 0 cho danh sách.

| Method | Endpoint | Chức năng |
|---|---|---|
| GET | `/health` | Tiến trình web, chế độ trả lời/embedding; không gọi model |
| GET | `/ready` | Kiểm tra kết nối/schema database, lỗi trả 503 |
| POST | `/documents` | JSON nội dung hoặc multipart file + metadata |
| GET | `/documents?limit=50&offset=0` | Danh sách và tổng số |
| GET | `/documents/facets` | Các địa bàn của tài liệu đang bật |
| GET | `/documents/storage` | Staff xem chế độ lưu local/Drive và trạng thái cấu hình |
| GET | `/documents/{id}/file` | Tải tệp nguồn local; cần đăng nhập, citizen chỉ mở tài liệu active |
| GET | `/documents/{id}` | Metadata tài liệu |
| GET | `/documents/{id}/chunks` | Nội dung chunk phân trang |
| PATCH | `/documents/{id}` | `{"status":"active"}` hoặc `archived` |
| DELETE | `/documents/{id}` | Xóa tài liệu và chunk, trả 204 |
| POST | `/documents/{id}/reindex` | Tạo lại embedding của chunk hiện có |
| POST | `/search` | Câu hỏi + bộ lọc, trả sources |
| GET/POST | `/procedures` | Liệt kê/tạo thủ tục, bước, hồ sơ và nguồn |
| GET/PUT/DELETE | `/procedures/{id}` | Chi tiết/thay thế toàn bộ/xóa thủ tục (giữ tài liệu và snapshot hội thoại) |
| POST | `/procedures/resolve` | Nhận diện thủ tục từ message; chưa truy xuất chunk/vector |
| GET | `/embeddings/status` | Staff xem cấu hình/profile và số chunk cần reindex; không gọi Colab |
| POST | `/embeddings/check` | Staff kiểm tra endpoint/profile và vector thử trên Colab; không sửa DB |
| POST | `/chat` | SSE và lưu turn |
| GET | `/conversations` | Hội thoại gần nhất, phân trang |
| GET | `/conversations/{id}` | Metadata và toàn bộ messages |
| DELETE | `/conversations/{id}` | Xóa hội thoại, 409 nếu có turn pending |

## Nhập tài liệu

```json
{
  "title":"Tên văn bản hoặc thủ tục",
  "content":"Nội dung nguyên văn...",
  "source_url":"https://example.gov.vn/van-ban",
  "jurisdiction":"Tên địa bàn",
  "issuer":"Cơ quan thực hiện",
  "procedure_code":"Mã thủ tục",
  "category":"Lĩnh vực",
  "version":"Phiên bản",
  "effective_from":"2026-01-01",
  "effective_until":null
}
```

Chế độ hiện tại `LOCAL_DOCUMENTS_ENABLED=true`: JSON cần title/content; multipart cần `file` và chuỗi JSON `metadata` có title cùng các trường tùy chọn bên trên. Không yêu cầu link Drive. Backend lưu tệp local và trả `file_url` để mở nguồn. Tối đa request 16 MB, văn bản 2 triệu ký tự, PDF 1000 trang. Hỗ trợ TXT/MD UTF-8, PDF có văn bản, DOCX; không tự tải nội dung từ source_url.

Tích hợp Drive tạm tắt. Khi bật lại chế độ managed Drive, backend tải tệp và tạo link; xem [hướng dẫn Drive](GOOGLE_DRIVE.md).

Trả `{"document":{...},"created":true}` với 201. Bản trùng nội dung+metadata trả 200 và created=false. Ngày hiệu lực do người quản lý cung cấp; null nghĩa chưa khai báo, không đồng nghĩa đã được xác minh hiệu lực.

## Truy xuất và chat

```json
{"message":"Hồ sơ cho thủ tục ...", "conversation_id":null, "procedure_id":null, "jurisdiction":null, "as_of":null}
```

`/search` dùng message/procedure_id/jurisdiction/as_of, trả status (matched/ambiguous/not_found), procedure, candidates và sources. Chỉ tìm sau khi xác định duy nhất một thủ tục. Sources có source_url (API tệp local hoặc link Drive đối với tài liệu Drive cũ), google_file_url nullable, content_kind và procedure_id ngoài metadata chunk. Điểm RRF là điểm xếp hạng, không phải xác suất đúng.

`/chat` tạo hội thoại mới nếu conversation_id=null. ID không tồn tại trả 404. Lịch sử dùng để sinh trả lời được đọc từ server; trường history cũ nếu truyền chỉ được validate và không dùng làm lịch sử chính thức.

Mỗi sự kiện SSE là một frame `data: ...\n\n`, theo thứ tự:

```text
data: {"conversation_id":1,"message_id":2,"mode":"extractive"}

data: {"procedure":{"id":"...","name":"...","code":"..."},"procedure_candidates":[],"resolution_status":"matched"}

data: {"sources":[{"citation":1,"chunk_id":"...","document_id":"...","title":"...","content":"..."}]}

data: {"answer_data":{"procedure":{},"steps":[],"requirements":[],"details":{}}}

data: {"delta":"Nội dung trả lời"}

data: {"saved":true,"message_id":2}

data: [DONE]
```

Khi lỗi trong stream: `data: {"error":"Thông báo chung"}` rồi đóng, không gửi DONE. Phần trả lời dở lưu trạng thái interrupted; frontend đánh dấu rõ. Lỗi trước stream dùng HTTP 400/404/409/500. Lỗi validation không phản chiếu nội dung đầu vào; chi tiết nội bộ ghi tại log backend.

## Cấu hình thủ tục

`POST /procedures` và `PUT /procedures/{id}` nhận code, name, aliases, jurisdiction, status, documents, steps, requirements và các trường thông tin giải quyết. PUT là thay thế toàn bộ cấu hình; mục bị bỏ khỏi payload sẽ được gỡ trong cùng transaction. Không gửi trực tiếp response GET vì có các trường chỉ đọc như id/title trong đối tượng con.

- documents: `[{"document_id":"UUID-thật","chunk_ids":["UUID-chunk-thật"],"role":"guidance"}]`; chunk_ids=null hoặc bỏ trường nghĩa là tất cả chunk của tài liệu, [] bị từ chối.
- steps: step_number>0 (duy nhất trong thủ tục), name, description, responsible_agency, processing_time, source_document_id bắt buộc và source_chunk_id tùy chọn.
- requirements: name, quantity (null hoặc >0), document_format, is_required, notes, description, display_order>=0, source_document_id và source_chunk_id tùy chọn.
- processing_agency, receiving_agency, processing_time, fee, submission_methods (list), result_description cần details_source_document_id nếu có nội dung.

Mỗi nguồn phải thuộc tài liệu đã liên kết. Chunk nguồn, nếu khai báo, phải nằm trong phạm vi chunk đã gắn thủ tục. Mã thủ tục trùng trả 409. Status dùng active/archived; có thể PUT status=archived để ngừng nhận diện mà giữ dữ liệu.
