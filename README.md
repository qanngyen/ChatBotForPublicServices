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
        E --> F[Bóc tách các riêng từng trường và tổng hợp quy trình]
        F --> G[Nhân sự duyệt và công bố thủ tục]
    end
    subgraph P3["3. Hội thoại"]
        Q[Câu hỏi và lịch sử hội thoại] --> I[Qwen đề xuất các thủ tục và trường hợp áp dụng]
        I --> M[Người dùng chọn thủ tục]
        M --> N[Chọn các trường và xác nhận]
        N --> J[Truy xuất chunk riêng cho từng trường]
        J --> K[Qwen trả lời từng trường kèm nguồn]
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

##### Bước 1. Kiểm tra lần tải

**Vì sao.** Việc nhận ra cùng một lần tải giúp tránh lưu trùng và cho phép tiếp tục vector hóa sau khi Colab bị gián đoạn.

**Xử lý.** `upload()` đọc tên và tối đa 20 MB cộng một byte để kiểm tra giới hạn. Hàm tính SHA-256 từ byte gốc rồi tìm bản ghi có cùng `title` và mã băm khớp `pending_upload` hoặc `_file_digest`. Bản ghi đã hoàn tất được trả ngay. Bản ghi đang xử lý được chuyển thẳng đến `vectorize()`. Chỉ tệp mới đi qua bước đọc.

**Đầu ra.** Một bản ghi đã có để trả về hoặc tiếp tục xử lý, hoặc dữ liệu tệp mới để chuyển vào `read_source()`.

##### Bước 2. Đọc văn bản

**Vì sao.** Bộ nhận diện cấu trúc cần một chuỗi văn bản để duyệt từng dòng. Mốc trang giúp gắn số trang vào trích dẫn PDF. Mốc tiêu đề DOCX giúp nhận ra ranh giới ngay cả khi tiêu đề thiếu số hiệu như “Điều 1”.

**Xử lý.** `read_source(filename, data)` chọn cách đọc theo phần mở rộng.

- **PDF.** Hàm duyệt `PdfReader(BytesIO(data)).pages` theo thứ tự, bắt đầu với `offset = 0`. Trước mỗi trang, nó thêm `offset` vào `pages`. Nó gọi `page.extract_text(extraction_mode="layout")`, dùng chuỗi rỗng nếu kết quả thiếu và gọi `strip()`. Nếu trang có ảnh và chuỗi rỗng hoặc khớp `re.fullmatch(r"\d+", part)`, hàm dừng và API trả 422 kèm hướng dẫn OCR. Với trang đọc được, hàm lưu chuỗi và tăng `offset` thêm `len(part) + 2` để tính cả hai ký tự xuống dòng. Cuối cùng, nó nối các trang bằng `"\n\n"`. `headings` giữ giá trị `set()`.
- **DOCX.** Hàm duyệt `iter_inner_content()` theo thứ tự đoạn và bảng. Với bảng, nó nối các ô trong mỗi hàng bằng `" | "` rồi nối hàng bằng một ký tự xuống dòng. Với đoạn văn, nó lấy `item.text` và kiểm tra trực tiếp `item.style.name.casefold().startswith(("heading", "title", "tiêu đề"))` nếu có kiểu đoạn. Khi khớp, nó thêm `offset` của đoạn vào `headings`. Các phần được nối bằng một ký tự xuống dòng. `pages` giữ giá trị `[]`.
- **TXT và MD.** Hàm dùng `data.decode("utf-8-sig")`, với `pages = []` và `headings = set()`. Với mọi định dạng, nó bỏ ký tự null và trả 422 nếu văn bản rỗng hoặc dài hơn 300.000 ký tự.

**Đầu ra.** Bộ ba `(text, pages, headings)`. `text` là toàn bộ văn bản đã trích, `pages` là danh sách mốc ký tự bắt đầu từng trang PDF, còn `headings` là tập mốc ký tự của các đoạn có kiểu tiêu đề trong DOCX. Ví dụ hai trang có nội dung lần lượt là `Hồ sơ` và `Lệ phí` cho kết quả `("Hồ sơ\n\nLệ phí", [0, 7], set())`. Số trang suy ra từ `len(pages)`. Việc nhận diện các dòng pháp lý như `Điều 1. Hồ sơ` nằm ở bước 3.

##### Bước 3. Nhận diện cấu trúc và dẫn chiếu

**Vì sao.** Ranh giới pháp lý giúp giữ đúng Điều/Khoản/Điểm khi chia đoạn, xác định nội dung thuộc thủ tục nào và tìm các điều khoản hoặc mẫu mà văn bản viện dẫn.

**Xử lý.** `structure()` gọi `build_layout(text, pages, split_unit, headings)`.

