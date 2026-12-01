# Chatbot RAG tra cứu thủ tục hành chính

Ứng dụng tra cứu thủ tục hành chính từ văn bản nguồn. Frontend React gọi API Flask qua proxy Vite. PostgreSQL lưu tệp gốc, văn bản, cấu trúc tài liệu, chunk, vector, thủ tục, bản nháp và hội thoại. Flask gọi ViLegalBERT để tạo embedding và Qwen3-4B để tổng hợp nội dung qua API Colab, sử dụng tunnel ngrok và khóa Bearer dùng chung.

## Pipeline xử lý

```mermaid
flowchart TD
    subgraph P1["1. Tạo cơ sở tri thức dùng chung"]
        A[Tải tài liệu] --> B[Đọc văn bản và nhận diện cấu trúc]
        B --> C[Chia chunk, tạo embedding và lưu vào kho]
    end
    subgraph P2["2. Tạo cơ sở tri thức cho thủ tục"]
        P[Tên và mô tả thủ tục] --> D[Chọn vùng mốc và mở rộng theo dẫn chiếu]
        D --> E[Lưu phạm vi chunk của thủ tục]
        E --> F[Bóc tách các trường và tổng hợp quy trình]
        F --> G[Nhân sự duyệt và công bố thủ tục]
    end
    subgraph P3["3. Hội thoại"]
        Q[Câu hỏi và lịch sử hội thoại] --> I[Xác định thủ tục]
        I --> J[Truy xuất nguồn trong phạm vi thủ tục]
        J --> K[Qwen trả lời kèm nguồn]
        K --> L[Lưu hội thoại và trả kết quả qua SSE]
    end
    C --> D
    G --> I
    E --> J
```

### 1. Tạo cơ sở tri thức dùng chung

Cơ sở tri thức dùng chung là kho tài liệu và chunk đã lập chỉ mục mà nhiều thủ tục có thể dùng lại. Kho chứa cả nội dung của từng thủ tục, quy định chung, phụ lục và biểu mẫu. Vai trò `procedure` hoặc `shared` của chunk được xác định khi xây cơ sở tri thức cho một thủ tục cụ thể.

#### Đầu vào

Nhân sự gửi biểu mẫu multipart gồm `title` và `file` qua `POST /api/manage/documents`. Tệp có định dạng PDF, DOCX, TXT hoặc MD, tối đa 20 MB. Văn bản đọc được phải có nội dung và tối đa 300.000 ký tự.

#### Xử lý

1. **Kiểm tra lần tải.** Backend tính SHA-256 từ tệp và đối chiếu cùng tên tài liệu. Tài liệu đã hoàn tất được trả lại ngay. Tài liệu đang xử lý được tiếp tục từ các chunk còn thiếu vector.
2. **Đọc văn bản.** PDF được trích theo bố cục từng trang và ghi vị trí bắt đầu của mỗi trang. DOCX được đọc theo thứ tự đoạn và bảng, giữ mốc tiêu đề từ kiểu định dạng. TXT và MD được giải mã UTF-8. Nếu phát hiện PDF ảnh cần OCR, API trả lỗi 422 kèm hướng dẫn OCR trước khi tải lại.
3. **Tìm ranh giới và dẫn chiếu.** Backend duyệt từng dòng, nhận diện tiêu đề Phần/Chương/Mục/Điều, dấu hiệu Khoản/Điểm, phụ lục và mẫu. Tiêu đề như “Quy định chung” hoặc “Thủ tục” giúp phân loại vùng. Các dòng bắt đầu bằng cụm dẫn chiếu được kiểm tra để tránh cắt nhầm thành tiêu đề. Mỗi đơn vị giữ vùng cha, vị trí pháp lý tương ứng và các dẫn chiếu tìm được trong nội dung. Số hiệu văn bản được lấy từ tên tài liệu hoặc dòng bắt đầu bằng “Số:” trong 15 dòng đầu.
4. **Chia và lưu chunk.** Backend cắt đơn vị văn bản theo mốc trang PDF, rồi chia từng phần thành đoạn tối đa 650 ký tự. Với đoạn dài, hệ thống tìm khoảng trắng gần giới hạn cắt và dùng phần chồng lấn 75 ký tự trước khi bỏ khoảng trắng ở hai đầu. Tệp, văn bản, cấu trúc và các chunk được lưu khi tài liệu còn ở trạng thái `indexing`.
5. **Tạo embedding.** Flask ghép tiêu đề ngữ cảnh với nội dung chunk và gửi tối đa 16 chuỗi mỗi lần tới `/embed`. Colab tách từ tiếng Việt, mã hóa token, chia chuỗi theo giới hạn vị trí của ViLegalBERT và suy luận theo lô. Notebook cộng biểu diễn của các token nội dung theo chuỗi gốc, bỏ padding và token đặc biệt khi có token nội dung, rồi chuẩn hóa L2 thành một vector mỗi chuỗi. Flask kiểm tra số lượng, kích thước và giá trị vector trước khi lưu từng lô. Nếu Colab gián đoạn, **Tiếp tục xử lý** gửi lại tài liệu và dùng các lô đã lưu.

