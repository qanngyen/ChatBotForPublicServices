# Luồng xử lý và trách nhiệm

## Các thành phần

Frontend chỉ gửi yêu cầu và hiển thị trạng thái. Backend giữ xác thực, tài liệu, liên kết, bản nháp và điều phối. Colab chạy ViLegalBERT và truy xuất/cây tham chiếu. Gemini nhận context đã chọn để đọc hiểu, tổng hợp và trả lời; không thay ViLegalBERT tạo vector.

## 1. Kho tài liệu chung

1. Cán bộ upload PDF, DOCX, HTML, TXT hoặc Markdown. PDF scan cần cài thêm OCR và dữ liệu Tesseract `vie+eng`; file có trang scan không được âm thầm bỏ trang.
2. Lưu nguồn nguyên tử, checksum theo file/metadata/phiên bản pipeline và tạo tác vụ bền vững. Upload trả 202 khi đang xử lý; UI đọc tiến độ. Trùng checksum không tạo lại tác vụ.
3. Parser giữ element, cây cha–con, thứ tự, trang và span nguồn. DOCX/HTML giữ table/heading/list. Với PDF giữ thông tin vị trí mà pypdf cung cấp; chưa có bộ tái dựng bảng PDF phức tạp.
4. Candidate Identification chạy trước request LLM: sàng lọc metadata, tiêu đề/chương không có body; giữ các vùng Điều/heading có nội dung và các đoạn/bảng mơ hồ. Không dùng bộ từ khóa quyết định thủ tục. Chỉ các candidate còn cần hiểu ngữ nghĩa mới gửi Gemini để trích xuất/phân loại có evidence (Stage 2.2–2.3 theo đặc tả).
5. Giữ khối ngắn; khối dài dùng embedding đơn vị nhỏ và khoảng cách cosine để chọn ranh giới. Trang không là ranh giới cứng; số thứ tự được giữ cùng nội dung. Marker mồ côi vẫn có trong elements để kiểm tra, không tạo vector riêng. Không có overlap.
6. Mapping chạy thành ba lượt trên tài liệu: hoàn thành Structure → hoàn thành Neighbor → chỉ gửi phần còn chưa xác định tới LLM. Phạm vi Điều chứa nhiều thủ tục chưa rõ phải qua phân loại ngữ nghĩa. Neighbor chỉ kế thừa cùng element và hai phía có mapping tương thích; không gán do ở gần. Mapping sai schema/evidence sau một lần sửa trở thành unknown.
7. Stage 5 kiểm tra toàn bộ mapping trước Stage 6 contextualization; sau đó Stage 7 mới tạo vector từ `embedding_content`, không sửa `content`. Giữ đủ tên thủ tục trong shared, parent context và nguồn. Colab dùng tokenizer thực tế, chia token windows không truncation; vector tổng hợp từ các windows theo profile hiện tại. Không coi giới hạn ký tự là giới hạn token.
8. Lưu vector theo lô và fingerprint; resume bỏ qua vùng/mapping/vector đã xong. Thay đổi cấu hình pipeline không tự thay nguồn cũ. Worker trong tiến trình có checkpoint DB, không phải queue độc lập; sau khi server bị dừng cần bấm Tiếp tục. Lease 30 phút ngăn worker trùng.
9. Đề xuất được xem/sửa trước khi tạo thủ tục archived; không tự công bố. Chọn đề xuất đã tạo sẽ mở chi tiết để bóc tách các trường và duyệt theo luồng hiện tại. Thủ tục có nguồn từ đề xuất dùng mapping specific/shared cùng general cho retrieval; unknown không được tự gán vào thủ tục.
10. Cán bộ quét tham chiếu sau khi vector hoàn tất. Dẫn chiếu có số/ký hiệu được nối với tài liệu đích duy nhất; có thể chỉ định đích còn thiếu. Không tự tải văn bản trên mạng.

`DOCUMENT_PIPELINE_ENABLED=false` giữ ingestion cũ cho kiểm thử hoặc rollback tính năng, không chuyển đổi tài liệu đã có. Xem [hướng dẫn pipeline](DOCUMENT_PIPELINE.md).

`documents`, `chunks` là kho chung. `procedure_sources` là liên kết do cán bộ lựa chọn; `document_references` là cạnh dẫn chiếu. Ngày hiệu lực, trạng thái và địa bàn do cán bộ khai báo, không suy từ tên file.

## 2. Bóc tách để xây dựng nội dung thủ tục

