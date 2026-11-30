# Cấu hình Gemini cho đầu ra RAG

Gemini là một lựa chọn LLM cho hội thoại và tổng hợp tri thức. ViLegalBERT trên Colab tiếp tục tạo vector và hỗ trợ truy xuất.

## Cấu hình backend/.env

```dotenv
LLM_PROVIDER=configured
LLM_API_KEY=YOUR_GEMINI_API_KEY
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
LLM_MODEL=gemini-4-neon
LLM_TIMEOUT_SECONDS=120
LLM_MAX_TOKENS=8192
LLM_REASONING_EFFORT=low
ANSWER_MODE=llm
KNOWLEDGE_MODE=auto
CONVERSATION_UNDERSTANDING_MODE=auto
KNOWLEDGE_FIELD_MAX_CHUNKS=8
KNOWLEDGE_FIELD_CONTEXT_CHARS=16000
```

Lấy key tại [Google AI Studio](https://aistudio.google.com/apikey), lưu trực tiếp vào file riêng trên máy. Không gửi key qua chat hoặc frontend. `GEMINI_API_KEY` được dùng nếu không khai báo `LLM_API_KEY`.

Đối với LLM/embedding và ANSWER_MODE: biến môi trường tiến trình ưu tiên trước `.env.colab`, rồi `.env`. KNOWLEDGE_MODE và các ngưỡng nghiệp vụ đọc từ môi trường/`.env`. Khởi động lại backend sau khi sửa cấu hình. Nếu `.env.colab` còn `ANSWER_MODE=extractive`, đổi sang `llm` để dùng sinh văn bản.

## Bóc tách hiện tại

Các trường chạy tuần tự, dùng JSON Schema riêng và kiểm chứng quote. Quy trình không tạo khung hay bảng; nguồn được chia tối đa ba phần liên tiếp, kết quả gạch đầu dòng. Một phần quá dài tiếp tục chia lô tối đa 8 đoạn/16.000 ký tự, ghép kết quả không bỏ phần còn lại. Tham số ký tự không phải token.

`knowledge_jobs` lưu kết quả truy xuất và các trường/phần/lô hoàn tất. Thử lại tiếp tục phần còn thiếu nếu nguồn/thủ tục/profile/prompt/model không đổi. Thay prompt hoặc model có thể tạo lại phần tổng hợp từ truy xuất đã lưu; không tự thay model dự phòng.

Prompt nằm trong `backend/ai/prompts/`: knowledge_system/knowledge_extract cho xây dựng tri thức; process_text cho quy trình; system/rag_answer cho hội thoại; conversation_understanding để làm rõ tình huống.

## Log và lỗi

Terminal hiển thị model, trường, phần/lô, `selected_chunks` (số đoạn thực sự gửi), số ký tự prompt/context và lần thử. Không in API key hoặc toàn bộ nội dung nguồn.

- HTTP 502/503/504: thử lại sau 2–5–10 giây, sau đó lưu trạng thái chờ. Không suy ra lỗi này do nhiều token nếu không có bằng chứng.
- HTTP 429: kiểm tra quota trong AI Studio; không lặp vô hạn. Chia nhiều phần làm tăng lượt gọi.
- Lỗi mạng/timeout: kiểm tra kết nối và thời gian chờ. JSON bị cắt: kiểm tra giới hạn output.
- Chứng cứ sai: model được yêu cầu sửa một lần; không tự bỏ kiểm chứng. Sai khác khoảng trắng/Unicode được chuẩn hóa rồi lưu nguyên văn nguồn.
- Trường trống có cảnh báo; không tự kết luận văn bản không quy định hoặc tự điền dữ liệu phỏng đoán.

Yêu cầu và context được gửi tới Gemini API. Free tier và quota phụ thuộc tài khoản/model, không đồng nghĩa dùng không giới hạn hoặc luôn miễn phí trên dự án đã bật thanh toán.

Tham khảo: [model](https://ai.google.dev/gemini-api/docs/models/gemini-4-neon), [API tương thích](https://ai.google.dev/gemini-api/docs/openai), [quota](https://ai.google.dev/gemini-api/docs/rate-limits).
## Chọn model từ giao diện
Tài khoản cán bộ mở **Công cụ → Mô hình AI**, chọn model và lưu. Danh sách được
đọc từ `/models` của endpoint đã cấu hình; không nhập hoặc trả API key qua giao diện.
Lựa chọn lưu trong `application_settings`, tách theo endpoint, dùng cho toàn hệ
thống. `.env` là giá trị dự phòng khi chưa có lựa chọn lưu trong database.

Lựa chọn mới áp dụng ở request/worker tiếp theo mà không khởi động lại backend.
Request/worker đang chạy giữ snapshot model ban đầu. Bóc tách trường tạo signature
mới khi đổi model để không tái sử dụng đầu ra tổng hợp của model cũ. Phân tích tài
liệu đang chờ giữ các vùng đã xác thực, dùng model mới cho phần còn lại và lưu tên
model theo từng vùng. Sửa prompt/parser vẫn kiểm tra version như trước.

Kiểm tra hạn mức và quyền tạo nội dung của model trong AI Studio nếu các yêu
cầu trả HTTP 429.
