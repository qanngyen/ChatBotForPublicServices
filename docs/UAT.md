# UAT — tài liệu local, PostgreSQL và ViLegalBERT trên Colab

Mở http://127.0.0.1:5173. Chuẩn bị tài liệu thật và thông tin thủ tục để đối chiếu; dữ liệu trong test/eval không phải quy định hành chính.

## Chuẩn bị

- Backend/frontend/PostgreSQL đang chạy theo [README](../README.md).
- `backend/.env` có `LOCAL_DOCUMENTS_ENABLED=true`, `GOOGLE_DRIVE_FOLDER_ID=`. Không cần link Drive hoặc đăng nhập Google.
- Colab đang chạy model và API. Cấu hình riêng lưu trong `backend/.env.colab`; không ghi khóa thật vào file mẫu.
- Sau khi đổi cấu hình, restart backend. URL/key đổi mà profile giữ nguyên không cần reindex; thay profile cần tạo lại vector.
- Kiểm tra Colab trên UI hoặc chạy `./.venv/Scripts/python.exe scripts/check_embeddings.py` trong Git Bash.

## Nhân sự hành chính công

1. Đăng nhập `hanhchinh` bằng mật khẩu hiện có trong database.
2. Vào Kho tài liệu, kiểm tra Colab, tải PDF có văn bản/DOCX/TXT/MD UTF-8 hoặc dán nội dung. Khai báo địa bàn, hiệu lực, cơ quan nếu có.
3. Bấm Nhập và lập chỉ mục. Theo dõi terminal: trích xuất → chia đoạn → từng batch embedding → lưu local → database. Lỗi Colab không được tạo tài liệu/chunk dở dang.
4. Xem nội dung chunk, đối chiếu bản gốc. Mở tài liệu nguồn để kiểm tra file đã lưu.
5. Tạo thủ tục: mã/tên/aliases, tài liệu và phạm vi chunk. Nhập bước, giấy tờ, số lượng/hình thức/điều kiện, cơ quan/thời hạn/lệ phí/kết quả đúng theo nguồn.
6. Mỗi dữ kiện chọn tài liệu nguồn đã gắn với thủ tục; không tự điền thông tin nguồn không có. Lưu và xác nhận thủ tục xuất hiện trong danh mục.

## Người dân

Dùng cửa sổ ẩn danh hoặc trình duyệt khác để đăng nhập `nguoidan`.

| Tình huống | Kết quả cần đạt |
|---|---|
| Hỏi tên/mã/aliases của thủ tục | Xác định thủ tục trước, chỉ truy xuất chunk đã gắn |
| Hỏi tiếp “Hồ sơ cần chuẩn bị gồm những gì?” | Dùng thủ tục vừa xác định từ lịch sử server |
| Nêu tên thủ tục khác | Chuyển sang thủ tục mới |
| Thủ tục chưa có hoặc nhiều thủ tục cùng khớp | Hỏi lại/đưa lựa chọn, không tìm vector toàn kho để đoán |
| Nguồn địa phương nhưng chưa chọn địa bàn | Hỏi địa bàn trước khi trả nội dung áp dụng |
| Hỏi bước/hồ sơ/cơ quan/thời hạn/lệ phí | Đúng dữ kiện có nguồn; thiếu thì nói rõ |
| Mở trích dẫn | File local đúng tài liệu; mã nguồn khớp câu trả lời |
| Tải lại trang/mở hội thoại | Giữ nội dung, nguồn, thủ tục và trạng thái |
| Gọi API quản trị bằng tài khoản người dân | Trả 403 |
| Mở/sửa/xóa hội thoại của tài khoản khác | Bị từ chối |

## Cập nhật và lỗi

- Lưu trữ tài liệu: tra cứu mới loại nguồn đó; hội thoại cũ giữ snapshot. Citizen không tải được nguồn đã lưu trữ.
- Ngày ngoài hiệu lực/địa bàn khác: loại trước truy xuất.
- Colab mất kết nối: lỗi rõ, không đổi model hoặc dùng vector khác profile âm thầm.
- Reindex lỗi: vector cũ của tài liệu được giữ; thử lại sau khi Colab hoạt động.
- Đổi profile: yêu cầu reindex trước semantic search.
- Đăng xuất: phiên cũ không gọi được API. Đổi mật khẩu: thu hồi phiên cũ.
- File local thiếu: không dùng làm căn cứ trả lời; khôi phục từ backup cả DB và `data/raw/`.

## Công cụ kiểm tra

Từ gốc repo, Git Bash:

```bash
./.venv/Scripts/python.exe -m pytest backend/tests -q
./.venv/Scripts/python.exe scripts/smoke_postgres.py
./.venv/Scripts/python.exe scripts/smoke_colab_rag.py --base-url http://127.0.0.1:5173
```

Hai smoke test dùng dữ liệu kỹ thuật tạm và dọn dữ liệu thử; lệnh cuối cần Colab thật. BERT tạo embedding, câu trả lời hiện được ghép/trích từ dữ liệu nguồn. Ghi nhận lỗi UAT cùng câu hỏi, thủ tục mong đợi, bộ lọc, tài liệu/chunk và nội dung sai; không đưa khóa hoặc mật khẩu vào báo cáo.
