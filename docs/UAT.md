# Kiểm thử UAT theo chức năng hiện có

Đây là checklist phần mềm, không xác nhận chất lượng pháp lý. Chuẩn bị tài liệu thật và thông tin tham chiếu để tự đối chiếu. Cách chạy: [README](../README.md).

## Chuẩn bị

- Backend, frontend, database đã migration và Colab đang chạy.
- `LOCAL_DOCUMENTS_ENABLED=true`, `GOOGLE_DRIVE_FOLDER_ID=`. Không cần Drive.
- `.env.colab` có endpoint/key/profile hiện tại. Restart backend sau khi sửa file.
- Màn hình quản lý không hiển thị dashboard embedding. Khi cần kiểm tra Colab, chạy `scripts/check_embeddings.py --extraction`; model phải trả profile/dimensions đúng. Nhãn cấu hình trên UI không tự chứng minh kết nối đang hoạt động.

## A. Upload và tạo nháp

1. Citizen đăng nhập vào Chat, không thấy Quản lý thủ tục. Staff đăng nhập vào Chat và có đúng một mục Quản lý thủ tục, không có Kho tài liệu riêng.
2. Vào Quản lý thủ tục: chỉ hiển thị thư mục/danh sách, không có form hoặc dashboard embedding. Bấm Tạo thủ tục mới mới mở hộp thoại nhập mã/tên/aliases và file. Bỏ file phải bị chặn trên UI và API, không tạo thủ tục rỗng.
3. Upload và theo dõi terminal: trích xuất, chia đoạn, batch embedding, lưu file và gọi `/v1/extract` trên Colab. Cần chạy ô mới trong notebook trước; runtime cũ không tự cập nhật.
4. UI chuyển sang nháp với dữ liệu điền sẵn từ Colab. BERT chọn đoạn, hậu xử lý cấu trúc ở Colab điền các trường nhận diện được; không có parser local. Thủ tục mới chưa xuất hiện trong danh mục citizen.
5. Mở nhóm trích đoạn, đối chiếu trang/mục/nội dung và các bước/giấy tờ đề xuất. Kiểm tra phạm vi có lẫn thủ tục khác hoặc thiếu đoạn hay không.
6. Mở thư mục để xem chi tiết chỉ đọc. Bấm Chỉnh sửa mới mở form. Trong mục Tài liệu, bấm Thêm tài liệu mới mở hộp thoại upload; bấm Xem nội dung mới mở chi tiết file. Bản nháp nằm trong mục riêng của đúng thủ tục, bấm Xem và duyệt để mở nội dung. Xóa thủ tục cần bấm nút và xác nhận.
7. Thử Colab cũ chưa có API mới: trả 202 kèm lỗi, file vẫn gắn với thủ tục chưa công bố và có thể thử lại. Không được âm thầm chạy parser local.

## B. Sửa và duyệt

| Thao tác | Kết quả cần đạt |
|---|---|
| Lưu sửa nháp rồi tải lại | Các chỉnh sửa đã lưu còn, trạng thái pending |
| Hỏi chatbot trước khi duyệt nguồn mới | Không tự dùng nguồn/fact chỉ có trong nháp |
| Để is_required chưa xác định rồi duyệt | Bị chặn; có thể lưu nháp để làm sau |
| Sửa thông tin và duyệt | Dữ kiện/phạm vi nguồn mới xuất hiện trong thủ tục |
| Từ chối bản nháp | Giữ nguyên thủ tục, nháp không còn trong danh sách pending |
| Duyệt lại nháp đã xử lý | HTTP 409 |
| Sửa thủ tục sau lúc tạo nháp rồi duyệt nháp cũ | HTTP 409, không ghi đè thay đổi mới |
| Dùng chunk của tài liệu khác làm nguồn khi áp dụng | Validation từ chối |

Biên tập trực tiếp thủ tục vẫn là chức năng staff hợp lệ; nó không đi qua bản nháp. Khi kiểm tra cách ly nháp, dùng một thủ tục chưa gắn tài liệu đó hoặc so sánh đúng các dữ kiện mới.

## C. Tra cứu bằng tài khoản citizen

Dùng trình duyệt khác hoặc cửa sổ ẩn danh.

| Tình huống | Kết quả |
|---|---|
| Hỏi mã/tên/aliases | Xác định đúng catalog trước, chỉ tìm chunk thuộc thủ tục |
| Hỏi chung về hồ sơ sau một câu đã nhận diện | Dùng thủ tục từ lịch sử server nếu phù hợp |
| Hỏi thủ tục mới có tên rõ | Chuyển ngữ cảnh |
| Không nhận diện hoặc mơ hồ | Hỏi lại/đưa lựa chọn, chưa tìm vector toàn kho |
| Thiếu nguồn/địa bàn | Báo thiếu hoặc yêu cầu làm rõ |
| Mở trích dẫn | Đúng tệp local đã công bố, cần đăng nhập; file chờ duyệt bị chặn với citizen |
| Tải lại hội thoại | Giữ nội dung, thủ tục, snapshot nguồn, trạng thái |
| Mở nháp hoặc API quản trị | HTTP 403 |
| Mở/tiếp tục/xóa hội thoại tài khoản khác | Bị từ chối |

## D. Cập nhật và sự cố

- Lưu trữ nguồn: không dùng trong tra cứu mới; citizen không tải bản archived. Snapshot hội thoại cũ vẫn giữ thông tin cũ.
- Ngày/địa bàn không hợp lệ: nguồn bị loại trước truy xuất.
- Đổi URL/key cùng profile: sửa cấu hình và restart. Đổi profile: reindex trước semantic search.
- Reindex lỗi: giữ vector cũ của tài liệu. Ngắt Colab không được âm thầm đổi model.
- File local mất: không dùng làm nguồn; khôi phục cả DB và `data/raw/` từ backup.
- Đăng xuất/đổi mật khẩu: kiểm tra thu hồi phiên.

## Công cụ kiểm tra

Từ gốc repo, Git Bash:

```bash
./.venv/Scripts/python.exe -m pytest backend/tests -q
./.venv/Scripts/python.exe evals/run_eval.py
./.venv/Scripts/python.exe scripts/smoke_postgres.py
# Chỉ khi Colab và ứng dụng đang chạy:
./.venv/Scripts/python.exe scripts/smoke_colab_rag.py --base-url http://127.0.0.1:5173
```

Smoke test dùng dữ liệu mô phỏng và dọn bản ghi/tệp thử. Ghi lỗi UAT cùng câu hỏi, thủ tục, bộ lọc, đoạn nguồn và kết quả sai; không đưa khóa/mật khẩu vào báo cáo.
