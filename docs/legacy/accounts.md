# Tài khoản và phân quyền

| Quyền | citizen | staff |
|---|---|---|
| Đăng nhập, đổi mật khẩu, đăng xuất | Có | Có |
| Tra cứu, chat, hội thoại của mình | Có | Có |
| Hội thoại của tài khoản khác | Không | Không |
| Tải tệp local active đã gắn với thủ tục công bố | Có | Có |
| Tải tệp upload chưa được công bố | Không | Có |
| Tải tệp nguồn archived | Không | Có |
| Quản lý tài liệu, thủ tục, vector | Không | Có |
| Xem, tạo, sửa, duyệt/từ chối bản nháp | Không | Có |
| Đăng ký trên UI | Tạo citizen | Không tự cấp staff |

## Khởi tạo

Sau migration, chạy `scripts/bootstrap_accounts.py`: tạo `nguoidan`/`hanhchinh` nếu chưa tồn tại, in mật khẩu ngẫu nhiên một lần. Chạy lại không đổi mật khẩu/vai trò tài khoản đã có. Mật khẩu hiện tại được lưu hash trong DB, không đọc lại được từ repo.

Tùy chọn `--claim-legacy` gắn hội thoại cũ chưa có chủ cho staff. Đây là thao tác quản trị, không cần khi cài mới hoặc chỉ chạy lại ứng dụng.

## Cơ chế

- Hash mật khẩu: scrypt. Login sai 5 lần tạm khóa 5 phút.
- Phiên: token ngẫu nhiên trong cookie HttpOnly, SameSite=Lax; DB lưu hash SHA-256. `AUTH_SESSION_HOURS=0` mặc định không hết hạn phía server (`expires_at=NULL`). Cookie lưu 400 ngày và được gia hạn khi sử dụng; trình duyệt vẫn có thể xóa cookie. Đăng xuất, đổi mật khẩu hoặc khóa tài khoản vẫn vô hiệu hóa phiên. Đặt số giờ dương nếu cần thời hạn cố định. Migration giữ thời hạn của phiên cũ; cấu hình mới áp dụng khi đăng nhập lại.
- Token đăng nhập không lưu localStorage; CSRF token ở bộ nhớ frontend, lấy lại từ `/auth/me` sau reload.
- Frontend tự khôi phục phiên hợp lệ khi mở lại URL, không yêu cầu bấm Tiếp tục. `/login` dành cho người chưa đăng nhập; `/chat`, `/chat/{id}`, `/procedures`, `/procedures/{id}` và `?draft={id}` cho các màn hình tương ứng. Chưa đăng nhập sẽ chuyển tới `/login?next=...` rồi trở về trang đã yêu cầu sau đăng nhập. Người dân không vào được màn hình quản lý. Back/Forward đồng bộ với URL; đăng xuất chuyển về `/login`.
- Đăng xuất xóa phiên; đổi mật khẩu thu hồi các phiên cũ và tạo phiên mới cho request hiện tại. Tài khoản inactive bị từ chối.
- Hội thoại lấy theo user_id từ phiên; không tin user_id do client gửi. Không tồn tại hoặc không thuộc chủ đều trả 404.
- Bản nháp là dữ liệu quản trị dùng chung cho staff, ghi người tạo/duyệt, không phải hội thoại riêng.

`AUTH_COOKIE_SECURE=false` dành cho HTTP local; HTTPS thật cần true và FRONTEND_ORIGIN phù hợp. API kiểm tra Origin/CSRF, quyền và chủ sở hữu; ẩn nút trên UI không thay thế kiểm tra server.

## API xác thực

| Method/path sau `/api` | Request/kết quả |
|---|---|
| POST `/auth/login` | username/password → user, csrf_token và cookie |
| POST `/auth/register` | username/password/full_name → citizen; không nhận role |
| GET `/auth/me` | user và csrf_token, hoặc 401 |
| POST `/auth/logout` | Thu hồi phiên, 204 |
| POST `/auth/password` | current_password/new_password → phiên mới |

Đăng ký/đổi mật khẩu mới dùng độ dài 10–128 ký tự. Login vẫn chấp nhận mật khẩu cũ ngắn hơn đã được quản trị đặt trong database; refactor không đổi mật khẩu người dùng.

Tệp local yêu cầu phiên hợp lệ. Nếu bật Drive sau này, quyền Google được quản lý riêng; cookie của ứng dụng không cấp quyền mở file Drive. Danh sách endpoint và quyền chi tiết: [API](api.md).