1. `legal_title()` chuẩn hóa Unicode NFC, gộp khoảng trắng và bỏ dấu tiêu đề Markdown ở đầu dòng hoặc cặp dấu in đậm bọc dòng. `build_layout()` kiểm tra từng dòng bằng biểu thức chính quy `HEADING` cho nhãn Phần, Chương, Mục, Tiểu mục, Điều, Khoản, Phụ lục và Mẫu theo sau bằng số hoặc số La Mã. Với Điều có chữ theo sau số, phần chữ phải mở đầu bằng dấu phân cách như dấu chấm hoặc hai chấm. Các đuôi bắt đầu bằng từ dẫn chiếu như “của”, “theo” đối với Mẫu hoặc “ban hành kèm theo” được xử lý theo điều kiện của từng nhãn.
2. Trong một Điều, các dòng dạng `1.` hoặc `1)` có thể mở Khoản và dòng dạng `a)` có thể mở Điểm. Dòng có mốc heading DOCX, dấu tiêu đề Markdown, dòng “Phụ lục” hoặc “Biểu mẫu”, hay dòng in hoa khớp kiểu tiêu đề được xét làm ranh giới riêng. Mỗi ranh giới kết thúc đơn vị trước đó và cập nhật vùng cha hoặc vị trí pháp lý hiện tại.
3. `region_type()` kiểm tra đầu tiêu đề. “Quy định chung”, “Nguyên tắc chung”, “Phạm vi điều chỉnh” và “Giải thích từ ngữ” cho `general`. Các cụm mở đầu như “Trình tự”, “Thủ tục”, “Cấp” hoặc “Đăng ký” cho `procedure`. Vùng khác có thể mang loại `unknown`, kế thừa phạm vi quy định chung hoặc nằm trong phụ lục tùy cấu trúc hiện tại. Tiêu đề Phụ lục và Mẫu có nhánh riêng.
4. `references()` tìm các mẫu như `điểm a khoản 2 Điều 5`, `Điều này`, `mẫu số 01` và `Phụ lục II`. Với “Điều này”, hàm lấy số Điều hiện tại. Hàm dò tối đa 115 ký tự sau mẫu, dừng ở dấu chấm, chấm phẩy, xuống dòng hoặc mẫu dẫn chiếu tiếp theo theo biểu thức trong code, để tìm mã văn bản hoặc phụ lục đi kèm. Riêng số hiệu của chính tệp được `upload()` lấy từ tên tài liệu hoặc dòng bắt đầu bằng “Số:” trong 15 dòng đầu.

**Đầu ra.** Cây vùng có `title`, `kind` và `parent`, cùng các đơn vị có khoảng ký tự, vị trí Điều/Khoản/Điểm, phụ lục, mẫu và danh sách dẫn chiếu để tạo chunk.

##### Bước 4. Chia và lưu chunk

**Vì sao.** Truy xuất và trích dẫn cần đoạn đủ nhỏ để xếp hạng riêng, có vị trí để mở lại đúng nguồn.

**Xử lý.** `build_layout()` cắt từng đơn vị tại các mốc trang PDF nằm bên trong đơn vị. `split_unit()` chia mỗi phần thành đoạn tối đa 650 ký tự. Nếu còn nội dung, nó tìm khoảng trắng cuối cùng trong nửa sau của đoạn để đặt điểm cắt nếu có. Đoạn kế tiếp bắt đầu tại điểm cắt lùi lại 75 ký tự. Hàm bỏ khoảng trắng hai đầu, bỏ đoạn rỗng và hiệu chỉnh vị trí bắt đầu theo số ký tự đã bỏ. `structure()` lưu `_rag_layout` và tạo một `Chunk` cho mỗi đoạn với `vector=[]`.

**Đầu ra.** Tài liệu ở trạng thái `indexing` và danh sách chunk có thứ tự, nội dung, tiêu đề ngữ cảnh, khoảng ký tự, trang và vị trí pháp lý.

##### Bước 5. Tạo embedding

**Vì sao.** Vector cho phép tìm nội dung gần nghĩa với câu hỏi, kể cả khi hai bên dùng từ khác nhau.

**Xử lý.** `vectorize()` lấy các chunk có vector rỗng, ghép `contextual_description` với `content` và gửi tối đa 16 chuỗi mỗi lô đến `/embed`. Colab tách từ tiếng Việt, mã hóa token và chia cửa sổ theo `max_position_embeddings - 4`. ViLegalBERT tạo biểu diễn token. Notebook cộng biểu diễn token nội dung theo chuỗi gốc, loại padding và token đặc biệt khi có token nội dung, rồi chuẩn hóa L2. Flask kiểm tra số vector, độ dài nhất quán, phần tử hữu hạn và vector khác vector không trước khi lưu mỗi lô.

**Đầu ra.** Mỗi chunk có một vector. Khi hoàn tất, tài liệu chuyển sang `active`, xóa `pending_upload` và nhận mã phiên bản `_knowledge_revision`. Nếu một lô lỗi, các lô đã lưu vẫn dùng được khi bấm **Tiếp tục xử lý**.

#### Đầu ra

