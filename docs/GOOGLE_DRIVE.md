# Lưu tài liệu vào Google Drive

Tích hợp này đang tạm tắt. Luồng hiện tại lưu local theo [README](../README.md); chỉ thực hiện hướng dẫn này khi muốn bật Drive trở lại.

Thư mục đích: https://drive.google.com/drive/folders/1-maeRxrW_rtGMGrTBoNK8JuKCPpqjTaJ

Backend tải nguyên tệp lên thư mục này, lưu `google_file_id` và `google_file_url` vào PostgreSQL. Văn bản dán được lưu thành file UTF-8 `document.txt`. Câu trả lời trích dẫn link **từng file**, không dùng link thư mục chung. Không cần tự nhập link Drive trên UI khi đã bật chế độ này.

## Kết nối một lần trên máy local

Link chia sẻ không phải thông tin xác thực API. Cần tài khoản Google có quyền thêm file vào thư mục.

1. Mở https://console.cloud.google.com/, tạo hoặc chọn project, bật **Google Drive API** trong APIs & Services → Library.
2. Trong **Google Auth Platform**, cấu hình Branding, Audience. Nếu ứng dụng ở chế độ Testing, thêm email của bạn vào Test users. Trong Data Access thêm scope `https://www.googleapis.com/auth/drive`. Scope này cho phép truy cập Drive rộng; mã ứng dụng chỉ tải vào thư mục cấu hình và dọn file do lần nhập thất bại vừa tạo. Cần scope này để dùng thư mục có sẵn bằng ID mà không triển khai Google Picker.
3. Clients → Create client → **Desktop app**. Tải JSON, lưu thành `backend/secrets/drive-client.json`. Thư mục secrets được Git bỏ qua. Không gửi JSON/token vào chat.
4. Từ thư mục gốc dự án, trong Git Bash:

   ```bash
   ./.venv/Scripts/python.exe -m pip install -r backend/requirements-drive.txt
   ./.venv/Scripts/python.exe scripts/connect_drive.py
   ```

5. Trình duyệt mở trang Google: chọn tài khoản có quyền chỉnh sửa thư mục và cấp quyền. Script kiểm tra quyền thêm file rồi lưu `backend/secrets/drive-token.json`. Không có token thật được in ra console.
6. Khởi động lại backend, tải lại UI. Kho tài liệu hiển thị thư mục đích, tự tạo link trích dẫn khi nhập tài liệu.

Cấu hình trong `backend/.env` trước khi chạy script kết nối:

```dotenv
LOCAL_DOCUMENTS_ENABLED=false
GOOGLE_DRIVE_FOLDER_ID=1-maeRxrW_rtGMGrTBoNK8JuKCPpqjTaJ
# Tùy chọn đường dẫn tuyệt đối nếu muốn lưu token nơi khác:
# GOOGLE_DRIVE_TOKEN_FILE=D:/private/drive-token.json
```

Token hết hạn truy cập được tự refresh; nếu quyền bị thu hồi, chạy lại script. OAuth External ở chế độ Testing có thể hết hạn refresh token sau 7 ngày, cần kết nối lại. Không dùng service account cho thư mục My Drive cá nhân vì service account không có quota sở hữu file.

## Hành vi và UAT

- Kiểm tra trích xuất và embedding trước khi tải lên Drive; lỗi không tạo bản ghi dùng để trả lời.
- Tải cùng nội dung/metadata vào cùng thư mục sẽ không tạo thêm bản trùng khi đã nhập thành công.
- Link Drive truyền thủ công trong request không thay thế link của file vừa được backend tải lên.
- Quyền đọc kế thừa từ thư mục; backend không tự bật chia sẻ công khai. Kiểm tra bằng tài khoản người dân để chắc chắn mở được link.
- Xóa/lưu trữ trên UI dừng tra cứu trong chatbot, **giữ file gốc trên Drive** để các trích dẫn lịch sử còn dùng được.
- Nếu ghi database thất bại sau upload, backend cố chuyển file vừa tạo vào thùng rác. Drive và PostgreSQL không có giao dịch chung: nếu mạng bị ngắt ngay lúc Google đã tạo file nhưng chưa trả ID, có thể cần dọn file mồ côi trong thư mục.
- Các tài liệu đã nhập trước đây không được tự di chuyển. Muốn lưu bản gốc vào thư mục này, nhập lại tệp qua UI.

Tham khảo: [OAuth desktop](https://developers.google.com/identity/protocols/oauth2/native-app), [Upload Drive](https://developers.google.com/workspace/drive/api/guides/manage-uploads), [Shared drives và service accounts](https://developers.google.com/workspace/drive/api/guides/about-shareddrives).
