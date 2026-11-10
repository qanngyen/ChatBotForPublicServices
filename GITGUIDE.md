# Hướng dẫn Git cho cả nhóm

## Clone repo (làm 1 lần)

```bash
git clone https://github.com/TEN-GITHUB/Library.git
cd Library
```

Tạo `backend/.env` từ `.env.example` và điền `LLM_API_KEY`. **Không commit file `.env`.**

## Quy trình cho mọi thành viên

| Bước | Việc cần làm |
|---|---|
| **1** | `git checkout main` (Luôn luôn thức hiện bước này trước khi code để quay về nhánh main) → `git pull` (Để lấy bản mới nhất của main) → `git checkout -b feat/ten-viec`(Phải check out nhánh khác để code, không được code trực tiếp train main) |
| **2** | Code xong: `git add .` → `git commit -m "feat(be): mo ta ngan"` → `git push -u origin feat/ten-viec` |
| **3** | Lên GitHub, bấm **Compare & pull request**, chọn **Quang** làm Reviewer, bấm **Create pull request** |
| **4** | Đợi Quang merge. **Không tự merge.** |

**Trong trường hợp không thực hiện bước 1**: Nếu quên không thực hiện bước 1 và đã code, thì không được push, hãy check repo xem đã có PR nào chưa được merge trước đó không, nếu có thì càng không được push, nếu không có thì có thể push. Nếu bối rồi thì hỏi Quang, Quang sẽ hỏi chatgpt. Một cách khác là pull lại main và làm lại từ bước 1 haocwj Control Z để quay về main ban đầu 

**Lần làm việc tiếp theo:** quay lại Bước 1, `pull` `main` để có phiên bản mới nhất.

## Khi có xung đột

- **Thành viên:** không tự sửa, nhắn Quang. Trong lúc Quang xử lý, không push thêm vào nhánh đó. Muốn làm tiếp nhánh cũ thì `git pull` trước.
- **Quang:** sửa xung đột trên nhánh của thành viên rồi merge vào `main`:

```bash
git checkout main && git pull
git checkout ten-nhanh-cua-thanh-vien && git pull
git merge main
# Mở VS Code, chọn giữ bản nào ở chỗ xung đột, chạy thử code
git add . && git commit -m "chore: resolve merge conflict" && git push
# Lên GitHub, bấm Squash and merge, rồi Delete branch
```

Không chắc giữ bản nào thì hỏi tác giả.

## Nhớ 4 điều

1. Không làm việc trực tiếp trên `main`.
2. Không commit `.env` hoặc API key.
3. Chỉ sửa trong thư mục của mình (BE, FE hoặc AI).
4. Đổi tên hàm, định dạng API, cấu trúc bảng thì nhắn nhóm trước.