PostgreSQL có bản ghi `Document` gồm tệp gốc, văn bản và `_rag_layout` với cây vùng và vị trí từng chunk. Mỗi `Chunk` có ID, nội dung, thứ tự, ngữ cảnh và vector. Các vị trí trong `_rag_layout` cho biết khoảng ký tự, trang PDF, vùng, Điều/Khoản/Điểm và dẫn chiếu nếu có. API trả thông tin tài liệu và đường dẫn mở tệp. Backend chuyển tài liệu sang `active` khi đã lưu đủ vector.

Mã nguồn nằm trong [bộ đọc và vector hóa tài liệu](backend/ingestion/documents.py) và [bộ nhận diện cấu trúc](backend/ingestion/layout.py).

### 2. Tạo cơ sở tri thức cho thủ tục

#### Đầu vào

Nhân sự tạo thủ tục ở trạng thái `draft` bằng tên tối đa 500 ký tự và mô tả tối đa 5.000 ký tự. Nút **Tạo cơ sở tri thức** gọi `POST /api/manage/procedures/<id>/knowledge` với ID thủ tục. Backend đọc tên, mô tả, danh sách tài liệu nguồn và địa bàn của thủ tục nếu có, cùng các chunk và vector đã lưu.

#### Xử lý

##### Xác định phạm vi nguồn của thủ tục

1. **Lọc tài liệu**

   **Vì sao.** Giới hạn nguồn theo thời điểm và địa bàn áp dụng.

   **Xử lý.** `visible_rows()` giữ tài liệu `active`, bỏ bản ghi có `pending_upload` mà thiếu `_rag_layout`, rồi so ngày tra cứu với hai đầu mút hiệu lực theo điều kiện bao gồm cả ngày đầu và ngày cuối. Backend lấy chunk từ tài liệu `active`, kiểm tra khoảng hiệu lực theo ngày hiện tại tại UTC+7 và đối chiếu địa bàn nếu cả tài liệu và thủ tục có thông tin này.

   **Đầu ra.** Các cặp chunk và tài liệu đủ điều kiện.
2. **Tìm vùng mốc**

   **Vì sao.** Xác định phần văn bản mô tả trực tiếp thủ tục để giới hạn phạm vi tìm kiếm.

   **Xử lý.** `Search.seeds()` dùng khóa vùng gồm ID tài liệu và ID vùng để mỗi vùng chỉ có một mốc. Truy vấn ghép tên và tối đa 1.200 ký tự mô tả. Backend loại quy định chung, phụ lục và mẫu khỏi tập ứng viên mốc, rồi giới hạn theo danh sách tài liệu nguồn nếu đã có. Backend dùng cách xếp hạng mô tả bên dưới. Nếu có tiêu đề chứa đúng cụm tên thủ tục đã chuẩn hóa, chỉ các vùng khớp được xét tiếp. Hệ thống chọn tối đa ba vùng khác nhau và dừng khi điểm của ứng viên tiếp theo thấp hơn 55% điểm cao nhất.

   **Đầu ra.** Danh sách tối đa ba chunk đại diện cho ba vùng mốc.
3. **Mở rộng phạm vi**

   **Vì sao.** Giữ đủ nội dung thủ tục và quy định chung có thể áp dụng.

   **Xử lý.** `Search.knowledge()` chọn quy định chung nếu có cụm tên thủ tục, hoặc nếu cùng tài liệu với vùng mốc và vùng quy định chung có cha rỗng, có cha là vùng mốc hoặc tổ tiên của mốc, hoặc có cha loại `general`. Backend gắn vai trò `procedure` cho chunk từ vùng mốc và các vùng con phù hợp. Quy định chung được thêm với vai trò `shared` khi có nhắc tên thủ tục hoặc thuộc phạm vi áp dụng phù hợp trong tài liệu có vùng mốc.

   **Đầu ra.** Ánh xạ ID chunk sang `procedure` hoặc `shared` trước khi lần theo dẫn chiếu.
4. **Lần theo dẫn chiếu**

   **Vì sao.** Đưa nội dung được viện dẫn vào phạm vi nguồn để có thể truy xuất khi cần.

   **Xử lý.** `Search.target()` ưu tiên ánh xạ `_reference_overrides` nếu có, sau đó dùng mã văn bản hoặc tài liệu hiện tại. Dẫn chiếu ra ngoài thiếu cả mã lẫn ánh xạ, hoặc mã khớp nhiều tài liệu, không tạo đoạn đích. Với mỗi đoạn đã chọn, backend tìm Điều/Khoản/Điểm, phụ lục hoặc mẫu được nhắc đến trong cùng văn bản, hoặc đối chiếu mã để xác định văn bản khác. Các đoạn đích được thêm dưới vai trò `shared` và tiếp tục được kiểm tra dẫn chiếu. Backend theo dõi các dẫn chiếu đã xét để tránh vòng lặp và bỏ qua trường hợp thiếu căn cứ xác định tài liệu đích.

   **Đầu ra.** Ánh xạ chunk đã bổ sung đoạn đích tìm được.
