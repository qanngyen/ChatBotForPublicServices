# Kiểm thử chấp nhận

Chạy sau khi cập nhật Colab, migration và khởi động lại backend. Dùng tài liệu/đáp án đã được người kiểm thử đối chiếu; ghi lại tên thủ tục, nguồn, câu hỏi, kết quả mong đợi và kết quả thực tế. Không dùng test giả lập để kết luận model hiểu đúng văn bản pháp luật.

1. **Tài khoản:** citizen vào chat; staff có quản lý thủ tục/tài liệu. Reload giữ URL và phiên. Đăng xuất làm mất quyền; lịch sử tài khoản khác không xem/xóa được.
2. **Kho chung:** upload tài liệu có text, xem/tải tệp, tìm kiếm, cập nhật vector. Upload trùng tái sử dụng chỉ mục trước semantic chunking. File hỏng/không hỗ trợ phải báo lỗi. Chỉ tài liệu đang bật và phù hợp hiệu lực mới được tra cứu.
3. **Liên kết:** tạo thủ tục bằng tên/mô tả, mã tự sinh; liên kết nhiều tài liệu, dùng cùng một tài liệu cho hai thủ tục. Chọn và lưu nguồn trước khi bóc tách.
4. **Tham chiếu:** kiểm tra dẫn chiếu đúng điều/khoản, liên kết nguồn đích; nguồn thiếu có cảnh báo để upload/chọn lại. Không được khẳng định đã đủ căn cứ khi thiếu nguồn. Vẫn duyệt được nội dung hiện có theo quyết định người duyệt.
5. **Bóc tách:** sáu trường xử lý tuần tự. Quy trình chia tối đa ba phần nguồn, trả gạch đầu dòng, giữ thời hạn/ngoại lệ/nhánh. Xem log `PROCESS TEXT part=n/3`, số đoạn và số ký tự. Phần dài được chia lô nhỏ, không bỏ đoạn sau.
6. **Thử lại:** khi Gemini lỗi, reload trang vẫn thấy tác vụ và nút thử lại. Trường/phần/lô đã xong không gọi lại nếu đầu vào/prompt/model không đổi. Thay nguồn làm checkpoint cũ hết hiệu lực. Không tạo bản nháp trùng do bấm lặp.
7. **Duyệt:** sửa và lưu nháp, reload thấy bản sửa; duyệt mới công bố; từ chối giữ dữ liệu thủ tục hiện tại. Duyệt lại lần hai hoặc duyệt sau khi thủ tục/nguồn đổi phải báo xung đột.
8. **Hội thoại:** hỏi tình huống không chứa tên thủ tục; kiểm tra gợi ý và mô tả, chọn ứng viên rồi nhận quy trình. Hỏi riêng hồ sơ/chi phí thì trả đúng ý hỏi. Trường hợp không rõ phải hỏi thêm trước khi tìm nội dung toàn kho.
9. **Nguồn:** nguồn trích đúng văn bản, tải được với quyền thích hợp. Câu trả lời không tự thêm thời hạn, cơ quan, điều kiện không có căn cứ. Quote hợp lệ chưa đủ chứng minh diễn giải đúng; người kiểm thử vẫn phải đối chiếu.
10. **Xóa:** xóa hội thoại có xác nhận; xóa thủ tục giữ kho chung; xóa tài liệu gỡ chunk/vector/liên kết nhưng giữ các thủ tục khác. Không tiếp tục dùng nguồn đã xóa cho câu trả lời mới.

PDF scan cần OCR bên ngoài trước khi nhập. Những ô đang nhập nhưng chưa lưu không được bảo đảm phục hồi sau reload. Nếu backend bị tắt giữa tác vụ, chưa có worker tự chạy lại; sau lease có thể bấm thử lại.
# Kiểm thử pipeline tài liệu mới

- Upload tài liệu, xác nhận nguồn được lưu và UI hiện tiến độ qua các stage.
- Ngắt kết nối Gemini/Colab: trạng thái chuyển waiting, nguồn vẫn mở được; tiếp
  tục dùng checkpoint thay vì tạo lại toàn bộ chunk.
- Duyệt danh sách đề xuất trước khi sửa/tạo từng thủ tục; thủ tục mới archived,
  chưa được router hội thoại sử dụng cho tới khi duyệt nội dung.
- Với tài liệu 1017: kiểm tra 84 trang, 5 chương, 46 Điều; kiểm tra Điều 3 và 45
  không tạo thủ tục, Điều 4 không tách từng khoản thành thủ tục, Điều 7 không tách
  từng công đoạn, Điều 11 có bốn nhóm hồ sơ và các bước dùng chung.
- So sánh trực tiếp evidence, phạm vi mapping và nguồn. Không coi kết quả có quote
  hợp lệ là bằng chứng mô hình đã phân loại đúng toàn bộ nội dung pháp lý.
- Kiểm thử tài liệu không có thủ tục: không tạo thủ tục giả; chunk vẫn general/unknown.
- PDF scan cần môi trường OCR tùy chọn, chưa được nghiệm thu chỉ bằng tài liệu có text.
- Kiểm tra đăng nhập, hội thoại, duyệt nháp và xóa tài liệu/thủ tục cũ sau migration.
