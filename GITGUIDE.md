# Hướng dẫn Git + GitHub cho nhóm (dành cho người mới)

Tài liệu này dành cho cả 3 thành viên (BE, FE, AI). Làm đúng từng bước, copy-paste lệnh là được.

---

## Phần 0. Hiểu 5 từ khóa (đọc 2 phút)

| Từ | Nghĩa dễ hiểu |
|---|---|
| **Repo** | Thư mục dự án có lưu lịch sử thay đổi |
| **Commit** | Một "điểm lưu" kèm lời ghi chú: bạn đã sửa gì |
| **Branch (nhánh)** | Bản sao riêng để bạn làm việc mà không ảnh hưởng người khác |
| **Push** | Đẩy commit từ máy bạn lên GitHub |
| **Pull Request (PR)** | Lời đề nghị "hãy gộp nhánh của tôi vào nhánh chính", để người khác xem trước khi gộp |

**Nhánh `main` là nhánh chính, luôn phải chạy được. KHÔNG ai làm việc trực tiếp trên `main`.**

---

## Phần 1. Cài đặt (mỗi người làm 1 lần)

1. Cài **Git**: https://git-scm.com/downloads (cứ bấm Next hết).
2. Cài **VS Code**: https://code.visualstudio.com
3. Có tài khoản **GitHub**: https://github.com
4. Mở **Terminal** trong VS Code (menu Terminal → New Terminal), chạy 2 lệnh sau, thay bằng thông tin của bạn:

```bash
git config --global user.name "Ten Cua Ban"
git config --global user.email "email-dang-ky-github@example.com"
```

5. Kiểm tra: `git --version` hiện số phiên bản là xong.

---

## Phần 2. Người tạo repo (chỉ 1 người làm, 1 lần): trưởng nhóm

1. Vào GitHub → **New repository** → đặt tên `Library` → chọn **Private** → **Create**.
2. Trong thư mục dự án trên máy, mở Terminal và chạy:

```bash
git init
git add .
git commit -m "chore: initial project structure"
git branch -M main
git remote add origin https://github.com/TEN-GITHUB/Library.git
git push -u origin main
```

(Thay `TEN-GITHUB` bằng tên GitHub của bạn. GitHub sẽ hiện cửa sổ đăng nhập, cứ đăng nhập.)

3. Mời 2 bạn: repo → **Settings → Collaborators → Add people** → nhập tên GitHub. Mỗi bạn nhận email, bấm **Accept**.
4. Bật bảo vệ `main`: **Settings → Branches → Add branch protection rule**
   - Branch name pattern: `main`
   - Tick **Require a pull request before merging**
   - Tick **Require approvals** (số = 1)
   - **Create**

Xong. Từ giờ không ai push thẳng vào `main` được.

> Nếu repo đã tồn tại sẵn thì bỏ qua phần này.

---

## Phần 3. Hai thành viên còn lại: lấy code về máy (1 lần)

1. Chấp nhận lời mời trong email.
2. Mở Terminal, đi tới thư mục muốn để dự án, rồi chạy:

```bash
git clone https://github.com/TEN-GITHUB/Library.git
cd Library
```

3. Mở thư mục `Library` bằng VS Code (File → Open Folder).
4. Tạo file `backend/.env` từ mẫu `.env.example` (xin trưởng nhóm API key qua tin nhắn riêng). **File .env không bao giờ được commit.**

---

## Phần 4. QUY TRÌNH HẰNG NGÀY (làm đi làm lại mỗi lần có việc mới)

Đây là phần quan trọng nhất. Gồm 6 bước:

### Bước 1. Về `main` và lấy bản mới nhất
```bash
git checkout main
git pull
```

### Bước 2. Tạo nhánh mới cho việc sắp làm
```bash
git checkout -b feat/fe-chat-window
```
Tên nhánh: `loại/vùng-mô-tả-ngắn`. Ví dụ:
- `feat/be-conversation-model`
- `feat/ai-rag-retrieval`
- `fix/fe-streaming-bug`

### Bước 3. Code như bình thường

### Bước 4. Lưu lại (commit)
```bash
git status              # xem mình đã sửa những file nào
git add .               # chọn tất cả thay đổi để lưu
git commit -m "feat(fe): add ChatWindow component"
```
Có thể commit nhiều lần trong ngày. Commit nhỏ, thường xuyên thì an toàn hơn.

Quy ước lời nhắn commit: `loại(vùng): mô tả`
- Loại: `feat` (thêm tính năng), `fix` (sửa lỗi), `docs` (tài liệu), `refactor` (sắp xếp lại code), `test`, `chore` (việc lặt vặt)
- Vùng: `be`, `fe`, `ai`

### Bước 5. Đẩy lên GitHub
Lần đầu của nhánh:
```bash
git push -u origin feat/fe-chat-window
```
Các lần sau chỉ cần: `git push`