5. **Kiểm tra trước khi lưu**

   **Vì sao.** Giữ phạm vi nguồn nhất quán khi dữ liệu thay đổi trong lúc xây dựng.

   **Xử lý.** `store_knowledge()` tính lại chữ ký trước khi cập nhật `_knowledge`. Backend tính chữ ký SHA-256 từ thông tin thủ tục và trạng thái tài liệu đủ điều kiện. API trả 422 nếu thiếu đoạn thuộc vùng thủ tục, hoặc 409 nếu thông tin dùng để tính chữ ký thay đổi trong lúc xây dựng. Nút **Xây lại cơ sở tri thức** chạy lại các bước này.

   **Đầu ra.** Bản lưu gồm `signature`, `chunks` và `roots`, hoặc lỗi API.

Xem [xây dựng cơ sở tri thức](backend/rag/knowledge.py) và [xử lý dẫn chiếu](backend/rag/retrieval.py).

##### Xếp hạng và ghép ngữ cảnh

Truy vấn gồm tên và mô tả thủ tục, có thể nối thêm nhãn trường khi bóc tách hoặc câu hỏi khi chat. Tập ứng viên là các chunk đủ điều kiện trong kho khi tìm vùng mốc, hoặc các chunk khả dụng trong cơ sở tri thức đã lưu khi bóc tách và hỏi đáp.

1. **Lập chỉ mục từ khóa trong tập ứng viên**

   **Vì sao.** Đánh giá mức độ khớp từ và số hiệu văn bản.

   **Xử lý.** `terms()` lấy các từ theo mẫu `[a-z]+` hoặc số có thể kèm một chữ cái, sau khi chuẩn hóa. Backend chuẩn hóa chữ thường, bỏ dấu tiếng Việt, đổi `đ` thành `d` và bỏ một số từ phổ biến. Chỉ mục kết hợp tên tài liệu, tiêu đề ngữ cảnh, vị trí pháp lý, mã văn bản và nội dung chunk. BM25 dùng tần suất từ trong chunk, số chunk có từ đó và độ dài tương đối của chunk.

   **Đầu ra.** Tần suất từ, độ dài theo từng chunk và IDF của tập ứng viên.
2. **Tính điểm kết hợp**

   **Vì sao.** Xếp các đoạn phù hợp với câu truy vấn lên đầu.

   **Xử lý.** `Search.rank()` xét chunk có BM25 dương, cosine dương hoặc tiêu đề khớp. Điểm cơ sở là `log1p(BM25(truy vấn)) + max(0, cosine)`. Khi tìm vùng mốc, tiêu đề khớp tên thủ tục được cộng 2 điểm và tài liệu nguồn ưu tiên được cộng 0,5 điểm. Khi ghép ngữ cảnh, backend cộng `log1p(BM25(nhãn trường hoặc câu hỏi))`. Nếu dịch vụ embedding truy vấn trả lỗi 502 hoặc 503, thành phần cosine bằng 0. Khi bằng điểm, backend dùng ID tài liệu và vị trí chunk để sắp thứ tự.

   **Đầu ra.** Danh sách cặp điểm và chunk đã sắp xếp.
3. **Bổ sung các đoạn liên quan**

   **Vì sao.** Giữ điều khoản, mẫu và mục cùng danh sách để mô hình đọc đủ ngữ cảnh.

   **Xử lý.** `Search.context()` thêm nguồn theo đúng thứ tự ưu tiên dưới đây. Khi ghép ngữ cảnh, backend lấy ba chunk hạng đầu, thêm tối đa ba chunk được chúng dẫn chiếu và một đoạn quy định chung đã xếp hạng. Với trường hồ sơ, backend xét thêm tối đa tám đoạn gần mỗi chunk hạng đầu trong cùng vùng và cùng Điều/Khoản để giữ các giấy tờ trong danh sách. Backend tiếp tục lấy đoạn cùng đơn vị văn bản và dùng các đoạn còn lại theo thứ hạng để lấp chỗ. Danh sách được khử trùng lặp theo ID và giới hạn 12 chunk.

   **Đầu ra.** Tập tối đa 12 chunk đã loại trùng.
4. **Đóng gói nguồn**

   **Vì sao.** Giúp Qwen và giao diện cùng tham chiếu một đoạn bằng số trích dẫn.

   **Xử lý.** `evidence()` giữ nguyên nội dung chunk. Backend sắp lại theo ID tài liệu và vị trí gốc, sau đó đánh số trích dẫn từ 1.

   **Đầu ra.** Mảng `sources` đã đánh số.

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

