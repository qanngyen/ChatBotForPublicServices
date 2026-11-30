# Pipeline tài liệu

## Bảy giai đoạn và vị trí gọi LLM

| Stage | Trách nhiệm | LLM |
| --- | --- | --- |
| 1. Parsing | Đọc định dạng, giữ elements/layout/trang/span và hierarchy sơ bộ | Không |
| 2. Document Analysis | Phân tích cấu trúc → sàng lọc candidate → trích xuất → phân loại → xác thực nguồn | Chỉ candidate cần hiểu ngữ nghĩa, theo mục 4.3–4.4 của đặc tả |
| 3. Structure-aware Chunking | Chia trong khối nguồn, giữ điều/khoản/điểm và thứ tự | Không; dùng embedding cho ranh giới ngữ nghĩa |
| 4. Hybrid Mapping | Chạy xong Structure, rồi Neighbor, sau đó mới LLM cho phần chưa xác định | Chỉ lượt 4.3 |
| 5. Mapping Validation | Kiểm tra toàn bộ chunk/ID/cùng tài liệu/scope/method/evidence | Không |
| 6. Contextualization | Tạo embedding_content sau khi Stage 5 qua; content nguồn bất biến | Không |
| 7. Embedding Generation | Tạo vector từ embedding_content, tái dùng fingerprint không đổi | Không; dùng ViLegalBERT |

Bản đặc tả cho phép LLM ở Stage 2.2–2.3 và Stage 4.3. Hai nhiệm vụ này có prompt,
schema và ngân sách khác nhau; không được gọi Procedure Extraction trên mọi
element, không được dùng LLM mapping trước khi hoàn thành hai lượt mapping đầu.

Candidate Identification nằm trong `backend/ingestion/candidate_regions.py`.
Nó dùng quan hệ cấu trúc, sự tồn tại của body và dấu hiệu trình bày/ấn bản để tách
metadata. Tiêu đề/chương đơn lẻ không trở thành thủ tục. Đoạn văn hoặc bảng chưa
có hierarchy vẫn được giữ như candidate mơ hồ; không loại chỉ vì thiếu tên Điều.
Candidate chỉ là vùng cần phân tích, chưa phải kết luận có thủ tục. Tổng số vùng
và các element bỏ qua được lưu trước request LLM đầu tiên, tránh hiển thị 0/0 khi
dịch vụ lỗi. Điều dài chỉ chia khi payload gồm metadata vượt ngân sách; các phần
vẫn mang candidate_id và ngữ cảnh cha.

`DOCUMENT_EXTRACTION_MAX_TOKENS=4096` và `DOCUMENT_MAPPING_MAX_TOKENS=1024` là
trần đầu ra, không phải lượng token đầu vào. `DOCUMENT_ANALYSIS_CONTEXT_CHARS`
giới hạn số ký tự payload; không gọi nó là số token chính xác. Việc giảm ngân sách
không bảo đảm hết lỗi 429/503 của nhà cung cấp.

Tác vụ v1 dừng trước chunking có thể tiếp tục bằng cách giữ parsing và khởi tạo
lại Stage 2. Tác vụ đã có chunk hoặc nguồn đã liên kết không được âm thầm ghi lại
theo pipeline mới. Không đổi schema/API cho lần điều chỉnh này.

Stage 5 hiện kiểm tra cả nội dung chunk với element/span nguồn và căn cứ của từng
phương pháp mapping. Tiêu đề chỉ nhận diện tên, không đủ để gán toàn bộ nội dung
bên dưới; cần bằng chứng body. Phạm vi chỉ đọc được một phần trong candidate dài
không được tự kế thừa thành phạm vi đầy đủ. Mapping của chunk gộp vẫn giữ đúng
element ID cho từng đoạn bằng chứng.

