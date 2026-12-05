# Dựng PostgreSQL và tài khoản chạy thử

Hướng dẫn tạo cơ sở dữ liệu mới cho ChatBotForPublicServices và thêm hai tài khoản hiện tại. Bản cài thử dùng mật khẩu riêng và đặt lại trạng thái khóa do đăng nhập sai. Tài liệu, thủ tục, hội thoại và phiên đăng nhập bắt đầu trống.

## 1. Tạo người dùng PostgreSQL và cơ sở dữ liệu

Khởi động PostgreSQL rồi mở PowerShell. Nếu thiếu lệnh `psql`, thêm thư mục `bin` của PostgreSQL vào `PATH`.

```powershell
psql -X -h localhost -p 5432 -U postgres -d postgres -v ON_ERROR_STOP=1
```

Dán khối sau vào `psql`. Khi lệnh `\password` hỏi, nhập mật khẩu PostgreSQL mới cho `cps_app` hai lần. Chạy trên máy cài mới. Nếu tên `cps_app` hoặc `cps_db` đã được dùng, chọn tên mới và thay đồng nhất trong hướng dẫn.

```sql
CREATE ROLE cps_app LOGIN;
\password cps_app
CREATE DATABASE cps_db OWNER cps_app ENCODING 'UTF8' TEMPLATE template0;
\q
```

## 2. Tạo toàn bộ bảng và thêm tài khoản

Kết nối bằng `cps_app` rồi dán khối SQL bên dưới.

```powershell
$env:PGCLIENTENCODING = 'UTF8'
psql -X -h localhost -p 5432 -U cps_app -d cps_db -v ON_ERROR_STOP=1
```

```sql
BEGIN;

CREATE TABLE document (
	id VARCHAR(36) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	filename VARCHAR(300) NOT NULL, 
	file BYTEA NOT NULL, 
	text TEXT NOT NULL, 
	metadata_fields JSON NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE procedure (
	id VARCHAR(36) NOT NULL, 
	code VARCHAR(100) NOT NULL, 
	name VARCHAR(500) NOT NULL, 
	fields JSON NOT NULL, 
	vector JSON, 
	source_ids JSON NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);

CREATE TABLE users (
	id VARCHAR(36) NOT NULL, 
	username VARCHAR(64) NOT NULL, 
	full_name VARCHAR(200) NOT NULL, 
	password_hash TEXT NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	failed_logins INTEGER NOT NULL, 
	locked_until TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_user_role CHECK (role IN ('citizen','staff')), 
	UNIQUE (username)
);

CREATE TABLE auth_sessions (
	token_hash VARCHAR(64) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	csrf_token VARCHAR(64) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (token_hash), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_auth_sessions_expires_at ON auth_sessions (expires_at);

CREATE INDEX ix_auth_sessions_user_id ON auth_sessions (user_id);

CREATE TABLE chunk (
	id VARCHAR(36) NOT NULL, 
	document_id VARCHAR(36) NOT NULL, 
	position INTEGER NOT NULL, 
	content TEXT NOT NULL, 
	contextual_description TEXT NOT NULL, 
	scope VARCHAR(20) NOT NULL, 
	procedure_name VARCHAR(300), 
	procedure_key VARCHAR(600), 
	vector JSON NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(document_id) REFERENCES document (id)
);

CREATE INDEX ix_chunk_document_id ON chunk (document_id);

CREATE INDEX ix_chunk_procedure_key ON chunk (procedure_key);

CREATE TABLE conversation (
	id SERIAL NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	title VARCHAR(100) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE INDEX ix_conversation_user_id ON conversation (user_id);

CREATE TABLE draft (
	id VARCHAR(36) NOT NULL, 
	procedure_id VARCHAR(36) NOT NULL, 
	proposal JSON NOT NULL, 
	evidence JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(procedure_id) REFERENCES procedure (id)
);

CREATE INDEX ix_draft_procedure_id ON draft (procedure_id);

CREATE TABLE message (
	id SERIAL NOT NULL, 
	conversation_id INTEGER NOT NULL, 
	role VARCHAR(12) NOT NULL, 
	content TEXT NOT NULL, 
	sources JSON NOT NULL, 
	procedure_id VARCHAR(36), 
	answer_data JSON, 
	PRIMARY KEY (id), 
	FOREIGN KEY(conversation_id) REFERENCES conversation (id)
);

CREATE INDEX ix_message_conversation_id ON message (conversation_id);

INSERT INTO users (id, username, full_name, password_hash, role, is_active, failed_logins, locked_until, created_at) VALUES
    ('2f379f5f-4e9b-42a6-91d8-4d0895565a78', 'hanhchinh', 'Staff', 'scrypt:32768:8:1$54tAmG9ax0siSA2Z$73fff81484f5096ead9fce23d8be7ef0c77dbefad5eddc8bce7eba8c53105437b810adf03e80934e5bec9d512a45f8300a07d8cd09f4e7470554b29f91da7c77', 'staff', true, 0, NULL, '2026-11-28 21:25:29.627788+07:00'),
    ('e449e19d-e6ac-4e59-ab42-980776bed7b7', 'nguoidan', 'Citizen', 'scrypt:32768:8:1$Pw5YUro0T0b5K0e8$bae01765ba9b2cc78e9523f03bc99e139d0d93dd52df0e50b2f066975bc934961c0b7fd447c22706c5e017061f3beb6dd80245ae7e16f51bc6f4de33c5d4664c', 'citizen', true, 0, NULL, '2026-11-28 21:25:29.466718+07:00');

COMMIT;

SELECT username, full_name, role, is_active
FROM users
ORDER BY username;
```

Kết quả có hai tài khoản `hanhchinh` và `nguoidan`. Gõ `\q` để thoát.

## 3. Chạy ứng dụng và đăng nhập

Đặt dòng sau trong `backend/.env`. Thay `MAT_KHAU_POSTGRES_CPS_APP` bằng mật khẩu đặt ở bước 1. Mã hóa ký tự đặc biệt trong mật khẩu nếu cần, ví dụ `@` thành `%40` và `#` thành `%23`.

```dotenv
DATABASE_URL=postgresql+psycopg://cps_app:MAT_KHAU_POSTGRES_CPS_APP@localhost:5432/cps_db
```

Mở [README.md](README.md) và làm theo mục **Chạy backend và frontend**. Dùng thông tin sau trên màn hình đăng nhập của ứng dụng.

| Tên đăng nhập | Vai trò | Mật khẩu bản cài thử |
| --- | --- | --- |
| `hanhchinh` | `staff` | `ClPv1-g4czUcxTF67Dmd2Omm` |
| `nguoidan` | `citizen` | `sAgC1wBV85HP0NBTZkznKHSS` |
