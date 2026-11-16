# ViLegalBERT trên Google Colab

Máy local chạy Flask, React và PostgreSQL; Colab chỉ tạo embedding bằng `ntphuc149/ViLegalBERT`. Không cần Torch/Transformers hay trọng số BERT ở local. Kiến trúc đầy đủ và cách chạy ứng dụng nằm trong [README chính](../README.md).

## Cách dùng với notebook Hugging Face hiện có

Giữ phần code Hugging Face của bạn đã tạo `model` và `tokenizer`. Mở [ViLegalBERT_Colab_API.ipynb](ViLegalBERT_Colab_API.ipynb), chép các ô nối tiếp xuống dưới phần đó **trong cùng notebook và runtime**. Không chạy notebook nối tiếp độc lập.

| Ô nối tiếp | Công việc |
|---|---|
| 1 | Kiểm tra biến đã tồn tại; cài PyVi, FastAPI, uvicorn, pyngrok |
| 2 | Dùng encoder/tokenizer đang nạp; tạo vector và fingerprint pipeline |
| 3 | Tạo API key riêng, mở hợp đồng `/v1/info` và `/v1/embeddings` |
| 4 | Chạy API cổng 8000, mở HTTPS bằng ngrok |
| 5 | Kiểm tra API và in cấu hình để lưu tại máy local |

Các ô nối tiếp không gọi `login()` hay tải lại model/tokenizer, không cài lại Torch/Transformers. Chạy lần lượt; thay runtime phải chạy lại phần model phía trên trước.

Ô cuối có API key thật: tự lưu các dòng đó vào **`backend/.env.colab`**, không lưu vào `.example`, không chia sẻ output. Giữ nguyên `backend/.env` chứa database/tài khoản. Khởi động lại backend sau khi sửa cấu hình.

## Hợp đồng và tính nhất quán

Backend gửi `Authorization: Bearer <API_KEY>`; trình duyệt không nhận khóa này.

- `GET /v1/info`: model, profile và profile ID.
- `POST /v1/embeddings`: model, profile ID, danh sách `input`, `input_type` là `query` hoặc `document`; trả vector cùng model/profile/dimensions.
- Pipeline: chuẩn hóa NFC/khoảng trắng → PyVi → tokenizer đang nạp → cửa sổ token → encoder → masked mean pooling → vector chuẩn hóa.
- Profile ghi model/tokenizer revision hoặc hash trạng thái đang nạp, thông số pipeline và phiên bản thư viện. Backend kiểm tra profile SHA-256, model và kích thước, không trộn vector khác pipeline.
- Văn bản dài được xử lý bằng nhiều cửa sổ, không chỉ cắt lấy phần đầu. API vẫn giới hạn kích thước đầu vào/batch.

Định tuyến thủ tục và lọc chunk diễn ra ở local trước khi tìm vector. Nội dung chunk và câu hỏi cần embed được gửi lên Colab; database, phiên đăng nhập và mật khẩu vẫn ở local. Tệp nguồn hiện lưu local, không phụ thuộc Drive.

## Kiểm tra từ local

Từ gốc repo trong Git Bash:

```bash
./.venv/Scripts/python.exe scripts/check_embeddings.py
./.venv/Scripts/python.exe scripts/reindex_embeddings.py --all
```

Lệnh đầu kiểm tra model/profile/vector. Lệnh reindex chỉ cần khi đã có chunk và đổi profile/model, hoặc chunk chưa có embedding; `--all` gồm cả tài liệu đã lưu trữ. URL/key đổi nhưng profile không đổi thì không cần reindex.

## Lỗi thường gặp

| Lỗi | Cách xử lý |
|---|---|
| Không có `model`/`tokenizer` | Chạy các ô Hugging Face phía trên trong cùng runtime |
| Thiếu commit metadata | Ô 2 tính hash trọng số/tokenizer đang nạp; dùng bản notebook trong repo |
| Ngrok yêu cầu token | Lấy authtoken từ dashboard ngrok, không dùng HF token |
| `ERR_NGROK_15013` | Tạo dev domain tại https://dashboard.ngrok.com/domains rồi chạy lại ô 4 |
| `Authtoken already set` | Enter để dùng token đã lưu; notebook xử lý trường hợp này |
| HTTP 401/403 từ API embedding | Kiểm tra API key ở `.env.colab` và runtime hiện tại |
| Profile không khớp | Lấy cấu hình ô cuối đúng runtime, restart backend, reindex nếu profile đổi |
| Timeout/mất kết nối | Kiểm tra Colab còn chạy và URL ngrok còn đúng |

Colab là runtime theo phiên, không bảo đảm endpoint hoạt động liên tục. Giữ notebook/API chạy trong lúc UAT.

## Server độc lập — tùy chọn

`embedding_server.py` được giữ để chạy server riêng và kiểm thử hợp đồng. Đây là phương án thay thế, không cần dùng nếu đã chạy notebook nối tiếp. `requirements.txt` trong thư mục này chỉ dành cho runtime model.

Server độc lập tạo encoder mới qua `ViLegalBertEncoder(...)`, có cấu hình model/tokenizer/revision riêng, rồi `create_app(encoder, api_key)` và chạy bằng uvicorn. Nó có thể tạo profile khác notebook đang dùng; phải đồng bộ cấu hình local và reindex khi chuyển phương án. Không trộn hai profile trong một kho đang tra cứu.
