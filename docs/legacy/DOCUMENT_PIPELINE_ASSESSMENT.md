# Khảo sát tài liệu và kế hoạch tích hợp

Đây là bản khảo sát trước triển khai. Pipeline đã được tích hợp sau bước khảo sát;
xem [hướng dẫn hiện tại](DOCUMENT_PIPELINE.md). Migration mới là `f731d024c6e9`.
Kiểm tra cấu trúc file thật và test logic đã thực hiện; lượt đánh giá Stage 2 bằng
Gemini bị HTTP 503, nên chưa nghiệm thu Procedure Extraction trên toàn tài liệu.

Lần điều chỉnh theo đặc tả gửi lại đã tách Candidate Identification khỏi
Procedure Extraction, mapping thành ba lượt, thêm gate Stage 5 và Stage 6 riêng.
Không thay schema/API ở lần điều chỉnh này. File thật hiện có 58 phần candidate
có giới hạn context; phần đầu văn bản được giữ làm metadata, không gửi để trích
xuất thủ tục. Ngân sách output là 4096 cho Stage 2.3 và 1024 cho Stage 4.3.
Lượt kiểm tra live mới đã gửi candidate Điều 3 bằng model đang chọn
`gemini-3.1-flash-lite`, nhận HTTP 503 sau 4 attempt. Không có kết quả Procedure
List thực tế được xác nhận từ lượt chạy đó. Xem `1017_PIPELINE_REPORT.json` và
`1017_STRUCTURE_REPORT.json`; không dùng số Điều/candidate thay số thủ tục.

## Phạm vi kiểm tra

Tài liệu: `1017 Quydinh-kemtheo.signed.pdf`, do người dùng cung cấp trong Downloads.
Không sao chép tài liệu vào Git, không nhập dữ liệu kiểm tra vào database.

Đây là khảo sát bằng parser hiện tại và đọc đối chiếu một số vùng nguồn, không phải
báo cáo nghiệm thu pipeline mới hoặc đánh giá độ chính xác Procedure Extraction.

## Kết quả đọc nguồn

- 84 trang, tất cả trang đều có text trích xuất được bằng pypdf.
- 216.069 ký tự trước chuẩn hóa.
- Nhận diện sơ bộ 5 tiêu đề chương: I–V.
- Nhận diện sơ bộ 46 tiêu đề Điều, đánh số liên tục 1–46.
- Không cần OCR để đọc lớp văn bản của tài liệu này. Chưa xác nhận thứ tự đọc
  hoặc chất lượng trích xuất của toàn bộ 84 trang bằng đối chiếu hình ảnh.

| Vùng kiểm tra | Trang bắt đầu | Quan sát nguồn |
| --- | --- | --- |
| Điều 3 | 1 | Quy định chung: tiếp nhận, hình thức nộp, thời gian, phí/lệ phí; không được tạo thủ tục chỉ từ tên Điều |
| Điều 4 | 3 | Quy trình thu hồi đất có 7 khoản; không biến từng khoản thành thủ tục độc lập |
| Điều 7 | 7 | Quy trình tổng thể có 16 khoản; cần phân biệt công đoạn và thủ tục độc lập |
| Điều 11 | 21 | 3 khoản: hồ sơ, trình tự, thời gian; hồ sơ chia thành 4 nhóm riêng |
| Điều 45 | 83 | Điều khoản chuyển tiếp; không tạo thủ tục độc lập |

Điều 11 có bốn nhóm hồ sơ: chuyển mục đích sử dụng đất, chuyển hình thức sử dụng
đất, gia hạn sử dụng đất, điều chỉnh thời hạn sử dụng đất của dự án đầu tư.
Khoản 2 lại chứa các bước dùng chung. Không được gán toàn Điều cho một thủ tục,
và không được tạo thủ tục từ các điểm nhỏ a1, a2, b1…

Tiêu đề Điều 4, 7 và 11 bị xuống dòng. Dẫn chiếu Điều khác nằm trong đoạn văn.
Nhận diện tiêu đề phải phân biệt với dẫn chiếu và giữ nội dung liên tục qua trang.
Một số từ bị chèn khoảng trắng khi đọc PDF: không được tự sửa theo phỏng đoán
làm thay đổi nội dung pháp lý. Cần lưu bản nguồn và vị trí để đối chiếu.

## Hiện trạng codebase

Ingestion hiện là đọc trang → semantic chunking → embedding content → lưu.
Chưa có cây element, OCR, HTML parser, candidate extraction hoặc hybrid mapping.
DOCX giữ thứ tự paragraph/table nhưng làm phẳng nội dung.
PostgreSQL lưu vector JSON; cosine tính trong bộ nhớ.
Gemini có JSON Schema, retry HTTP tạm thời và kiểm chứng đoạn nguồn.
Colab cung cấp embedding và retrieval cho bước bóc tách các trường.

Tái sử dụng ingestion_service, lưu nguồn, embedding contract, Gemini adapter,
cơ chế duyệt, mã thủ tục, đồ thị tham chiếu và truy xuất theo thủ tục.

## Kế hoạch tích hợp

1. Bổ sung element có hierarchy, thứ tự, span và trang; hỗ trợ cấu trúc pháp lý
   lẫn heading/paragraph/list/table thông thường. Test xuyên trang, tiêu đề nhiều
   dòng, phân biệt dẫn chiếu và số thứ tự rời.
2. Candidate theo vùng cấu trúc, phân tích nội dung bằng LLM có giới hạn context;
   xác thực element ID và evidence. Không dùng danh sách từ khóa làm kết luận.
3. Lưu kết quả phân loại và thủ tục đề xuất, không tự công bố.
4. Chunk trong khối nguồn; giữ câu dẫn/danh sách và parent context; kiểm tra giới
   hạn tokenizer thực tế thay vì coi ký tự là token.
5. Mapping Structure → Neighbor → LLM; scope procedure_specific/shared/general/
   unknown, bằng chứng bắt buộc, không lan truyền chỉ vì ở gần nhau.
6. Validate mapping rồi mới tạo embedding_content; content gốc bất biến.
7. Cache/checkpoint theo stage, phiên bản parser/prompt/model/mapping; chỉ cập
   nhật vector bị ảnh hưởng; log thống kê, retry và chi phí khi provider cung cấp.
8. Cập nhật payload Colab, reindex và retrieval; test hồi quy trước khi bật pipeline.
9. Kiểm thử thực tế trên tài liệu này và đối chiếu thủ công kết quả trích xuất.

Schema dự kiến bổ sung document_elements, document_analysis_jobs,
procedure_candidates và mapping có provenance; bổ sung embedding_content,
fingerprint và metadata cấu trúc vào chunks. Giữ tách biệt mapping đề xuất với
procedure_chunks đã duyệt để không làm thay đổi phạm vi chatbot ngoài ý muốn.

API cần thêm tiến độ/resume và duyệt kết quả phân tích theo tài liệu. Upload có
thể kéo dài nên không giữ một HTTP request xuyên suốt mọi lượt LLM. Không rechunk
âm thầm tài liệu đã duyệt vì chunk ID đang được dùng trong nguồn và bản nháp.

## Những kết quả chưa có

Chưa chạy Stage 2 mới: chưa có số candidate, danh sách thủ tục tự trích xuất,
precision/recall hoặc tổng số trường hợp unresolved. Không lấy số Điều làm số
thủ tục. Kiểm tra parser sơ bộ không thay thế unit/integration test và nghiệm thu.

Chưa thay đổi schema, API, runtime, cấu hình model hoặc dữ liệu tài khoản trong
bước khảo sát này. Chưa gọi Gemini/Colab cho phân tích toàn văn.
