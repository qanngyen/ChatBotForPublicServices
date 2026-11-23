# Quy trình và ranh giới xử lý hiện tại

Tài liệu mô tả code trong repo, không khẳng định các dịch vụ ngoài repo đang online. Cách chạy nằm trong [README](../README.md); hợp đồng HTTP trong [API](api.md).

## 1. Thành phần và nơi chạy

| Thành phần | Nơi chạy | Nhiệm vụ |
|---|---|---|
| React/Vite | Local/trình duyệt | Người dân: Chat; cán bộ: Chat và Quản lý thủ tục gộp tài liệu |
| Flask | Local | Xác thực, điều phối RPC, kiểm tra nguồn, duyệt, truy xuất, trả lời và lưu dữ liệu |
| PostgreSQL | Local | Metadata, văn bản/chunk, vector, thủ tục, nháp, tài khoản, hội thoại |
| `data/raw/` | Local | Tệp gốc, định danh bằng checksum |
| ViLegalBERT + FastAPI | Colab | Tạo embedding, chọn đoạn, phân tích đề xuất và cung cấp model/profile |

**API `/v1/extract` đã được thêm vào code notebook, cần chạy ô mới trong runtime Colab.** Ngrok chỉ chuyển tiếp HTTPS, không tự nạp model hoặc cập nhật code từ máy local. ViLegalBERT chọn đoạn; hậu xử lý cấu trúc cũng chạy ở Colab. Checkpoint chưa được fine-tune để dự đoán trực tiếp các trường, nên cần người duyệt.

## 2. Đăng nhập

Cookie HttpOnly giữ token ngẫu nhiên, database chỉ lưu hash token. Request có thay đổi dữ liệu cần CSRF. API quản trị kiểm tra `staff`; API hội thoại kiểm tra chủ tài khoản. `citizen` được tra cứu và tải nguồn active, không được đọc bản nháp hoặc sửa kho tri thức. Chi tiết: [tài khoản](accounts.md).

## 3. Upload và lập chỉ mục

1. Cán bộ vào Quản lý thủ tục để xem danh sách dạng thư mục. Bấm Tạo thủ tục mới mới mở hộp thoại nhập mã/tên và file bắt buộc. Bấm vào thư mục để xem chi tiết chỉ đọc; sửa, thêm tài liệu, duyệt nháp và xóa đều có nút riêng.
2. UI gọi multipart `POST /api/procedures/import`; upload bổ sung dùng `/procedures/{id}/documents`. `/api/documents` vẫn giữ cho tương thích/công cụ, không còn là màn hình riêng.
3. Backend kiểm tra định dạng và giới hạn, trích xuất trang/văn bản, làm sạch, chia đoạn theo mục. Mặc định 900 ký tự/chunk, overlap 120 ký tự.
4. Checksum chống trùng tính từ văn bản/metadata, cộng folder Drive hoặc dữ liệu tệp khi lưu local. Bản trùng đã commit được tái sử dụng.
5. Backend gọi Colab `/v1/info`, kiểm tra profile; gửi chunk tới `/v1/embeddings` theo batch. Model, profile, dimensions và vector phải hợp lệ.
6. Ghi tệp local và commit `documents`/`chunks`. Vector JSON và fingerprint model lưu trong PostgreSQL, không nằm trong Colab.
7. Backend gắn file với thủ tục bằng `procedure_uploads`, giữ thủ tục mới ở trạng thái chưa công bố rồi gọi Colab `/v1/extract`. Phân tích lỗi trả 202 với thông tin lỗi và file vẫn được giữ để thử lại; không tạo nháp giả. Có nháp thì UI mở form đã điền đề xuất để cán bộ duyệt.

Giới hạn: request 16 MB, văn bản 2 triệu ký tự, PDF 1.000 trang. TXT/MD UTF-8, DOCX và PDF có văn bản được hỗ trợ; PDF scan cần OCR bên ngoài.