Tạo thủ tục chỉ cần tên và mô tả, mã được sinh tự động. Mở trang chi tiết để chọn tài liệu liên quan, sau đó bóc tách:

- Colab embedding truy vấn cho sáu trường, so với vector đã lưu; không chạy router danh mục trước bước này.
- Khi tìm được điều phù hợp, lấy các chunk khoản/điểm con đến trước điều kế tiếp, cùng quy định hỗ trợ và dẫn chiếu liên quan. Tài liệu không có cấu trúc điều dùng truy xuất ngữ nghĩa theo trường.
- Lưu kết quả truy xuất trong `knowledge_jobs` trước khi gọi Gemini. Giới hạn cây: 30 tài liệu, 8 cấp; context tối đa 200 chunk. Phạm vi vượt giới hạn hoặc tham chiếu thiếu có cảnh báo.
- Gemini xử lý tuần tự: đối tượng → cơ quan đầu mối → quy trình → hồ sơ → điều kiện → chi phí.
- Quy trình chia tối đa ba phần nguồn liên tiếp; mỗi phần tiếp tục chia lô tối đa 8 đoạn/16.000 ký tự nếu cần. Kết quả là văn bản gạch đầu dòng, không tạo khung/bảng bước. Phần/lô đã xong được lưu để tiếp tục khi lỗi.
- Các trường khác được xử lý từng lô cùng ngân sách. Không bỏ phần sau chỉ để ép vào giới hạn context.
- Kiểm tra JSON Schema, giới hạn trường, cặp tài liệu/chunk và câu trích trong đúng context. Chuẩn hóa khoảng trắng/Unicode khi đối chiếu rồi lưu nguyên văn nguồn. Không bỏ dấu, đổi số liệu hay chấp nhận câu trích tự diễn giải.
- Chứng cứ sai được yêu cầu sửa một lần. Lỗi dịch vụ có chờ thử lại; nếu vẫn lỗi, lưu trạng thái chờ/failed, không công bố nội dung dở dang.

Bản nháp nằm trong `procedure_drafts`. Người duyệt có thể sửa, lưu nháp, duyệt hoặc từ chối. Thiếu văn bản tham chiếu là cảnh báo, không chặn duyệt; đổi nguồn/thủ tục sau khi tạo nháp vẫn được kiểm tra để tránh ghi đè sai.

Checkpoint hết hiệu lực khi nguồn/profile/thủ tục đổi. Sửa prompt hoặc đổi LLM làm phần tổng hợp được tạo lại từ kết quả truy xuất đã lưu. Tác vụ chưa có worker nền; lease 15 phút cho phép lấy lại yêu cầu bị ngắt. Dữ liệu cũ không được tự xóa khi cấu hình đổi.

## 3. Hội thoại

1. Đọc ý hỏi, có thể dùng Gemini làm rõ tình huống và mục tiêu.
2. So cosine vector câu hỏi với vector metadata thủ tục đã công bố: tên, aliases, mô tả, đối tượng, tình huống và kết quả. Cache nằm trong `procedure_embeddings`.
3. Chưa rõ thì hỏi thêm hoặc đưa ứng viên kèm mô tả; chưa truy xuất chunk toàn kho.
4. Đã rõ thì lọc nguồn được duyệt, trạng thái, ngày và địa bàn; so cosine với chunk trong phạm vi đó, rồi lần theo dẫn chiếu có liên kết.
5. Ghép prompt, câu hỏi, lịch sử có giới hạn, dữ kiện được duyệt và context. Gemini trả lời đúng ý hỏi, kèm nguồn. `ANSWER_MODE=extractive` là chế độ trình bày dữ kiện cho kiểm thử offline.
6. Stream SSE và lưu kết quả/hội thoại theo tài khoản. Không tự gán câu hỏi mới cho thủ tục cũ chỉ vì đang có cuộc hội thoại.

## Bảo toàn dữ liệu

Xóa thủ tục không xóa tệp dùng chung. Xóa tài liệu gỡ nguồn/chunk/vector nhưng giữ thủ tục và bản chụp câu trả lời cũ. Kiểm chứng quote chỉ xác nhận chứng cứ tồn tại trong nguồn, không tự xác nhận hiệu lực pháp luật hoặc toàn bộ suy luận của LLM.

Migrations và model `procedure_uploads` vẫn được giữ cho database cũ; không còn chức năng tạo upload riêng theo thủ tục. Nguồn trích dẫn Drive cũ vẫn đọc được, nhưng repo không còn chức năng upload/OAuth Drive.
