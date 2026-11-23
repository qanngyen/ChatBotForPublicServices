# Google Drive — tích hợp tùy chọn, đang tạm tắt

Luồng hiện tại lưu local: `LOCAL_DOCUMENTS_ENABLED=true`, `GOOGLE_DRIVE_FOLDER_ID=`. Không cần OAuth để upload hoặc tra cứu local. Hướng dẫn này dành cho khi làm phần Drive sau; refactor không bật hoặc di chuyển dữ liệu lên Drive.

Thư mục đã được chỉ định: https://drive.google.com/drive/folders/1-maeRxrW_rtGMGrTBoNK8JuKCPpqjTaJ

## Mã được giữ lại

| Vị trí | Chức năng |
|---|---|
| `backend/services/drive_storage.py` | OAuth, kiểm tra folder, upload, dọn file của lần nhập lỗi |
| `scripts/connect_drive.py` | Đăng nhập Google một lần trên local |
| `backend/requirements-drive.txt` | Dependency tách khỏi runtime mặc định |
| `documents.google_file_id/google_file_url` | Tham chiếu file, tương thích tài liệu Drive cũ |

## Khi muốn bật lại

1. Tạo project Google Cloud, bật Google Drive API.
2. Cấu hình Google Auth Platform, test users nếu dùng chế độ Testing, OAuth client loại Desktop app. Script dùng scope `https://www.googleapis.com/auth/drive` vì truy cập folder có sẵn bằng ID, không triển khai Google Picker.
3. Lưu JSON client tại `backend/secrets/drive-client.json`; không đưa vào Git/chat.
4. Trong `backend/.env` đặt:

   ```dotenv
   LOCAL_DOCUMENTS_ENABLED=false
   GOOGLE_DRIVE_FOLDER_ID=1-maeRxrW_rtGMGrTBoNK8JuKCPpqjTaJ
   ```

5. Chạy từ gốc repo, Git Bash:

   ```bash
   ./.venv/Scripts/python.exe -m pip install -r backend/requirements-drive.txt
   ./.venv/Scripts/python.exe scripts/connect_drive.py
   ```

6. Đăng nhập bằng tài khoản có quyền thêm file. Script kiểm tra quyền rồi lưu `backend/secrets/drive-token.json`. Có thể cấu hình GOOGLE_DRIVE_TOKEN_FILE ở nơi riêng.
7. Restart backend, kiểm thử upload và quyền mở link bằng tài khoản người dân.

## Hành vi cần biết

- Backend tải tệp vào folder cấu hình, lưu link từng file làm nguồn; văn bản dán thành `document.txt`.
- Không tự bật chia sẻ công khai; quyền xem kế thừa từ Drive/folder. Link folder không phải xác thực API.
- Không tự di chuyển tài liệu local/cũ. Xóa/lưu trữ trong UI dừng dùng nguồn cho tra cứu mới; không xóa file Drive.
- Lỗi DB sau khi upload: cố chuyển file vừa tạo vào thùng rác. Mất kết nối đúng lúc Google tạo file nhưng chưa trả ID có thể để lại file mồ côi.
- Token có thể hết hạn/bị thu hồi, cần đăng nhập lại. Trạng thái authorized trên UI chỉ kiểm tra file token tồn tại, không chứng minh quyền còn hiệu lực.
- Không dùng service account không có quota sở hữu file cho thư mục My Drive cá nhân theo luồng hiện có.

Tham khảo triển khai: [OAuth desktop](https://developers.google.com/identity/protocols/oauth2/native-app), [upload Drive](https://developers.google.com/workspace/drive/api/guides/manage-uploads).