File và database không có transaction chung. Ghi DB lỗi sau khi ghi tệp local có thể để lại tệp chưa tham chiếu. Xóa tài liệu giữ tệp trên đĩa; API mở nguồn vẫn cần bản ghi tồn tại. Lỗi embedding trước bước lưu không tạo tài liệu/chunk dở dang.

## 4. Tạo bản nháp — xử lý đề xuất trên Colab

API điều phối **local**: `POST /api/procedures/{id}/extract`, body chứa document_id. Nó gửi request tới **Colab** `/v1/extract`, không chạy parser dự phòng ở local.

```text
Tên/aliases thủ tục
  → Colab kiểm tra contract/model/profile và vector nguồn
  → cosine lấy 12 đoạn xếp hạng đầu và các đoạn lân cận (tối đa 40)
  → embedding riêng cho sáu nhóm thông tin
  → cosine chọn tối đa 4 trích đoạn mỗi nhóm
  → hậu xử lý cấu trúc trên Colab tách các dòng rõ cấu trúc
  → local kiểm tra ID và trích đoạn, ghép dữ kiện cũ và lưu nháp
```

Sáu nhóm là trình tự, hồ sơ, thời hạn, phí, cơ quan và kết quả. Điểm cosine không phải xác suất bóc tách đúng. Các trích đoạn theo nhóm dùng để người duyệt đối chiếu; parser vẫn dựa trên cấu trúc các đoạn đã chọn, không phải một đầu ra NER/QA của BERT.

Bộ hậu xử lý trong Colab nhận dòng `Bước <số>`, danh sách có gạch đầu dòng/đánh số trong mục hồ sơ và một số nhãn có dấu `:`. Số lượng/hình thức chỉ lấy khi có chuỗi rõ trong nguồn. Tính bắt buộc giữ null để người duyệt xác nhận. Không suy ra đầy đủ mục thiếu; local không tự bóc tách lại nếu kết quả remote lỗi.

Bản nháp chứa đề xuất, nguyên văn nguồn, trang/mục/ID chunk, cảnh báo và fingerprint của thủ tục lúc tạo. Dữ kiện cũ được giữ; thông tin giải quyết đã có nguồn khác không bị tự trộn với nguồn mới. Quá trình này cần Colab embedding, không âm thầm chuyển sang một model khác.

### Phân chia code sau refactor

| Module | Trách nhiệm |
|---|---|
| `colab/procedure_extraction.py` | Chọn đoạn và hậu xử lý trường trên Colab, được nhúng trong ô notebook |
| `backend/ai/colab_extraction.py` | HTTP client, kiểm tra profile, phiên bản và trích đoạn trả về |
| `services/extraction_service.py` | Gọi remote, ghép dữ kiện hiện có và lưu nháp |
| `services/procedure_upload_service.py` | Tạo thủ tục kèm file, quản lý tài liệu chờ duyệt |
| `services/procedure_draft_service.py` | Snapshot, fingerprint, lưu sửa, duyệt/từ chối |
| `routes/procedure_drafts.py` | HTTP cho luồng nháp, chỉ staff |

## 5. Sửa và duyệt

- **Lưu nháp:** lưu chỉnh sửa, chưa cập nhật dữ kiện chính thức.
- **Từ chối:** đổi trạng thái thành rejected, giữ nguyên thủ tục.
- **Duyệt:** kiểm tra payload, khóa nháp/thủ tục, so fingerprint và cập nhật dữ kiện/phạm vi nguồn. Nếu thủ tục đã thay đổi, trả 409. Một bản nháp không được duyệt hai lần.
- Mỗi dữ kiện phải dẫn tài liệu đã gắn với thủ tục và chunk thuộc phạm vi được chọn. Tính bắt buộc không được để null khi duyệt.

Bản nháp lưu riêng; bảng procedure_uploads ghi quyền sở hữu file nhưng không cấp phạm vi chunk để tra cứu. Thủ tục mới chỉ xuất hiện với người dân sau khi duyệt/công bố. Chức năng sửa dữ kiện thủ tục vẫn có validation nguồn. Tài liệu đã được gắn/duyệt trước đó vẫn được tra cứu theo dữ kiện hiện có.