#### Đầu ra

PostgreSQL có bản ghi `Document` gồm tệp gốc, văn bản và `_rag_layout` với cây vùng và vị trí từng chunk. Mỗi `Chunk` có ID, nội dung, thứ tự, ngữ cảnh và vector. Các vị trí trong `_rag_layout` cho biết khoảng ký tự, trang PDF, vùng, Điều/Khoản/Điểm và dẫn chiếu nếu có. API trả thông tin tài liệu và đường dẫn mở tệp. Backend chuyển tài liệu sang `active` khi đã lưu đủ vector.

Mã nguồn nằm trong [bộ đọc và vector hóa tài liệu](backend/ingestion/documents.py) và [bộ nhận diện cấu trúc](backend/ingestion/layout.py).

### 2. Tạo cơ sở tri thức cho thủ tục

#### Đầu vào

Nhân sự tạo thủ tục ở trạng thái `draft` bằng tên tối đa 500 ký tự và mô tả tối đa 5.000 ký tự. Nút **Tạo cơ sở tri thức** gọi `POST /api/manage/procedures/<id>/knowledge` với ID thủ tục. Backend đọc tên, mô tả, danh sách tài liệu nguồn và địa bàn của thủ tục nếu có, cùng các chunk và vector đã lưu.

#### Xử lý

##### Xác định phạm vi nguồn của thủ tục

1. **Lọc tài liệu.** Backend lấy chunk từ tài liệu `active`, kiểm tra khoảng hiệu lực theo ngày hiện tại tại UTC+7 và đối chiếu địa bàn nếu cả tài liệu và thủ tục có thông tin này.
2. **Tìm vùng mốc.** Truy vấn ghép tên và tối đa 1.200 ký tự mô tả. Backend loại quy định chung, phụ lục và mẫu khỏi tập ứng viên mốc, rồi giới hạn theo danh sách tài liệu nguồn nếu đã có. Backend dùng cách xếp hạng mô tả bên dưới. Nếu có tiêu đề chứa đúng cụm tên thủ tục đã chuẩn hóa, chỉ các vùng khớp được xét tiếp. Hệ thống chọn tối đa ba vùng khác nhau và dừng khi điểm của ứng viên tiếp theo thấp hơn 55% điểm cao nhất.
3. **Mở rộng phạm vi.** Backend gắn vai trò `procedure` cho chunk từ vùng mốc và các vùng con phù hợp. Quy định chung được thêm với vai trò `shared` khi có nhắc tên thủ tục hoặc thuộc phạm vi áp dụng phù hợp trong tài liệu có vùng mốc.
4. **Lần theo dẫn chiếu.** Với mỗi đoạn đã chọn, backend tìm Điều/Khoản/Điểm, phụ lục hoặc mẫu được nhắc đến trong cùng văn bản, hoặc đối chiếu mã để xác định văn bản khác. Các đoạn đích được thêm dưới vai trò `shared` và tiếp tục được kiểm tra dẫn chiếu. Backend theo dõi các dẫn chiếu đã xét để tránh vòng lặp và bỏ qua trường hợp thiếu căn cứ xác định tài liệu đích.
5. **Kiểm tra trước khi lưu.** Backend tính chữ ký SHA-256 từ thông tin thủ tục và trạng thái tài liệu đủ điều kiện. API trả 422 nếu thiếu đoạn thuộc vùng thủ tục, hoặc 409 nếu thông tin dùng để tính chữ ký thay đổi trong lúc xây dựng. Nút **Xây lại cơ sở tri thức** chạy lại các bước này.