1. **Xác định trường tiếp theo**

   **Vì sao.** Tiếp tục bản nháp từ đúng vị trí đã lưu.

   **Xử lý.** `generate_draft()` so tiến độ gửi lên với tiến độ bản nháp hiện tại. Backend lấy bản nháp mới nhất và dùng lại khi chữ ký trùng với cơ sở tri thức hiện tại. `completed` đếm số trường đã xử lý, kể cả trường trống hoặc bị bỏ qua. Nếu bản nháp mới nhất thiếu hoặc khác chữ ký, tiến độ bắt đầu từ 0.

   **Đầu ra.** Chỉ số trường kế tiếp hoặc bản nháp hiện tại nếu tiến độ đã thay đổi.
2. **Truy xuất và bóc tách sáu trường đầu**

   **Vì sao.** Tìm căn cứ riêng cho từng trường để Qwen tổng hợp đúng nội dung được hỏi.

   **Xử lý.** `extract_field()` tạo truy vấn và chọn prompt theo trường. Backend ghép tên, mô tả và nhãn trường thành truy vấn rồi dựng `sources` theo các bước xếp hạng và ghép ngữ cảnh ở trên. Nếu không có nguồn phù hợp, trường nhận cảnh báo `no_sources` và bỏ qua lượt gọi Qwen. Khi có nguồn, backend gửi `{procedure, field, sources}` cùng prompt yêu cầu giữ số liệu, điều kiện áp dụng và ngoại lệ. Lệ phí, thời gian xử lý và hồ sơ có prompt bổ sung. Qwen chạy với chế độ suy luận tắt, tối đa 1.600 token sinh cho hồ sơ và 800 token cho mỗi trường còn lại trong nhóm này. [Prompt bóc tách](backend/rag/prompts/extraction.md), [các prompt theo trường](backend/rag/prompts)

   **Đầu ra.** Phản hồi Qwen cho một trường hoặc cảnh báo `no_sources`.
3. **Kiểm tra kết quả bóc tách**

   **Vì sao.** Biến phản hồi mô hình thành giá trị có thể lưu và kiểm tra được nguồn tham chiếu.

   **Xử lý.** `extract_field()` lọc ID trùng và giới hạn nội dung đã cắt khoảng trắng ở 10.000 ký tự. Backend đọc đối tượng JSON `{"value": "...", "chunk_ids": ["..."]}`, chấp nhận chuỗi hoặc `null` cho `value` và chỉ giữ các ID xuất hiện trong `sources`. Mỗi tham chiếu hợp lệ được lưu dưới dạng `{chunk_id, document_id}`. Nếu giá trị có nội dung nhưng thiếu ID hợp lệ, backend giữ nội dung với cảnh báo `unverified`. Phản hồi rỗng hoặc sai định dạng được gắn `empty` hoặc `invalid_format`. Backend giữ giá trị khôi phục được để nhân sự kiểm tra.

   **Đầu ra.** Tên trường, giá trị, danh sách nguồn và cảnh báo nếu có.
4. **Tổng hợp hướng dẫn**

   **Vì sao.** Chuyển những thông tin đã bóc tách thành trình tự thao tác cho người đọc.

   **Xử lý.** `extract_field()` dùng nhánh riêng cho trường cuối và chỉ gửi các trường đã có nội dung. Với `process_description`, backend đưa các giá trị hiện có vào `extracted_fields`. Qwen sắp nội dung thành các bước thực hiện với giới hạn 1.600 token sinh. Kết quả gồm khóa `value`. Trường này có thể được chạy lại riêng sau khi hoàn tất lượt xử lý bảy trường. [Prompt tổng hợp quy trình](backend/rag/prompts/process_description.md)

   **Đầu ra.** Giá trị `process_description` và danh sách nguồn rỗng cho trường tổng hợp.
5. **Lưu tiến độ**

   **Vì sao.** Giữ kết quả từng trường và tránh ghi đè tiến độ mới hơn.

   **Xử lý.** `generate_draft()` kiểm tra lại dưới khóa ghi rồi tăng `completed`; nếu yêu cầu bỏ qua, nó ghi cảnh báo `skipped`. Backend kiểm tra chữ ký và tiến độ bản nháp một lần nữa trước khi ghi. Mỗi trường hoàn tất được lưu ngay để lần mở sau có thể tiếp tục. Nếu dữ liệu đã thay đổi trong lúc xử lý, API trả 409 để frontend mở lại bản nháp.

   **Đầu ra.** Bản nháp đã lưu sau trường vừa xử lý.

`Draft.proposal` lưu giá trị từng trường. `Draft.evidence` lưu chữ ký cơ sở tri thức, tiến độ, `field_sources` và `field_warnings`. API trả `{id, completed, total, values, field_warnings}` cho giao diện quản trị, với `total` bằng 7.

Xem [trích xuất từng trường](backend/rag/extraction.py) và [API quản trị](backend/routes/manage.py).

##### Duyệt và công bố thủ tục

Nhân sự xem bản nháp, đối chiếu giá trị và cảnh báo, rồi gửi quyết định `approve` hoặc `reject` qua `POST /api/manage/procedures/<id>/draft/<draft_id>/<decision>`. Giao diện gửi `allow_partial: true` khi duyệt bản nháp còn dở.