## 6. Tra cứu và trả lời

1. Lấy/tạo hội thoại của người đăng nhập, lưu câu hỏi và assistant pending. Mỗi hội thoại chỉ nhận một turn đang xử lý.
2. Nhận diện thủ tục từ lựa chọn trên UI hoặc catalog mã/tên/aliases. Một số câu hỏi tiếp dùng thủ tục ở câu trả lời gần nhất trong lịch sử server. Không xác định được hoặc mơ hồ thì hỏi lại, chưa tìm vector.
3. Lấy `procedure_chunks`, lọc thủ tục/tài liệu active, thời gian, địa bàn và nguồn hợp lệ. File local thiếu không được dùng làm nguồn.
4. Chạy BM25, tạo embedding câu hỏi trên Colab, tính cosine trên tập đã lọc, hợp nhất RRF. Nếu thiếu/sai profile vector thì yêu cầu reindex, không trộn pipeline.
5. Thu thập bước/hồ sơ/thông tin giải quyết có nguồn thuộc cùng phạm vi. Nếu thiếu nguồn thì báo thiếu; nguồn địa phương chưa có bộ lọc địa bàn thì hỏi làm rõ.
6. Với `extractive`, backend ghép dữ kiện đã duyệt và trích đoạn. Với `llm` tùy chọn, server LLM riêng viết phần nhận xét; dữ kiện cấu trúc và nguồn vẫn do backend ghép.
7. Stream SSE về frontend; lưu nội dung, procedure_id, answer_data và snapshot nguồn. Lỗi/ngắt stream lưu interrupted. Turn bị treo quá 10 phút có cơ chế phục hồi khi gửi lại.

## 7. Dữ liệu và nguồn

| Bảng/vị trí | Dữ liệu |
|---|---|
| `users`, `auth_sessions` | Tài khoản, vai trò, hash mật khẩu/token, phiên, CSRF |
| `documents`, `chunks` | Metadata, văn bản, vector/profile và vị trí nguồn |
| `procedures` | Mã, tên, aliases, phạm vi và thông tin giải quyết |
| `procedure_documents`, `procedure_chunks` | Tài liệu và chunk thuộc thủ tục |
| `procedure_steps`, `procedure_requirements` | Dữ kiện có nguồn dùng khi trả lời |
| `procedure_drafts` | Đề xuất pending/approved/rejected, chứng cứ và người duyệt |
| `procedure_uploads` | File của thủ tục, kể cả file chưa phân tích/duyệt thành công |
| `conversations`, `messages` | Hội thoại riêng và snapshot trả lời |
| `data/raw/<checksum>` | Tệp gốc local; tên gốc nằm trong database |

Link local `/api/documents/{id}/file` yêu cầu đăng nhập; citizen chỉ tải tài liệu active đã gắn với thủ tục công bố, không tải file upload chưa duyệt. Snapshot cũ giữ thông tin trích dẫn nhưng link có thể hết mở được khi bản ghi nguồn bị xóa. Sao lưu cần cả DB và thư mục tệp.

## 8. Vận hành và giới hạn

- `/health` chỉ kiểm tra tiến trình/cấu hình, `/ready` kiểm tra database/schema. Kiểm tra model riêng bằng `/embeddings/check` hoặc `scripts/check_embeddings.py`.
- Sửa `.env`/`.env.colab` cần restart. API key Colab có thể thay đổi khi chạy lại ô tạo API; cập nhật cả hai phía.
- Đổi URL/key cùng profile không cần reindex; đổi model/tokenizer/pooling/profile cần reindex.
- Chưa có worker, OCR, crawler, đồng bộ hiệu lực văn bản, pgvector hay đánh giá chất lượng bóc tách trên tập dữ liệu hành chính thật.
- Kiểm thử phần mềm và smoke test không chứng minh độ chính xác pháp lý hoặc tính đầy đủ của bản nháp.