Xem [xây dựng cơ sở tri thức](backend/rag/knowledge.py) và [xử lý dẫn chiếu](backend/rag/retrieval.py).

##### Xếp hạng và ghép ngữ cảnh

Truy vấn gồm tên và mô tả thủ tục, có thể nối thêm nhãn trường khi bóc tách hoặc câu hỏi khi chat. Tập ứng viên là các chunk đủ điều kiện trong kho khi tìm vùng mốc, hoặc các chunk khả dụng trong cơ sở tri thức đã lưu khi bóc tách và hỏi đáp.

1. **Lập chỉ mục từ khóa trong tập ứng viên.** Backend chuẩn hóa chữ thường, bỏ dấu tiếng Việt, đổi `đ` thành `d` và bỏ một số từ phổ biến. Chỉ mục kết hợp tên tài liệu, tiêu đề ngữ cảnh, vị trí pháp lý, mã văn bản và nội dung chunk. BM25 dùng tần suất từ trong chunk, số chunk có từ đó và độ dài tương đối của chunk.
2. **Tính điểm kết hợp.** Điểm cơ sở là `log1p(BM25(truy vấn)) + max(0, cosine)`. Khi tìm vùng mốc, tiêu đề khớp tên thủ tục được cộng 2 điểm và tài liệu nguồn ưu tiên được cộng 0,5 điểm. Khi ghép ngữ cảnh, backend cộng `log1p(BM25(nhãn trường hoặc câu hỏi))`. Nếu dịch vụ embedding truy vấn trả lỗi 502 hoặc 503, thành phần cosine bằng 0. Khi bằng điểm, backend dùng ID tài liệu và vị trí chunk để sắp thứ tự.
3. **Bổ sung các đoạn liên quan.** Khi ghép ngữ cảnh, backend lấy ba chunk hạng đầu, thêm tối đa ba chunk được chúng dẫn chiếu và một đoạn quy định chung đã xếp hạng. Với trường hồ sơ, backend xét thêm tối đa tám đoạn gần mỗi chunk hạng đầu trong cùng vùng và cùng Điều/Khoản để giữ các giấy tờ trong danh sách. Backend tiếp tục lấy đoạn cùng đơn vị văn bản và dùng các đoạn còn lại theo thứ hạng để lấp chỗ. Danh sách được khử trùng lặp theo ID và giới hạn 12 chunk.
4. **Đóng gói nguồn.** Backend sắp lại theo ID tài liệu và vị trí gốc, sau đó đánh số trích dẫn từ 1.

Khi tìm vùng mốc, bước xếp hạng trả các cặp điểm và chunk để bộ tạo tri thức chọn vùng. Khi ghép ngữ cảnh, kết quả là mảng `sources` gồm tối đa 12 đoạn, mỗi đoạn có `citation`, `chunk_id`, `document_id`, nội dung gốc, trang, vị trí pháp lý, vai trò nguồn và URL mở tài liệu. Mảng rỗng biểu thị thiếu đoạn phù hợp.

Xem [xếp hạng và dựng ngữ cảnh](backend/rag/retrieval.py).

##### Bóc tách từng trường và tổng hợp quy trình

ID thủ tục, cơ sở tri thức đã lưu và tiến độ bản nháp `completed`. Khi bấm **Tạo thông tin thủ tục**, frontend gọi `POST /api/manage/procedures/<id>/draft` theo từng trường.