Dấu kiểm tra Stage 5 là fingerprint của nguồn, chunk, thủ tục và mapping, không
phải cờ boolean. Stage 6 và Stage 7 đối chiếu lại fingerprint; thay nội dung hoặc
mapping sau validation sẽ chặn tạo vector. Cập nhật vector thủ công cũng đi qua
hai gate này. Candidate dài ưu tiên cắt ở cuối câu, giữ fragment_start để truy
về đúng phần văn bản đã gửi.

## Sử dụng

1. Chạy migration: tại `backend`, dùng `..\.venv\Scripts\python.exe -m flask --app app:create_app db upgrade`.
2. Chạy lại ô API kho tri thức trong notebook Colab đã cập nhật. Không cần tải lại model nếu model/tokenizer vẫn có trong runtime.
3. Khởi động lại backend để nạp code mới. Pipeline mặc định bật; cần Gemini và embedding đã cấu hình.
4. Thêm tài liệu trong Quản lý tài liệu. Upload trả về sau khi giữ nguồn và tác vụ; chọn tài liệu để xem tiến độ.
5. Khi hoàn tất, mở từng thủ tục đề xuất, kiểm tra tên/mô tả, rồi Duyệt và tạo thủ tục.
6. Thủ tục mới chưa công bố; mở trang chi tiết để bóc tách trường, chỉnh sửa và duyệt theo luồng hiện có.

Nếu Gemini/Colab lỗi, nguồn và checkpoint được giữ. Bấm Tiếp tục để tiếp nối.
Worker vừa bị tắt nhưng trạng thái còn processing cần đợi lease 30 phút trước
khi worker mới được nhận việc. Đóng trang không hủy worker. Khởi động lại backend
không tự phục hồi mọi tác vụ; mở tài liệu và bấm Tiếp tục.

## Dữ liệu và an toàn nguồn

- `document_elements`: nội dung được nối dòng theo bố cục, span nguyên gốc trên trang, parent/order/type và layout nếu parser cung cấp.
- `document_analysis_jobs`: stage, checkpoint, phiên bản, thống kê và thông báo chờ.
- `procedure_candidates`: đề xuất và evidence; thay đổi của cán bộ lưu riêng trong review, không ghi đè bằng chứng máy trích xuất.
- `chunk_mappings`: scope, candidate IDs cùng tài liệu, method, evidence và version. Đây là mapping đề xuất, không thay thế liên kết nguồn đã công bố.
- `chunks`: content nguồn, structure, embedding_content, vector/profile/fingerprint.

Không có direct keyword matching để gán thủ tục. Regex dùng để nhận diện ranh
giới pháp lý; phân loại `content_kind` cũ chỉ phục vụ nhãn trường, không quyết định
chunk thuộc thủ tục nào. Chứng cứ nguyên văn giúp loại ID/quote bịa nhưng không
chứng minh model đã hiểu đúng toàn bộ pháp luật: vẫn cần người duyệt.

Tài liệu không có cấu trúc pháp lý được xử lý theo heading/paragraph/list/table.
Một điều quá dài được phân tích theo các vùng nhỏ có thông tin ancestor; tổng
hợp kết quả cùng tên được gộp evidence. Tên gần nghĩa nhưng khác chữ chưa được
tự gộp để tránh gộp nhầm. Các trường hợp này cần đối chiếu thủ công.

Không ép mọi chunk có thủ tục: general/unknown giữ danh sách rỗng. Quy định
general được dùng như ngữ cảnh hỗ trợ, không phải nguồn để tạo thủ tục độc lập.
Tham chiếu pháp lý vẫn do graph hiện tại xử lý, không tự gộp hai điều thành thủ tục.

## Giới hạn và kiểm thử

PDF scan có adapter OCR tùy chọn. Cài `backend/requirements-ocr.txt`, Tesseract và
traineddata `vie`/`eng`. Bản scan chưa được dùng để nghiệm thu; phát hiện scan hiện
dựa trên trang không có text, chưa có chỉ số chất lượng OCR tự động. PDF nhiều cột,
bảng phức tạp và chữ lỗi vẫn cần kiểm tra thứ tự đọc từ nguồn.