1. **Kiểm tra quyết định**

   **Vì sao.** Bảo đảm quyết định áp dụng đúng bản nháp đang hiển thị và dữ liệu được duyệt thuộc phạm vi nguồn hiện tại.

   **Xử lý.** `decide_draft()` trả 404 nếu quyết định khác `approve` hoặc `reject`, hoặc ID không khớp bản nháp mới nhất. Với `approve`, chữ ký phải khớp và bản nháp phải đủ bảy trường đã xử lý hoặc có `proposal` và `allow_partial: true`. Nếu điều kiện duyệt không đạt, API trả 409.

   **Đầu ra.** Quyết định hợp lệ để áp dụng hoặc mã lỗi HTTP.

2. **Cập nhật thủ tục**

   **Vì sao.** Đưa nội dung nhân sự đã duyệt vào danh mục mà người dùng có thể tra cứu.

   **Xử lý.** Khi duyệt, `decide_draft()` ghép giá trị từ bản nháp vào thủ tục, cập nhật trích dẫn cấp trường và xóa tham chiếu cũ của trường được cập nhật mà thiếu nguồn hợp lệ. Hàm đặt trạng thái `active`. Sau quyết định duyệt hoặc hủy, backend xóa bản nháp và lưu giao dịch.

   **Đầu ra.** API trả thông tin thủ tục sau khi áp dụng quyết định.

3. **Dựng bản tóm tắt**

   **Vì sao.** Giao diện cần trình bày các trường đã duyệt cùng các đoạn có thể mở để đối chiếu.

   **Xử lý.** `summary()` đọc `field_sources`, khử trùng lặp theo ID chunk và lấy lại các đoạn thuộc tài liệu `active` để đánh số. Các bước ưu tiên `process_steps`, sau đó tách các dòng có nội dung của `process_description`, rồi dùng `steps` nếu vẫn thiếu.

   **Đầu ra.** Dữ liệu tóm tắt gồm các giá trị đã lưu, các bước và danh sách đoạn nguồn đã đánh số.

#### Đầu ra

- **Phạm vi đã lưu.** `Procedure.fields._knowledge` giữ `signature`, danh sách `roots` gồm ID tài liệu nguồn và tài liệu chứa vùng mốc, cùng ánh xạ `chunks` từ ID đoạn sang vai trò `procedure` hoặc `shared`. API tạo cơ sở tri thức trả số đoạn theo từng vai trò. Bóc tách và hội thoại dùng ánh xạ này để truy xuất nội dung và vector.
- **Thủ tục đã công bố.** Sau khi nhân sự duyệt, thủ tục xuất hiện trong danh mục tra cứu. API tóm tắt trả thông tin thủ tục, diễn giải, điều kiện, lệ phí, thời gian xử lý, các bước và nguồn. Quyết định hủy chỉ xóa bản nháp.

Xem [API duyệt bản nháp](backend/routes/manage.py) và [API tóm tắt](backend/routes/knowledge.py).

### 3. Hội thoại

#### Đầu vào

`POST /api/chat` nhận `message` từ 1 đến 4.000 ký tự, cùng các trường tùy chọn `conversation_id`, `procedure_id`, ngày tra cứu `as_of` và địa bàn `jurisdiction`. Backend đọc lịch sử thuộc tài khoản đang đăng nhập nếu có ID hội thoại.

Lượt xác nhận gửi `intent_action: "confirm"`, `proposal_id` là ID tin nhắn đề xuất mới nhất, `procedure_id` của thủ tục người dùng chọn, mảng `fields` và nội dung `details`.

#### Xử lý

1. Backend xếp hạng các thủ tục đang công bố theo tên, mã, bí danh, mô tả và thủ tục từng tra cứu. Qwen nhận tối đa 12 mục để đề xuất tối đa 5 thủ tục, mỗi mục có tên chính thức và trường hợp áp dụng. Nếu Qwen gặp lỗi hoặc trả sai định dạng, backend gợi ý theo kết quả xếp hạng danh mục.
2. Sau khi người dùng chọn một thủ tục, giao diện hiện bảy trường thông tin và ô bối cảnh. Hệ thống gợi ý trường từ câu hỏi gốc. Ví dụ, “bao lâu” gợi ý thời gian xử lý. Khi xác nhận, backend kiểm tra thủ tục đang công bố có trong đề xuất mới nhất và có ít nhất một trường hợp lệ.
3. `load_knowledge()` nạp các chunk thuộc `_knowledge.chunks` của thủ tục đã chọn, có lọc trạng thái tài liệu, ngày hiệu lực và địa bàn. Mỗi trường dùng một truy vấn embedding riêng từ tên, mô tả thủ tục, nhãn trường và bối cảnh bổ sung. Hội thoại và bóc tách dùng chung hàm truy xuất để xếp hạng và lấy tối đa 12 chunk cho mỗi trường.
4. Qwen nhận câu hỏi gốc, bối cảnh, trường đang xử lý và các chunk của riêng trường đó trong mỗi lượt sinh, với tối đa 4.096 token đầu ra. Trường quy trình dùng nguồn của thủ tục để trả lời ngay cả khi người dùng chỉ chọn mục này. [Prompt trả lời](backend/rag/prompts/answer.md)
5. Backend kiểm tra số trích dẫn trong từng mục, ghép các mục thành một câu trả lời và đánh lại số trích dẫn theo danh sách nguồn chung. Khi có lỗi mô hình hoặc thiếu nguồn, giao diện hiển thị thông báo tại mục tương ứng. Backend lưu câu hỏi, lựa chọn đã xác nhận, câu trả lời và nguồn vào hội thoại.