| Thứ tự | Trường | Nội dung |
| --- | --- | --- |
| 1 | `applicable_subjects` | Đối tượng áp dụng |
| 2 | `prerequisites` | Điều kiện thực hiện |
| 3 | `fee` | Lệ phí, miễn giảm và thời điểm nộp |
| 4 | `processing_time` | Các mốc thời gian xử lý |
| 5 | `required_documents` | Giấy tờ và biểu mẫu |
| 6 | `receiving_agency` | Cơ quan tiếp nhận và cách nộp |
| 7 | `process_description` | Hướng dẫn từ chuẩn bị hồ sơ tới nhận kết quả |

1. **Xác định trường tiếp theo.** Backend lấy bản nháp mới nhất và dùng lại khi chữ ký trùng với cơ sở tri thức hiện tại. `completed` đếm số trường đã xử lý, kể cả trường trống hoặc bị bỏ qua. Nếu bản nháp mới nhất thiếu hoặc khác chữ ký, tiến độ bắt đầu từ 0.
2. **Truy xuất và bóc tách sáu trường đầu.** Backend ghép tên, mô tả và nhãn trường thành truy vấn rồi dựng `sources` theo các bước xếp hạng và ghép ngữ cảnh ở trên. Nếu không có nguồn phù hợp, trường nhận cảnh báo `no_sources` và bỏ qua lượt gọi Qwen. Khi có nguồn, backend gửi `{procedure, field, sources}` cùng prompt yêu cầu giữ số liệu, điều kiện áp dụng và ngoại lệ. Lệ phí, thời gian xử lý và hồ sơ có prompt bổ sung. Qwen chạy với chế độ suy luận tắt, tối đa 1.600 token sinh cho hồ sơ và 800 token cho mỗi trường còn lại trong nhóm này. [Prompt bóc tách](backend/rag/prompts/extraction.md), [các prompt theo trường](backend/rag/prompts)
3. **Kiểm tra kết quả bóc tách.** Backend đọc đối tượng JSON `{"value": "...", "chunk_ids": ["..."]}`, chấp nhận chuỗi hoặc `null` cho `value` và chỉ giữ các ID xuất hiện trong `sources`. Mỗi tham chiếu hợp lệ được lưu dưới dạng `{chunk_id, document_id}`. Nếu giá trị có nội dung nhưng thiếu ID hợp lệ, backend giữ nội dung với cảnh báo `unverified`. Phản hồi rỗng hoặc sai định dạng được gắn `empty` hoặc `invalid_format`. Backend giữ giá trị khôi phục được để nhân sự kiểm tra.
4. **Tổng hợp hướng dẫn.** Với `process_description`, backend đưa các giá trị hiện có vào `extracted_fields`. Qwen sắp nội dung thành các bước thực hiện với giới hạn 1.600 token sinh. Kết quả gồm khóa `value`. Trường này có thể được chạy lại riêng sau khi hoàn tất lượt xử lý bảy trường. [Prompt tổng hợp quy trình](backend/rag/prompts/process_description.md)
5. **Lưu tiến độ.** Backend kiểm tra chữ ký và tiến độ bản nháp một lần nữa trước khi ghi. Mỗi trường hoàn tất được lưu ngay để lần mở sau có thể tiếp tục. Nếu dữ liệu đã thay đổi trong lúc xử lý, API trả 409 để frontend mở lại bản nháp.

`Draft.proposal` lưu giá trị từng trường. `Draft.evidence` lưu chữ ký cơ sở tri thức, tiến độ, `field_sources` và `field_warnings`. API trả `{id, completed, total, values, field_warnings}` cho giao diện quản trị, với `total` bằng 7.

Xem [trích xuất từng trường](backend/rag/extraction.py) và [API quản trị](backend/routes/manage.py).

##### Duyệt và công bố thủ tục

Nhân sự xem bản nháp, đối chiếu giá trị và cảnh báo, rồi gửi quyết định `approve` hoặc `reject` qua `POST /api/manage/procedures/<id>/draft/<draft_id>/<decision>`. Giao diện gửi `allow_partial: true` khi duyệt bản nháp còn dở.

