# Chatbot RAG tra cứu thủ tục hành chính

Frontend React gọi Flask qua proxy Vite. PostgreSQL lưu tài liệu, vùng, chunk, vector, bản nháp và hội thoại. Backend tìm bằng BM25 kết hợp cosine, rồi mở rộng ngữ cảnh từ chunk mốc trước khi gửi nguyên văn cho Qwen.

## Chạy mô hình trên Colab

1. Mở [colab/RAG_Models.ipynb](colab/RAG_Models.ipynb). Dùng GPU khi muốn chạy Qwen. ViLegalBERT có thể tạo vector trên runtime CPU.
2. Thêm các Colab Secrets bên dưới và cấp quyền truy cập cho notebook.

   | Tên | Giá trị |
   | --- | --- |
   | `NGROK_AUTHTOKEN` | Token ngrok của bạn. |
   | `NGROK_DOMAIN` | Domain ngrok bạn đã có. |
   | `COLAB_API_KEY` | Chuỗi bí mật do bạn đặt, dùng chung với backend. |

3. Chạy ô cài thư viện rồi chạy ô đăng nhập Hugging Face. Mở đường dẫn hiện ra, điền mã xác thực và xác nhận bằng tài khoản có quyền tải ViLegalBERT. Chạy các ô tải ViLegalBERT, tạo API và mở tunnel. Ô cuối nạp sẵn Qwen trên GPU nếu cần bóc tách hoặc hỏi đáp.

## Chạy trên máy local

Giữ cấu hình PostgreSQL `DATABASE_URL` hiện có trong `backend/.env` và thêm:

```dotenv
COLAB_URL=https://ten-mien-cua-ban.ngrok-free.app
COLAB_API_KEY=gia-tri-giong-colab-secret
```

Với database PostgreSQL đã khởi tạo trước đây, áp dụng [migration giới hạn tên thủ tục](backend/migrations/20261129_procedure_name_length.sql) để hỗ trợ tên đến 500 ký tự.

Từ thư mục gốc repo, chạy backend trong PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\.venv\Scripts\python.exe -X utf8 -m flask --app app:create_app run --host 127.0.0.1 --port 5000
```

Mở terminal khác ở thư mục gốc và chạy frontend:

```powershell
cd frontend
npm ci
npm run dev
```

## Dùng thử

1. Đăng nhập bằng tài khoản nhân sự và tải tài liệu. Backend giữ nguyên văn, trang PDF và vị trí Điều/Khoản/Điểm, nhận diện vùng bằng quy tắc rồi chia chunk tối đa 650 ký tự. PDF thiếu lớp văn bản báo rõ trang cần OCR. ViLegalBERT tạo vector theo lô; nếu Colab bị ngắt, bấm **Tiếp tục xử lý** để bỏ qua lô đã lưu. Phần upload không gọi Qwen.
2. Tạo thủ tục bằng tên và mô tả. Mục **Tài liệu nguồn và bóc tách** mở ngay sau khi tạo. Chọn tài liệu rồi bấm **Lưu và bóc tách** để xử lý trong phạm vi đã chọn. Khi chưa có liên kết, nút **Bóc tách thông tin** tìm trong toàn bộ kho.
3. Backend lấy thêm quy định chung hoặc phần được dẫn chiếu, giữ thứ tự nguyên văn và gửi các đoạn cho Qwen. Duyệt bản nháp để lưu kết quả và trích dẫn.
4. Hỏi trong màn hình chat. Backend nhận diện tên hoặc mã thủ tục, hỏi lại khi còn nhiều ứng viên, ưu tiên nguồn đã duyệt rồi mở rộng theo câu hỏi. Nếu Qwen không sẵn sàng, câu chat vẫn hiển thị các nguồn tìm được. Nếu dịch vụ embedding bị ngắt, truy xuất chuyển sang từ khóa trên các đoạn đã lưu.

Terminal backend và đầu ra notebook hiển thị thời gian UTC+7, công việc hiện tại và số mục đã xử lý trên tổng số mục. Chat gửi kết quả qua SSE sau khi Qwen hoàn tất câu trả lời.

Kiểm thử backend với phản hồi mô hình giả lập:

```powershell
cd backend
..\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests
```