#### Đầu ra

Sau khi lưu, API trả một sự kiện SSE gồm `conversation_id`, `message_id`, toàn bộ câu trả lời trong `delta`, `sources`, `answer_data` và `saved`, rồi gửi `[DONE]`. Với mỗi nguồn, người dùng có thể mở văn bản quanh chunk được trích hoặc mở tệp gốc tại trang tương ứng nếu nguồn có mốc trang PDF.

Xem [pipeline trả lời](backend/rag/pipeline.py), [API hội thoại và nguồn](backend/routes/knowledge.py) và [kết nối Colab](backend/rag/remote.py).

## Ví dụ xuyên suốt ba pipeline

Ví dụ dùng thủ tục giả định **Đăng ký thẻ thư viện**. ID và nội dung sinh được minh họa để theo dõi dữ liệu qua từng bước.

### 1. Từ PDF đến kho dùng chung

Giả sử văn bản trích ở trang 1 và 2 của PDF lần lượt là hai chuỗi sau. `read_source()` ghép chúng thành `text` và tính mốc trang thứ hai từ độ dài trang đầu.

```python
page_1 = "Điều 1. Đăng ký thẻ thư viện\n1. Nộp đơn đăng ký tại quầy tiếp nhận."
page_2 = "Điều 2. Quy định chung\n1. Đăng ký thẻ thư viện được miễn lệ phí."

text = page_1 + "\n\n" + page_2
pages = [0, len(page_1) + 2]
headings = set()
```

`build_layout()` nhận ra hai tiêu đề Điều theo mẫu số và dấu chấm. Cụm “Đăng ký” tạo vùng `procedure`, cụm “Quy định chung” tạo vùng `general`. Mỗi dòng bắt đầu bằng `1.` tạo ranh giới Khoản trong Điều hiện tại. Ví dụ đoạn chứa “Nộp đơn đăng ký” có thông tin `page=1`, `article="1"` và `clause="1"`. ViLegalBERT tạo vector cho từng đoạn, sau đó tài liệu hoàn tất với trạng thái `active`.

### 2. Từ kho dùng chung đến thủ tục đã duyệt

Nhân sự tạo thủ tục với tên **Đăng ký thẻ thư viện** rồi bấm **Tạo cơ sở tri thức**. Tiêu đề Điều 1 chứa tên thủ tục nên vùng này được dùng làm mốc. Điều 2 là quy định chung có câu nhắc tên thủ tục nên các đoạn phù hợp được thêm với vai trò `shared`. Ví dụ dưới đây rút gọn phạm vi đã lưu còn hai đoạn nội dung.

```json
{
  "signature": "<chữ ký SHA-256>",
  "roots": ["doc-1"],
  "chunks": {
    "chunk-ho-so": "procedure",
    "chunk-le-phi": "shared"
  }
}
```

Ở lượt bóc tách lệ phí, backend ghép tên thủ tục với nhãn trường, xếp hạng đoạn nguồn và gửi kết quả cho Qwen. Ví dụ Qwen trả `{"value":"Miễn lệ phí đăng ký.","chunk_ids":["chunk-le-phi"]}`. Backend lưu giá trị vào bản nháp và giữ `{chunk_id, document_id}` nếu ID đó xuất hiện trong nguồn của lượt gọi. Khi nhân sự duyệt, giá trị và tham chiếu được đưa vào thủ tục `active`.

### 3. Từ câu hỏi đến câu trả lời có trích dẫn

Người dùng gửi `{"message":"Đăng ký thẻ thư viện có mất phí không?"}`. Backend đề xuất **Đăng ký thẻ thư viện** kèm trường hợp áp dụng. Người dùng chọn thủ tục, chọn **Lệ phí** và xác nhận. Backend tìm nguồn về lệ phí trong bộ tri thức của thủ tục rồi gửi cùng câu hỏi gốc cho Qwen. Giả sử đoạn lệ phí được đánh số `[2]`, Qwen có thể trả “Bạn được miễn lệ phí đăng ký thẻ thư viện [2].” Flask kiểm tra số `2` có trong danh sách nguồn, lưu hội thoại và trả SSE. Khi mở nguồn `[2]`, giao diện có thể dẫn tới trang 2 của PDF bằng URL nguồn có `#page=2`.