### Bước 6. Mở Pull Request
1. Vào repo trên GitHub, sẽ thấy dải vàng **"Compare & pull request"**, bấm vào.
2. Ghi tiêu đề và mô tả (mẫu có sẵn), chọn **Reviewers** là 1 bạn trong nhóm.
3. Bấm **Create pull request**.
4. Bạn kia vào xem, bấm **Review changes → Approve** (hoặc nhận xét cần sửa).
5. Được approve thì bấm **Squash and merge** → **Confirm**.
6. Bấm **Delete branch** (GitHub gợi ý sẵn).

Quay lại **Bước 1** cho việc tiếp theo.

---

## Phần 5. Cách review PR (cho người được nhờ)

Người mới cũng review được, chỉ cần:
1. Mở tab **Files changed**, đọc xem có gì lạ không.
2. Có file `.env`, API key, hay file rất nặng thì **không approve**, báo ngay.
3. Không hiểu chỗ nào thì bấm dấu **+** cạnh dòng code để hỏi.
4. Ổn thì **Review changes → Approve → Submit review**.

---

## Phần 6. Làm hằng ngày bằng giao diện VS Code (không cần gõ lệnh)

Nếu ngại lệnh, dùng biểu tượng **Source Control** (nhánh cây) ở thanh bên trái VS Code:
- Bấm **+** cạnh file để chọn lưu → gõ lời nhắn commit → bấm **Commit**.
- Bấm **Sync Changes** hoặc **Publish Branch** để push.
- Chuyển nhánh: bấm tên nhánh ở góc dưới bên trái.

Riêng việc tạo nhánh mới và mở PR thì làm theo Bước 2 và Bước 6 ở trên.

---

## Phần 7. Khi gặp xung đột (conflict)

Xung đột xảy ra khi 2 người sửa cùng một chỗ. Bình tĩnh, làm theo:

```bash
git checkout main
git pull
git checkout ten-nhanh-cua-ban
git merge main
```

VS Code sẽ đánh dấu file xung đột. Ở mỗi chỗ, bấm một trong ba lựa chọn:
- **Accept Current Change**: giữ bản của bạn
- **Accept Incoming Change**: giữ bản của người kia
- **Accept Both Changes**: giữ cả hai

Không chắc thì **nhắn người sửa phần đó** hỏi. Sửa xong:

```bash
git add .
git commit -m "chore: resolve merge conflict"
git push
```

**Cách giảm xung đột:** mỗi người chỉ sửa trong vùng thư mục của mình (xem bảng dưới), PR nhỏ, merge nhanh.

| Vai trò | Vùng của mình |
|---|---|
| BE | `backend/routes/`, `models/`, `migrations/`, `schemas/`, `app.py`, `config.py` |
| FE | `frontend/` |
| AI | `backend/ai/`, `services/llm_service.py`, `services/retrieval_service.py`, `scripts/`, `evals/` |

Cần sửa vùng của người khác: nhắn họ trước.

---

## Phần 8. Cứu hộ: làm sai thì sửa thế nào

| Tình huống | Lệnh |
|---|---|
| Lỡ sửa file, muốn bỏ hết thay đổi chưa commit của **một file** | `git restore ten-file` |
| Lỡ `git add` nhầm file | `git restore --staged ten-file` |
| Commit xong thấy lời nhắn sai (chưa push) | `git commit --amend -m "loi nhan moi"` |
| Lỡ đang ở nhánh `main` mà đã sửa code | `git checkout -b feat/ten-viec-moi` (mang thay đổi sang nhánh mới, an toàn) |
| Muốn xem mình đang ở nhánh nào | `git branch` |
| Muốn xem lịch sử | `git log --oneline` |
| Cần chuyển nhánh nhưng đang sửa dở | `git stash` (cất tạm), xong việc `git stash pop` (lấy lại) |

**Nếu bị kẹt, đừng xóa thư mục làm lại và đừng dùng `git push --force`.** Nhắn nhóm hỏi trước.

---

## Phần 9. Lỡ commit API key / file .env lên GitHub

Đây là sự cố nghiêm trọng, làm ngay:
1. **Vào nhà cung cấp LLM và thu hồi (revoke) key đó, tạo key mới.** Việc này quan trọng nhất, vì key đã lộ thì xóa file cũng không cứu được.
2. Báo cả nhóm.
3. Sau đó mới tính chuyện xóa file khỏi repo.

Phòng tránh: kiểm tra `.gitignore` đã có `.env`, và chạy `git status` trước mỗi lần `git add .` để chắc không có file lạ.

---

## Phần 10. Tóm tắt 1 trang (dán lên tường)

```
1. git checkout main && git pull
2. git checkout -b loai/vung-mo-ta
3. ...code...
4. git add . && git commit -m "loai(vung): mo ta"
5. git push -u origin loai/vung-mo-ta
6. Mở PR trên GitHub -> nhờ 1 người Approve -> Squash and merge -> Delete branch
```

**5 điều cấm:**
1. Không làm việc trực tiếp trên `main`
2. Không commit `.env` hoặc API key
3. Không `git push --force`
4. Không merge PR của chính mình khi chưa ai xem
5. Không để nhánh sống quá 2 ngày mà không merge