Worker là thread trong backend với lease/checkpoint PostgreSQL, chưa phải queue
độc lập. Không dùng Flask reloader cho các tác vụ dài. Phân loại LLM có thể tốn
nhiều lượt gọi khi tài liệu có nhiều vùng mơ hồ; log hiển thị request, stage,
phương pháp/scope và token usage khi provider cung cấp. Không tự ước lượng chi phí
khi chưa có bảng giá hoặc số usage.

Kiểm tra thực tế không ghi vào database:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_document_pipeline.py "C:\path\1017 Quydinh-kemtheo.signed.pdf" --output docs/1017_STRUCTURE_REPORT.json
# Gọi LLM theo từng vùng cho các Điều kiểm thử bắt buộc:
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_document_pipeline.py "C:\path\1017 Quydinh-kemtheo.signed.pdf" --llm --output docs/1017_PIPELINE_REPORT.json
# Toàn bộ vùng: thêm --articles all. Có dùng quota Gemini.
```

Report phân biệt số Điều, số vùng và số thủ tục; không lấy số Điều thay số thủ tục.
`evals/document_pipeline_1017_labels.json` ghi các trường hợp từ đặc tả, chưa phải
bộ nhãn thủ công đầy đủ. `evals/document_pipeline_metrics.py` tính precision/recall,
accuracy, duplicate/false assignment/unknown rate khi nhãn được đánh dấu verified;
không tự lấy dự đoán của model làm ground truth.
Không có bộ nhãn thủ công đầy đủ nên chưa báo cáo precision/recall hay tuyên bố
Procedure List hoàn toàn chính xác. Lượt kiểm tra live gần nhất bị Gemini trả
HTTP 503 sau các lần retry; xem JSON report để phân biệt với test logic offline.

## Contextual Retrieval với Qwen3-14B Thinking

Bật `CONTEXTUAL_RETRIEVAL_ENABLED=true` trong `backend/.env` để upload tài liệu
theo luồng đơn giản. Backend đọc nguồn và dùng semantic chunking hiện có.
Với mỗi chunk, Qwen nhận toàn bộ văn bản trích xuất từ tệp gốc và nguyên văn
chunk để sinh một mô tả ngắn. Backend ghép mô tả với nguyên văn để tạo chỉ mục
ViLegalBERT và BM25. Luồng này bỏ qua nhận diện thủ tục, gán thủ tục và quét
tham chiếu tự động. Nguyên văn và mô tả lưu riêng. Chatbot vẫn áp dụng phạm vi
thủ tục đã duyệt và dùng nguyên văn để trích dẫn.

1. Mở [notebook Qwen](../colab/Qwen3_Context_API.ipynb). Server dùng GPU khi
   CUDA khả dụng và dùng CPU trên runtime đủ RAM. GPU phù hợp hơn khi xử lý
   văn bản dài.
   Tạo Colab Secrets `NGROK_AUTHTOKEN` và `QWEN_CONTEXT_API_KEY` (ít nhất 24 ký
   tự). Chạy các ô và tải lên `colab/qwen_context_server.py` khi notebook yêu cầu.
2. Trong `backend/.env.colab`, đặt `CONTEXTUAL_LLM_BASE_URL` theo URL HTTPS
   kết thúc bằng `/v1` notebook in ra và `CONTEXTUAL_LLM_API_KEY` trùng với
   `QWEN_CONTEXT_API_KEY`. Giữ cấu hình `EMBEDDING_*` trỏ đến runtime
   ViLegalBERT có `/v1/token-counts`. Nên tách hai runtime nếu GPU thiếu bộ nhớ.
3. Áp dụng migration `c4617c4bd216` nếu database chưa có, rồi khởi động backend.
   Trong **Quản lý tài liệu**, tải một tài liệu ngắn và chọn **Xem đoạn và ngữ cảnh**
   để đối chiếu mô tả với nguyên văn. Bấm **Làm mới** để xem checkpoint mới nhất.
4. Với tài liệu đã có chunk, chọn **Cập nhật vector** hoặc chạy
   `python scripts/reindex_embeddings.py --document UUID --contextual`
   từ thư mục gốc. Lệnh tái sử dụng chunk ID và mô tả đã lưu. Khi Qwen hoặc
   ViLegalBERT gặp lỗi, tác vụ dừng tại chunk đó để có thể tiếp tục sau.

Backend đăng ký toàn văn một lần trên runtime Qwen, theo mã băm của nội dung
và prompt. Qwen tính trước phần toàn văn và giữ KV cache trên GPU. Yêu cầu cho
mỗi chunk chỉ gửi mã tài liệu và nguyên văn chunk. Backend xử lý lần lượt từng
tài liệu để Colab chỉ cần giữ một cache trong VRAM. Nếu runtime khởi động lại
hoặc đã chuyển sang tài liệu khác, backend tự đăng ký lại toàn văn khi nhận
cache miss. Những mô tả đã lưu trong database vẫn được dùng lại.
Server Qwen nạp cache ở nền và backend kiểm tra trạng thái. Thời gian chờ
tối đa mặc định là 1.800 giây, có thể cấu hình qua
`CONTEXTUAL_PREFILL_TIMEOUT_SECONDS` trong `backend/.env.colab`.

Để dùng Qwen cả trong hội thoại, đặt `LLM_PROVIDER=qwen_colab` và
`ANSWER_MODE=llm` trong `backend/.env.colab`. Backend dùng cùng URL và khóa
Qwen đã khai báo cho Contextual Retrieval. Khi đã khai báo URL Qwen và bỏ
trống `LLM_PROVIDER`, Qwen được chọn mặc định. Đặt
`LLM_PROVIDER=configured` để dùng lại cấu hình `LLM_*` của nhà cung cấp khác.
Qwen dùng Thinking khi trả lời hội thoại và gửi câu trả lời theo luồng SSE.
Các yêu cầu JSON nội bộ dùng chế độ non-thinking của cùng model.

Qwen chạy Thinking và gửi về mô tả cuối cùng. Server mặc định cho phép 32.768
token tính cả prompt và ngân sách sinh. Nếu toàn văn vượt giới hạn, có thể
khởi động với `--context-limit 65536` để bật YaRN trên GPU đủ bộ nhớ. Server
bổ sung toàn văn vào KV cache theo từng khối token. Nếu GPU thiếu VRAM, có thể
thêm `--offload-kv` để chuyển phần lớn KV cache sang RAM trên runtime CUDA.
Chế độ này cần đủ RAM và có thể sinh mô tả chậm hơn. Server
báo lỗi khi vượt giới hạn cấu hình. Phần contextual lập chỉ mục giữ cả mô tả
và nguyên văn, dùng các cửa sổ token của ViLegalBERT hiện có. Colab miễn phí
cấp GPU theo khả năng hiện thời và phiên có thể hết thời gian.

Để đánh giá, cung cấp JSONL với một dòng mỗi câu hỏi. Trường `relevance` ánh
xạ ID chunk đã kiểm chứng sang điểm nguyên từ 1 đến 5. Có thể dùng điểm 1 cho
mọi chunk liên quan khi chỉ có nhãn nhị phân. Hai trường tùy chọn
`jurisdiction` và `as_of` (YYYY-MM-DD) cố định phạm vi truy xuất.

```json
{"query":"Cơ quan nào lập hồ sơ thu hồi đất?","procedure_id":"UUID-thu-tuc","relevance":{"UUID-chunk":2}}
```

Chạy `python scripts/evaluate_contextual_retrieval.py duong-dan-questions.jsonl`.
Hai biến thể dùng cùng tập chunk đủ điều kiện lập chỉ mục, ViLegalBERT, BM25,
RRF và ngưỡng cosine. Baseline embed nguyên văn, biến thể thử nghiệm embed
mô tả cộng nguyên văn. Chỉ số gồm Recall@5, Recall@10, MRR@10 và nDCG@10.
