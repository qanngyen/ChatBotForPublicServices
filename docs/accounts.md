# Tài khoản người dân và nhân sự hành chính công

| Quyền | citizen — Người dân | staff — Nhân sự hành chính công |
|---|---|---|
| Đăng nhập, đổi mật khẩu, đăng xuất | Có | Có |
| Tra cứu thủ tục đang bật, chat và xem nguồn | Có | Có |
| Xem, tiếp tục, xóa hội thoại của chính mình | Có | Có |
| Xem, tiếp tục hoặc xóa hội thoại của tài khoản khác | Không | Không |
| Tải lên, đọc kho quản trị, sửa/xóa/lập chỉ mục tài liệu | Không | Có |
| Tạo/sửa/xóa thủ tục, bước, hồ sơ và nguồn | Không | Có |
| Đăng ký qua giao diện | Chỉ tạo citizen | Không tự đăng ký staff |

## Tài khoản ban đầu

Sau khi chạy migration, dùng `scripts/bootstrap_accounts.py` tạo `nguoidan` và `hanhchinh`. Mật khẩu sinh ngẫu nhiên, chỉ in khi tạo mới; không lưu bản rõ trong repository, database chỉ giữ hash. Chạy lại không reset mật khẩu hoặc đổi vai trò tài khoản có sẵn. Không có mật khẩu cố định trong code/README.

Tùy chọn `--claim-legacy` gắn hội thoại cũ chưa có chủ cho `hanhchinh`. Mặc định migration giữ user_id nullable để bảo toàn dữ liệu; hội thoại user_id=null bị ẩn cho tới khi quản trị gắn chủ. Hội thoại mới lấy user_id từ phiên đã xác thực, không nhận từ payload của client.

## Lưu trữ và xác thực

- `users`: username duy nhất (chuẩn hóa chữ thường), full_name, password_hash, role với check citizen/staff, is_active, failed_logins và locked_until.
- `auth_sessions`: hash SHA-256 của token ngẫu nhiên, user_id FK, CSRF token và hạn phiên. Cookie giữ token thật, HttpOnly, SameSite=Lax; token đăng nhập không lưu localStorage.
- `conversations.user_id`: khóa ngoại tới users, có index. API lấy/tiếp tục/xóa hội thoại kiểm tra chủ sở hữu; không tồn tại và không thuộc chủ đều trả 404.
- Hash mật khẩu dùng scrypt của Werkzeug. Login sai nhiều lần tạm khóa tài khoản 5 phút sau 5 lần sai. Không trả password_hash hay token đăng nhập trong JSON.
- Phiên mặc định 12 giờ. Đăng xuất thu hồi phiên trên DB. Đổi mật khẩu thu hồi mọi phiên cũ và cấp phiên mới cho request hiện tại. Tài khoản is_active=false bị từ chối ngay cả khi cookie chưa hết hạn.
- Request POST/PUT/PATCH/DELETE đã đăng nhập phải gửi X-CSRF-Token. Login/register kiểm tra Origin khi browser gửi Origin; đăng ký không chấp nhận trường role. CSRF và cờ cookie theo hướng dẫn [Flask](https://flask.palletsprojects.com/en/stable/web-security/); hash theo [Werkzeug](https://werkzeug.palletsprojects.com/en/stable/utils/#werkzeug.security.generate_password_hash).

`AUTH_COOKIE_SECURE=false` dành cho HTTP loopback. Khi vận hành qua HTTPS, cấu hình true và FRONTEND_ORIGIN theo origin thực tế. Tệp nguồn local yêu cầu phiên hợp lệ; citizen chỉ tải tài liệu đang active, staff có thể tải bản lưu trữ. Nếu bật Drive sau này, quyền xem file Drive được quản lý riêng.

## API

- POST `/api/auth/login`: username/password → user + csrf_token, cookie HttpOnly.
- POST `/api/auth/register`: username/password (10–128 ký tự)/full_name → tài khoản citizen và phiên mới; không có tham số role.
- GET `/api/auth/me`: tài khoản hiện tại + CSRF token, 401 nếu phiên không hợp lệ.
- POST `/api/auth/logout`: thu hồi phiên, xóa cookie, 204.
- POST `/api/auth/password`: current_password/new_password → phiên mới + CSRF token mới.

Ngoại trừ health/ready và login/register, các API cần đăng nhập. Người dân dùng GET `/api/procedures`, POST `/api/procedures/resolve`, GET `/api/documents/facets`, GET `/api/documents/{id}/file`, POST `/api/search`, `/api/chat` và API hội thoại của mình. Các endpoint quản trị còn lại kiểm tra staff trên server.
