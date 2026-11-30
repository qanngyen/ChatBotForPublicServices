# API đang sử dụng

Backend mặc định `http://127.0.0.1:5000`, tiền tố `/api`. Đăng nhập dùng cookie HttpOnly; yêu cầu thay đổi dữ liệu gửi `X-CSRF-Token` lấy từ login hoặc `/auth/me`. Danh sách có `limit` và `offset` theo giới hạn của server. Cán bộ là `staff`, người dân là `citizen`.

## Tài khoản và hội thoại

| Method | Đường dẫn | Chức năng |
|---|---|---|
| POST | `/auth/register` | Đăng ký citizen |
| POST | `/auth/login` | Đăng nhập, trả user và CSRF token |
| GET | `/auth/me` | Khôi phục phiên và token CSRF |
| POST | `/auth/password` | Đổi mật khẩu của mình |
| POST | `/auth/logout` | Thu hồi phiên |
| GET | `/conversations` | Lịch sử của mình, hỗ trợ tìm kiếm |
| GET / DELETE | `/conversations/{id}` | Đọc/xóa hội thoại của mình |
| POST | `/chat` | `{message, conversation_id?, procedure_id?, jurisdiction?, as_of?}`; stream SSE |

SSE trả metadata hội thoại, kết quả nhận diện, nguồn, dữ liệu câu trả lời, các `delta`, trạng thái lưu và `[DONE]`. Mất kết nối trước `[DONE]` không được coi là câu trả lời hoàn tất.

## Kho tài liệu — staff

| Method | Đường dẫn | Chức năng |
|---|---|---|
| GET / POST | `/documents` | Danh sách / upload kho chung |
| GET / DELETE | `/documents/{id}` | Chi tiết / xóa nguồn và vector |
| PATCH | `/documents/{id}` | `{status: active hoặc archived}` |
| GET | `/documents/{id}/chunks` | Kiểm tra các đoạn đã lập chỉ mục |
| GET | `/documents/{id}/file` | Tải nguồn; citizen chỉ đọc nguồn công bố được phép |
| POST | `/documents/{id}/reindex` | Cập nhật vector, không chia đoạn lại |
| GET | `/documents/{id}/references` | Cây tham chiếu |
| POST | `/documents/{id}/references/scan` | Quét dẫn chiếu bằng Colab |
| PUT | `/document-references/{id}` | `{target_document_id}` để chọn nguồn đích |

Upload multipart gồm `file` và `metadata` JSON. API cũng nhận JSON `{title, content, ...metadata}` cho công cụ kiểm thử. Hỗ trợ metadata số/ký hiệu, địa bàn, cơ quan ban hành, phiên bản, ngày hiệu lực và URL nguồn tùy chọn. Tệp gốc luôn lưu local. JSON có `google_file_url` cũ được kiểm tra URL; không tạo upload Drive.

## Thủ tục và bản nháp — staff

| Method | Đường dẫn | Chức năng |
|---|---|---|
| GET / POST | `/procedures` | Danh sách / tạo bằng `{name, description?}` |
| GET / PUT / DELETE | `/procedures/{id}` | Đọc / sửa / xóa thủ tục |
| GET | `/procedures/next-code` | Gợi ý mã tiếp theo |
| GET / PUT | `/procedures/{id}/sources` | Đọc / thay liên kết `{document_ids:[...]}` |
| GET | `/procedures/{id}/documents` | Danh sách nguồn liên kết |
| POST | `/procedures/{id}/extract-knowledge` | Tạo hoặc tiếp tục bóc tách |
| GET | `/procedures/{id}/extraction-job` | `{job}` gồm status, message, draft_id và completed_fields |
| GET | `/procedure-drafts` | Các bản nháp chờ duyệt |
| GET / PUT | `/procedure-drafts/{id}` | Đọc / lưu chỉnh sửa nháp |
| POST | `/procedure-drafts/{id}/approve` | Duyệt payload thủ tục đã sửa |
| POST | `/procedure-drafts/{id}/reject` | Từ chối, không công bố |

Bóc tách trả `201 {draft}` khi hoàn tất, `202 {job}` khi chờ/thử lại. Checkpoint giữ nguồn truy xuất và kết quả từng phần, không chứa API key. Trạng thái `stale` yêu cầu chạy lại với nguồn/thủ tục hiện tại. Trường quy trình mới dùng `process_description`, `process_steps=[]`.

