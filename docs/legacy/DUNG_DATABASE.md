# Dựng database PostgreSQL cho ChatBotForPublicServices

Chạy trên Windows bằng PowerShell từ thư mục gốc của repo. Máy cần Python 3.12+ và PostgreSQL đang chạy. Script tạo database nếu chưa có, áp dụng toàn bộ migration trong repo và in phiên bản schema hiện tại.

## 1. Cấu hình kết nối

Nếu chưa có `backend/.env`, tạo từ file mẫu.

```powershell
if (!(Test-Path backend/.env)) {
    Copy-Item .env.example backend/.env
}
```

Mở `backend/.env` và thay dòng `DATABASE_URL` bằng thông tin PostgreSQL trên máy của bạn.

```dotenv
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/public_services
```

- Thay `USER` và `PASSWORD` bằng tài khoản PostgreSQL local. Mã hóa URL cho ký tự đặc biệt trong mật khẩu, ví dụ `@` thành `%40` và `#` thành `%23`.
- Tài khoản cần kết nối được vào database quản trị `postgres` để kiểm tra database đích. Nếu database đích chưa có, tài khoản cần quyền `CREATEDB`. Với database có sẵn, tài khoản cần quyền chạy migration trên schema đích.
- Giữ thông tin đăng nhập trong `backend/.env` trên máy cá nhân.

## 2. Chạy script dựng database

Copy toàn bộ khối dưới đây vào PowerShell. Chạy lại cùng cấu hình sẽ áp dụng các migration còn thiếu.

```powershell
& {
    if (!(Test-Path backend/requirements.txt) -or !(Test-Path backend/.env)) {
        throw 'Run from the repository root after configuring backend/.env.'
    }

    if (Test-Path Env:DATABASE_URL) {
        throw 'DATABASE_URL is set in this shell. Open a shell without that override to use backend/.env.'
    }

    if (!(Test-Path .venv/Scripts/python.exe)) {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python virtual environment.' }
    }

    $dbPython = (Resolve-Path .venv/Scripts/python.exe).Path
    & $dbPython -m pip install -r backend/requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Could not install backend dependencies.' }

    @'
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

url = make_url(dotenv_values("backend/.env").get("DATABASE_URL") or "sqlite://")
if url.drivername != "postgresql+psycopg" or not url.database:
    raise SystemExit("Set DATABASE_URL to a PostgreSQL database in backend/.env.")
'@ | & $dbPython -
    if ($LASTEXITCODE -ne 0) { throw 'Invalid PostgreSQL configuration.' }

    & $dbPython scripts/database.py --create
    if ($LASTEXITCODE -ne 0) { throw 'Could not create or connect to the database.' }

    Push-Location backend
    try {
        & $dbPython -m flask --app app:create_app db upgrade
        if ($LASTEXITCODE -ne 0) { throw 'Database migration failed.' }

        & $dbPython -m flask --app app:create_app db current
        if ($LASTEXITCODE -ne 0) { throw 'Could not verify the migration revision.' }
    } finally {
        Pop-Location
    }
}
```

Khi thành công, terminal in `Database connection OK (postgresql).` và revision hiện tại có nhãn `(head)`.

## 3. Tạo tài khoản ứng dụng nếu cần

```powershell
.\.venv\Scripts\python.exe scripts/bootstrap_accounts.py
```

Lệnh tạo hai tài khoản `nguoidan` và `hanhchinh` nếu chưa có, đồng thời in mật khẩu ngẫu nhiên cho các tài khoản mới.