1. Backend kiểm tra ID có thuộc bản nháp mới nhất. Khi duyệt, bản nháp phải có chữ ký trùng với cơ sở tri thức hiện tại và đã xử lý đủ trường, hoặc có giá trị đã lưu và được yêu cầu duyệt một phần.
2. Khi duyệt, hệ thống ghép các giá trị vào thủ tục, cập nhật trích dẫn cấp trường và xóa tham chiếu cũ của những trường được cập nhật mà thiếu nguồn hợp lệ. Thủ tục chuyển sang `active`. Sau quyết định duyệt hoặc hủy, backend xóa bản nháp.
3. Khi mở bản tóm tắt qua `GET /api/procedures/<id>/summary`, backend đọc giá trị đã lưu, tìm lại các chunk trích dẫn còn khả dụng và đánh số nguồn. Nếu dùng `process_description` để hiển thị quy trình, backend chuyển mỗi dòng có nội dung thành một bước.

#### Đầu ra

- **Phạm vi đã lưu.** `Procedure.fields._knowledge` giữ `signature`, danh sách `roots` gồm ID tài liệu nguồn và tài liệu chứa vùng mốc, cùng ánh xạ `chunks` từ ID đoạn sang vai trò `procedure` hoặc `shared`. API tạo cơ sở tri thức trả số đoạn theo từng vai trò. Bóc tách và hội thoại dùng ánh xạ này để truy xuất nội dung và vector.
- **Thủ tục đã công bố.** Sau khi nhân sự duyệt, thủ tục xuất hiện trong danh mục tra cứu. API tóm tắt trả thông tin thủ tục, diễn giải, điều kiện, lệ phí, thời gian xử lý, các bước và nguồn. Quyết định hủy chỉ xóa bản nháp.

Xem [API duyệt bản nháp](backend/routes/manage.py) và [API tóm tắt](backend/routes/knowledge.py).

### 3. Hội thoại

#### Đầu vào

`POST /api/chat` nhận `message` từ 1 đến 4.000 ký tự, cùng các trường tùy chọn `conversation_id`, `procedure_id`, ngày tra cứu `as_of` và địa bàn `jurisdiction`. Backend đọc lịch sử thuộc tài khoản đang đăng nhập nếu có ID hội thoại.

#### Xử lý

1. **Xác định thủ tục.** Nếu có `procedure_id`, backend kiểm tra thủ tục đã công bố. Nếu chưa chọn, hệ thống tìm cụm khớp tên, mã hoặc bí danh trong danh mục. Khi chưa có kết quả theo tên, backend tính số từ trùng và xét thủ tục từ lượt trước đối với câu hỏi nối tiếp. Sau đó, hệ thống có thể so embedding câu hỏi với các chunk vai trò `procedure`. Để tự chọn theo ngữ nghĩa, điểm cao nhất phải đạt 0,55 và hơn điểm thứ hai ít nhất 0,08. Nếu chưa xác định được, chatbot hỏi lại và có thể gợi ý tối đa ba ứng viên.
2. **Dựng ngữ cảnh trả lời.** Backend đọc các chunk trong cơ sở tri thức đã lưu, lọc theo trạng thái tài liệu, ngày hiệu lực và địa bàn. Truy vấn ghép tên, mô tả và câu hỏi rồi dùng BM25 kết hợp cosine để xếp hạng và ghép tối đa 12 đoạn theo pipeline 2. Khi thiếu cơ sở tri thức hoặc thiếu đoạn phù hợp, chatbot trả thông báo tương ứng.
3. **Sinh câu trả lời.** Backend gửi câu hỏi, tên thủ tục, ngày tra cứu, tối đa bốn tin nhắn gần nhất đã cắt còn tối đa 500 ký tự mỗi tin và các nguồn đã đánh số. Qwen chạy với chế độ suy luận bật và tối đa 3.000 token sinh. Colab dựng đầu vào theo mẫu hội thoại, kiểm tra tổng độ dài đầu vào và giới hạn sinh tối đa 16.000 token, rồi lấy phần trả lời sau dấu kết thúc suy luận. [Prompt trả lời](backend/rag/prompts/answer.md), [notebook xử lý mô hình](colab/RAG_Models.ipynb)
4. **Kiểm tra trích dẫn và lưu.** Flask đối chiếu từng số `[n]` xuất hiện trong câu trả lời với danh sách nguồn. Nếu xuất hiện số ngoài danh sách hoặc lời gọi Qwen trả lỗi 502/503, hệ thống dùng thông báo tương ứng và giữ các nguồn cho người dùng đối chiếu. Flask lưu câu hỏi, câu trả lời, nguồn và dữ liệu thủ tục hoặc ứng viên vào hội thoại.