## Tra cứu và chẩn đoán

| Method | Đường dẫn | Chức năng |
|---|---|---|
| POST | `/procedures/resolve` | Nhận diện metadata, chưa tìm chunk |
| POST | `/search` | Nhận diện rồi truy xuất có phạm vi, không sinh lời văn |
| GET | `/procedures/{id}/summary` | Tổng hợp dữ kiện thủ tục công bố |
| GET | `/documents/facets` | Địa bàn được khai báo |
| GET | `/embeddings/status` | Tình trạng profile/vector; staff |
| POST | `/embeddings/check` | Kiểm tra Colab thật; staff |
| GET | `/health` | Cấu hình dịch vụ không có khóa |
| GET | `/ready` | Khả năng đọc các bảng trong schema hiện tại |

## Lỗi

400: đầu vào/JSON không hợp lệ; 401: hết phiên; 403: thiếu quyền/CSRF; 404: không có nguồn; 409: dữ liệu/nguồn đã thay đổi; 429: quota; 502/503: RPC/model/chứng cứ không hợp lệ hoặc dịch vụ tạm lỗi. UI hiển thị `message` khi có; log có tên trường/phần/lô và số đoạn gửi, không in khóa hay toàn bộ tài liệu.

Không còn `/procedures/import`, POST `/procedures/{id}/documents`, `/procedures/{id}/extract`, `/documents/storage` hoặc API import nhiều thủ tục tự động.
# Phân tích tài liệu theo cấu trúc

Upload `POST /api/documents` giữ các trường đầu vào hiện tại. Khi pipeline bật,
response trả 202 cùng `document`, `created`, `analysis: {status, stage}`. Nguồn đã
được lưu nhưng chưa sẵn sàng cho RAG cho tới khi tác vụ completed. Tài liệu trùng
được dùng lại. Pipeline cũ trả 201/200 khi cờ tính năng tắt.

Các endpoint sau đều yêu cầu cán bộ và CSRF cho thao tác ghi:

| Method | URL | Kết quả |
| --- | --- | --- |
| GET | `/api/documents/{id}/analysis` | Trạng thái, thống kê, vùng phân loại và danh sách đề xuất; analysis=null cho tài liệu cũ |
| POST | `/api/documents/{id}/analysis/resume` | 202; tiếp tục checkpoint, lease tránh chạy trùng |
| GET | `/api/documents/{id}/elements?limit=100&offset=0` | Element nguồn theo thứ tự và metadata cấu trúc |
| PATCH | `/api/documents/{id}/candidates/{candidate_id}` | `{name, description}`; lưu review riêng, chỉ khi phân tích hoàn tất và chưa tạo thủ tục |
| POST | `/api/documents/{id}/candidates/{candidate_id}/accept` | Tạo thủ tục archived, liên kết nguồn, trả procedure_id; gọi lại không tạo trùng |

`GET /api/documents/{id}/chunks` bổ sung structure và mapping, gồm scope,
candidate_ids, procedure_ids đã được tạo, method và evidence. Không bỏ trường cũ.
Reindex dùng embedding_content nếu có. Không cho xóa tài liệu khi queued/processing.

Xem [pipeline](DOCUMENT_PIPELINE.md) về OCR, giới hạn và cách resume sau khi backend
bị dừng. Response 202 không có nghĩa quá trình phân tích/embedding đã hoàn tất.
# Chọn model LLM

Chỉ cán bộ; thao tác PUT cần CSRF như các API quản lý khác.

- `GET /api/llm/settings`: `{model}` hiện tại, không gọi nhà cung cấp.
- `GET /api/llm/models`: `{model, models: [{id, name}]}` từ API đang cấu hình.
- `PUT /api/llm/settings`: body `{model}`; xác nhận model có trong catalog rồi lưu.

Danh sách lỗi hoặc model không hợp lệ không thay đổi lựa chọn cũ. Không có API
để thay URL hoặc đọc/ghi API key trên giao diện. Lựa chọn mới dùng cho các tác vụ
tiếp theo, request/worker đang chạy giữ nguyên snapshot.
