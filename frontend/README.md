# Frontend

Khung thư mục cho giao diện chat. Gộp với frontend hiện có của bạn, hoặc khởi tạo mới:
`npm create vite@latest . -- --template react-ts`

| Thư mục | Vai trò |
|---|---|
| `src/pages/` | Các trang (trang chủ, trang chat) |
| `src/components/chat/` | ChatWindow, MessageBubble, InputBox |
| `src/components/ui/` | Nút, ô nhập, loading dùng lại |
| `src/hooks/` | `useChat`: gửi tin, nhận streaming, quản lý state |
| `src/services/` | Hàm gọi API backend (`/api/chat`) |
| `src/types/` | Kiểu dữ liệu (Message, Conversation) |

Backend trả SSE: mỗi dòng `data: {"delta": "..."}`, kết thúc bằng `data: [DONE]`.
