# ViLegalBERT và API phân tích trên Colab

Colab chạy model và các xử lý tạo đề xuất; local giữ giao diện, đọc/chia văn bản từ file, database, validation và duyệt. API gồm:

| Endpoint | Công việc |
|---|---|
| GET `/v1/info` | Profile model/encoder |
| POST `/v1/embeddings` | Embedding tài liệu/câu hỏi |
| POST `/v1/extract` | Chọn đoạn theo thủ tục/từng mục và bóc tách đề xuất có nguồn |

**Cần cập nhật runtime Colab:** sửa repo local không thay đổi notebook đang chạy trên Google.

## Đang có notebook HF và API cũ: chỉ thêm một ô

1. Mở [ViLegalBERT_Colab_API.ipynb](ViLegalBERT_Colab_API.ipynb) trong repo.
2. Tìm **Ô nối tiếp 4 — API bóc tách chạy trên Colab**, code bắt đầu bằng `# COLAB_EXTRACTION_CELL`.
3. Chép toàn bộ ô code này xuống dưới phần API trong notebook Colab đang chạy và chạy nó. Ô dùng lại `app`, `embed_texts`, `profile`, `profile_id`, `check_key`, `model_lock` đã có. Không login lại, không tải model hay đổi API key.
4. Chờ dòng `Colab extraction API ready: POST /v1/extract`.
5. Giữ notebook/runtime hoạt động; quay lại UI tạo thủ tục kèm file hoặc thử bóc tách lại file đã lưu.

Kiểm tra cả embedding và API mới từ gốc repo, Git Bash:

```bash
./.venv/Scripts/python.exe scripts/check_embeddings.py --extraction
```

Lệnh chỉ gửi văn bản kiểm tra, không tạo/sửa dữ liệu trong database. Nếu báo thiếu `/v1/extract`, ô mới chưa được chạy trên đúng app/runtime Colab.

Nếu biến app/model không còn vì runtime đã reset, cần chạy phần HF và các ô trước đó trước. Nếu code hiện có đã bị sửa tên biến, dùng đúng sáu ô trong file repo thay vì chỉ ô bổ sung.

## Khởi động từ phần model HF đang nạp

Notebook trong repo gồm **6 ô nối tiếp** đặt trong cùng notebook/runtime phía dưới code tạo model/tokenizer:

| Ô | Công việc |
|---|---|
| 1 | Kiểm tra model/tokenizer, cài thư viện API bổ sung |
| 2 | Hàm encode từ encoder đang nạp và profile |
| 3 | FastAPI, API key, info và embeddings |
| 4 | Đăng ký API extract; chọn đoạn và hậu xử lý đều ở Colab |
| 5 | Uvicorn cổng 8000, ngrok HTTPS |
| 6 | Kiểm tra embedding và in cấu hình local |

Ô model không gọi lại HF hoặc thay tokenizer. Ô extract được nhúng từ `colab/procedure_extraction.py`; file Python này cũng dùng cho server độc lập và kiểm thử. Không cần upload file Python riêng nếu chép ô đã nhúng.

Lưu cấu hình ô cuối vào **backend/.env.colab**, không phải .example; restart backend nếu URL/key/profile đổi. Chạy lại ô 3 có thể đổi API key. Ngrok không tự nạp model, cập nhật endpoint hay giữ Colab chạy liên tục.

## Hợp đồng extract

Header dùng cùng `Authorization: Bearer <API_KEY>` như embedding. Request chứa:

- contract=`procedure-extraction-v1`, model và profile_id đúng runtime;
- procedure.name/aliases, document_id;
- chunks có id/position/content/section và embedding tùy chọn. Chỉ tái sử dụng vector của đúng profile; Colab kiểm tra kích thước/hữu hạn và chuẩn hóa.

Colab tạo vector cho tên thủ tục và sáu nhóm trường, chọn đoạn bằng cosine và thêm lân cận, sau đó tách các dòng rõ cấu trúc. Trả selected_chunk_ids, steps, requirements, details, groups và warnings cùng contract/model/profile. Local chỉ kiểm tra ID/quote/contract rồi ghép dữ liệu cũ và lưu nháp.

Không có LLM mới hoặc đầu bóc tách được fine-tune trong thay đổi này. ViLegalBERT hiện là encoder; cấu trúc nguồn không rõ có thể khiến một số trường trống. Người dùng cần đối chiếu và duyệt, không được coi đề xuất là dữ kiện đã xác minh.

## Lỗi thường gặp

| Lỗi | Xử lý |
|---|---|
| Local báo chưa có `/v1/extract` | Chép/chạy ô 4 mới trong đúng runtime chứa app |
| API key bị từ chối | Đồng bộ khóa runtime vào .env.colab và restart BE |
| Profile không khớp | Đồng bộ cấu hình, reindex nếu pipeline/model đổi |
| Ngrok cần token/domain | Dùng đúng authtoken và dev domain trong dashboard ngrok |
| Timeout | Kiểm tra runtime/URL; file đã lưu vẫn có thể bóc tách lại từ thủ tục |

Server độc lập: upload `embedding_server.py`, `procedure_extraction.py`, `requirements.txt` cùng thư mục trên runtime. `create_app(encoder, key)` đăng ký cả ba endpoint. Model/tokenizer của cách chạy độc lập có thể tạo profile khác notebook hiện có; kiểm tra/reindex khi chuyển cách chạy.