## API theo công đoạn

| Công đoạn | API | Dữ liệu chính trả về |
| --- | --- | --- |
| Nạp tài liệu | `POST /api/manage/documents` | `document` gồm ID, tên, trạng thái và đường dẫn tệp |
| Tạo thủ tục | `POST /api/manage/procedures` | `procedure` ở trạng thái `draft` |
| Xây phạm vi nguồn | `POST /api/manage/procedures/<id>/knowledge` | `knowledge` gồm số chunk riêng và dùng chung |
| Tạo thông tin từng trường | `POST /api/manage/procedures/<id>/draft` | `draft` gồm giá trị, cảnh báo và tiến độ |
| Áp dụng quyết định | `POST /api/manage/procedures/<id>/draft/<draft_id>/<decision>` | `procedure` sau quyết định |
| Đọc bản tóm tắt | `GET /api/procedures/<id>/summary` | `summary` gồm các trường, các bước và nguồn |
| Hỏi đáp | `POST /api/chat` | Sự kiện SSE gồm câu trả lời, nguồn và ID hội thoại |
| Xem đoạn được dẫn | `GET /api/sources/<chunk_id>/preview` | `before`, `highlight` và `after` |
| Mở tệp gốc | `GET /api/documents/<id>/file` | Nội dung tệp |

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

### Tạo cơ sở dữ liệu PostgreSQL

Cài PostgreSQL và khởi động dịch vụ PostgreSQL trên cổng `5432`. Từ thư mục gốc repo, chạy hai lệnh sau một lần trong PowerShell. Nếu chưa tìm thấy `createuser` hoặc `createdb`, thêm thư mục `bin` của PostgreSQL vào `PATH` của terminal.

```powershell
createuser -h localhost -p 5432 -U postgres -P cps_app
createdb -h localhost -p 5432 -U postgres -O cps_app cps_db
```

`createuser` hỏi mật khẩu mới cho `cps_app`. Khi hai lệnh hỏi mật khẩu kết nối của `postgres`, nhập mật khẩu quản trị PostgreSQL. Nếu dùng một tài khoản quản trị có tên khác, thay `postgres` trong tham số `-U`.

Tạo `backend/.env`. Thay `MAT_KHAU_CPS_APP` bằng mật khẩu vừa đặt cho `cps_app` và mã hóa URL nếu mật khẩu chứa ký tự như `@`, `:` hoặc `#`. Điền thông tin Colab để dùng các chức năng mô hình.

```dotenv
DATABASE_URL=postgresql+psycopg://cps_app:MAT_KHAU_CPS_APP@localhost:5432/cps_db
COLAB_URL=https://ten-mien-cua-ban.ngrok-free.app
COLAB_API_KEY=gia-tri-giong-colab-secret
```

Flask tạo các bảng từ model khi backend khởi động lần đầu. Cơ sở dữ liệu mới bắt đầu trống.

Nếu dùng lại database đã tạo bằng phiên bản cũ, chạy migration dưới đây từ thư mục gốc, bằng tài khoản sở hữu bảng. Thay tên tài khoản và database cho khớp với cấu hình hiện có.

```powershell
psql -h localhost -p 5432 -U cps_app -d cps_db -v ON_ERROR_STOP=1 -f backend/migrations/20261129_procedure_name_length.sql
```

### Chạy backend và frontend

Từ thư mục gốc repo, chạy backend trong PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\.venv\Scripts\python.exe -X utf8 -m flask --app app:create_app run --host 127.0.0.1 --port 5000
```

Sau khi backend khởi động, kiểm tra kết nối và các bảng xác thực từ terminal khác.

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/ready
```

Kết quả mong đợi là `status = ok` và `database = connected`. Từ thư mục gốc, chạy frontend trong terminal riêng.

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

## Kiểm tra khi chạy

| Tình huống | Kiểm tra |
| --- | --- |
| Backend đã khởi động | `GET /api/health` trả trạng thái API và cho biết đã điền cấu hình Colab hay chưa |
| Kiểm tra kết nối cơ sở dữ liệu | `GET /api/ready` đọc thử bảng người dùng và phiên đăng nhập |
| PDF báo 422 kèm hướng dẫn OCR | Thực hiện OCR để thêm lớp văn bản rồi tải lại |
| Tài liệu dừng ở trạng thái `indexing` | Kiểm tra tunnel và notebook, rồi bấm **Tiếp tục xử lý** với tệp đã gửi |
| Tạo cơ sở tri thức báo 422 | Kiểm tra tên, mô tả và tài liệu đã vector hóa để xác định được vùng thủ tục |
| Bản nháp hoặc phạm vi nguồn báo 409 | Mở lại chi tiết thủ tục để lấy tiến độ mới, hoặc xây lại cơ sở tri thức theo thông báo của API |

Kiểm thử backend với phản hồi mô hình giả lập:

```powershell
cd backend
..\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests
```