#### Đầu ra

Sau khi lưu, API trả một sự kiện SSE gồm `conversation_id`, `message_id`, toàn bộ câu trả lời trong `delta`, `sources`, `answer_data` và `saved`, rồi gửi `[DONE]`. Với mỗi nguồn, người dùng có thể mở văn bản quanh chunk được trích hoặc mở tệp gốc tại trang tương ứng nếu nguồn có mốc trang PDF.

Xem [pipeline trả lời](backend/rag/pipeline.py), [API hội thoại và nguồn](backend/routes/knowledge.py) và [kết nối Colab](backend/rag/remote.py).

## Chạy mô hình trên Colab

1. Mở [colab/RAG_Models.ipynb](colab/RAG_Models.ipynb). Dùng GPU khi muốn chạy Qwen. ViLegalBERT có thể tạo vector trên runtime CPU.
2. Thêm các Colab Secrets bên dưới và cấp quyền truy cập cho notebook.

   | Tên | Giá trị |
   | --- | --- |
   | `NGROK_AUTHTOKEN` | Token ngrok của bạn. |
   | `NGROK_DOMAIN` | Domain ngrok bạn đã có. |
   | `COLAB_API_KEY` | Chuỗi bí mật do bạn đặt, dùng chung với backend. |

3. Chạy ô cài thư viện rồi chạy ô đăng nhập Hugging Face. Mở đường dẫn hiện ra, điền mã xác thực và xác nhận bằng tài khoản có quyền tải ViLegalBERT. Chạy các ô tải ViLegalBERT, tạo API và mở tunnel. Ô cuối nạp sẵn Qwen trên GPU nếu cần bóc tách hoặc hỏi đáp.

## Chạy trên máy local

Giữ cấu hình PostgreSQL `DATABASE_URL` hiện có trong `backend/.env` và thêm:

```dotenv
COLAB_URL=https://ten-mien-cua-ban.ngrok-free.app
COLAB_API_KEY=gia-tri-giong-colab-secret
```

Với database PostgreSQL đã khởi tạo trước đây, áp dụng [migration giới hạn tên thủ tục](backend/migrations/20261129_procedure_name_length.sql) để hỗ trợ tên đến 500 ký tự.

Từ thư mục gốc repo, chạy backend trong PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\.venv\Scripts\python.exe -X utf8 -m flask --app app:create_app run --host 127.0.0.1 --port 5000
```

Mở terminal khác ở thư mục gốc và chạy frontend:

```powershell
cd frontend
npm ci
npm run dev
```

## Dùng thử

1. Đăng nhập bằng tài khoản nhân sự và tải một tài liệu mô tả thủ tục.
2. Tạo thủ tục bằng tên và mô tả, sau đó bấm **Tạo cơ sở tri thức**.
3. Bấm **Tạo thông tin thủ tục**, đối chiếu nội dung bản nháp với tài liệu rồi bấm **Duyệt và lưu**.
4. Mở chat, hỏi về hồ sơ hoặc lệ phí của thủ tục vừa duyệt và mở một đoạn trích để kiểm tra nguồn.

Terminal backend và đầu ra notebook hiển thị thời gian UTC+7, công việc hiện tại và số mục đã xử lý trên tổng số mục. Chat gửi kết quả qua SSE sau khi Qwen hoàn tất câu trả lời.

Kiểm thử backend với phản hồi mô hình giả lập:

```powershell
cd backend
..\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests
```
