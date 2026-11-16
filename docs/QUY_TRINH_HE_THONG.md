# Quy trình xử lý toàn hệ thống chatbot dịch vụ công

Tài liệu này giải thích cách các thành phần trong dự án phối hợp, từ lúc nhân sự nhập tài liệu đến lúc người dân nhận câu trả lời và mở nguồn đối chiếu. Nội dung được đối chiếu với mã nguồn hiện có; các giá trị cấu hình nêu dưới đây là giá trị mặc định hoặc phương án triển khai được mô tả trong README, không phải kết quả kiểm tra các dịch vụ đang chạy.

## 1. Hệ thống giải quyết việc gì?

Người dân đặt câu hỏi về thủ tục hành chính, chẳng hạn các bước thực hiện, giấy tờ cần chuẩn bị, nơi tiếp nhận, thời hạn hoặc lệ phí. Hệ thống xác định thủ tục, tìm dữ liệu phù hợp và trả lời kèm nguồn tài liệu.

Để làm được điều này, nhân sự hành chính phải chuẩn bị hai loại dữ liệu:

- **Tài liệu nguồn:** văn bản, PDF, DOCX hoặc nội dung được dán vào hệ thống.
- **Danh mục thủ tục:** mã, tên, tên thường gọi, phạm vi áp dụng, tài liệu liên quan, các bước và hồ sơ có dẫn nguồn.

Upload tài liệu và biên tập thủ tục là hai công việc riêng. Upload tạo các đoạn văn có thể tìm kiếm; biên tập thủ tục cho biết những đoạn đó thuộc thủ tục nào và dữ kiện nào được dùng để trả lời.

## 2. Các thành phần và nhiệm vụ

| Thành phần | Chạy ở đâu theo kiến trúc README | Nhiệm vụ |
|---|---|---|
| React + TypeScript | Trình duyệt, frontend phục vụ từ máy local | Đăng nhập, nhập tài liệu, quản lý thủ tục, gửi câu hỏi, hiển thị trả lời và nguồn |
| Flask | Máy local | Kiểm tra request và quyền, điều phối nhập tài liệu, tìm kiếm, trả lời, lưu lịch sử |
| PostgreSQL | Máy local | Lưu tài khoản, phiên, tài liệu, đoạn văn, vector, thủ tục và hội thoại |
| Thư mục `data/raw/` | Máy local | Lưu tệp nguồn khi bật chế độ lưu local |
| ViLegalBERT qua API Colab | Google Colab, truy cập qua endpoint HTTPS | Chuyển đoạn văn hoặc câu hỏi thành vector embedding |
| Dịch vụ LLM tùy chọn | Theo cấu hình `LLM_*` | Sinh phần nhận xét khi dùng `ANSWER_MODE=llm` |

**ViLegalBERT là mô hình biểu diễn văn bản, không phải mô hình sinh câu trả lời trong dự án này.** Embedding là dãy số biểu diễn văn bản để so sánh độ gần nhau về ngữ nghĩa. Với cấu hình ViLegalBERT được hướng dẫn, mỗi vector có 768 chiều.

Ứng dụng kết nối database theo `DATABASE_URL`. Mã nguồn có giá trị dự phòng SQLite, còn kiến trúc triển khai trong README dùng PostgreSQL; cần cấu hình đúng để chạy theo kiến trúc đó.

## 3. Sơ đồ toàn hệ thống

```mermaid
flowchart TD
    Staff[Nhân sự hành chính] --> Upload[Nhập tệp hoặc dán văn bản]
    Upload --> Prepare[Kiểm tra, trích xuất, làm sạch, chia đoạn]
    Prepare --> DocEmbedding[Colab tạo vector cho các đoạn]
    DocEmbedding --> Store[Lưu tệp local và dữ liệu vào database]
    Store --> Catalog[Biên tập thủ tục và gắn nguồn]

    Citizen[Người dân] --> Login[Đăng nhập]
    Login --> Question[Gửi câu hỏi và bộ lọc]
    Question --> Resolve[Xác định thủ tục]
    Resolve -->|Không rõ hoặc nhiều kết quả| Clarify[Yêu cầu làm rõ]
    Resolve -->|Một thủ tục phù hợp| Filter[Lọc các đoạn thuộc thủ tục]
    Catalog --> Filter
    Filter --> Search[BM25 và tìm kiếm vector khi bật embedding]
    Search --> Merge[Hợp nhất thứ hạng bằng RRF]
    Merge --> Evidence[Lấy dữ kiện và kiểm tra nguồn]
    Evidence --> Answer[Soạn trả lời hoặc thông báo thiếu dữ liệu]
    Clarify --> Stream[Truyền kết quả về trình duyệt qua SSE]
    Answer --> Stream
    Stream --> History[Lưu nội dung và snapshot nguồn]
```

## 4. Luồng đăng nhập và phân quyền

1. Người dùng đăng ký hoặc đăng nhập trên giao diện.
2. Backend kiểm tra thông tin tài khoản. Mật khẩu được lưu dưới dạng hash.
3. Đăng nhập thành công tạo phiên trong `auth_sessions` và cookie HttpOnly. Trình duyệt gửi cookie trong các request tiếp theo.
4. Backend kiểm tra phiên và quyền trước khi cho phép truy cập API. Request thay đổi dữ liệu cần token CSRF qua header `X-CSRF-Token` theo cơ chế bảo vệ của ứng dụng.
5. Khi truy cập hội thoại, backend kiểm tra hội thoại thuộc người dùng hiện tại.

| Vai trò | Công việc chính |
|---|---|
| `citizen` | Hỏi chatbot, mở nguồn đang hoạt động, quản lý hội thoại của mình |
| `staff` | Tra cứu và quản lý tài liệu, thủ tục, bước thực hiện, hồ sơ và chỉ mục |

Đăng ký trên giao diện chỉ tạo tài khoản người dân. Việc ẩn nút trên giao diện hỗ trợ trải nghiệm; backend mới là nơi thực thi quyền truy cập.

Mã nguồn liên quan: `backend/services/auth_service.py`, `backend/routes/auth.py`, `frontend/src/components/AuthGate.tsx`.

## 5. Luồng nhập tài liệu và tạo kho tìm kiếm

### Bước 1: Nhận tệp hoặc văn bản

Nhân sự gửi dữ liệu tới `POST /api/documents`. Giao diện có thể gửi tệp kèm metadata hoặc gửi JSON chứa văn bản.

Metadata là thông tin mô tả, ví dụ tiêu đề, địa bàn, trạng thái và ngày hiệu lực. Những trường này giúp hệ thống lọc đúng nguồn ở giai đoạn hỏi đáp.

Các giới hạn hiện tại gồm request tối đa 16 MB, nội dung trích xuất tối đa 2 triệu ký tự và PDF tối đa 1.000 trang. Định dạng hỗ trợ gồm TXT/MD UTF-8, PDF có lớp văn bản và DOCX. PDF chỉ chứa ảnh scan cần được OCR bên ngoài trước.

### Bước 2: Trích xuất và làm sạch

Backend đọc tệp thành văn bản theo trang hoặc phần, làm sạch rồi chuyển sang bước chia đoạn. Tệp hỏng, sai định dạng hoặc không có nội dung có thể lập chỉ mục sẽ bị từ chối.

Các thành phần chính nằm trong `backend/ingestion/`: `document_extractor.py`, `text_cleaner.py` và `pipeline.py`.

### Bước 3: Chia văn bản thành chunk

**Chunk** là đoạn văn nhỏ được dùng làm đơn vị tìm kiếm. Mỗi chunk lưu nội dung và thông tin vị trí như trang, mục hoặc thứ tự.

Cấu hình mặc định đặt kích thước chunk là 900 ký tự và phần chồng lặp là 120 ký tự. Phần chồng lặp giúp giữ ngữ cảnh quanh chỗ tách; cách chia thực tế còn phụ thuộc cấu trúc văn bản.

Hệ thống cũng phân loại chunk theo tiêu đề mục, chẳng hạn bước thực hiện, thành phần hồ sơ, thời hạn, lệ phí, cơ quan hoặc nội dung chung. Đây là quy tắc dựa trên tiêu đề trong `indexer.py`, chưa phải mô hình tự trích xuất dữ kiện thủ tục.

### Bước 4: Kiểm tra trùng

Backend tính checksum SHA-256 dựa trên nội dung đã xử lý và metadata; khi lưu local, dữ liệu tệp gốc cũng tham gia tạo dấu vân tay. Nếu đã có bản ghi cùng checksum, hệ thống dùng lại tài liệu thay vì tạo thêm bản sao.

Vì metadata tham gia checksum, cùng một tệp với metadata khác có thể tạo thành bản ghi khác.

### Bước 5: Tạo embedding trên Colab

Khi dùng `EMBEDDING_PROVIDER=colab_http`, backend gửi nội dung chunk theo batch tới API Colab. Batch mặc định là 8 đoạn.

Pipeline Colab gồm chuẩn hóa văn bản, tách từ bằng PyVi, tokenizer, chia cửa sổ token, chạy encoder ViLegalBERT, masked mean pooling và chuẩn hóa vector. Văn bản dài được xử lý qua nhiều cửa sổ.

Backend kiểm tra model, profile pipeline, kích thước và tính hợp lệ của vector trả về. **Profile** nhận diện pipeline tạo vector, giúp tránh so sánh các vector được tạo theo hai quy trình khác nhau.

Khóa API được gửi từ backend tới Colab, không gửi cho trình duyệt. Nội dung cần embedding đi lên Colab; database, mật khẩu và phiên người dùng vẫn được quản lý ở local.

### Bước 6: Lưu kết quả

- Tệp gốc được ghi vào `data/raw/<checksum>` khi bật `LOCAL_DOCUMENTS_ENABLED`.
- Bảng `documents` lưu metadata và tham chiếu tệp.
- Bảng `chunks` lưu nội dung, vị trí, loại nội dung, vector và định danh model/profile.

Document và các chunk được ghi vào database trong một transaction. Nếu bước embedding lỗi trước đó, hệ thống không tạo bản ghi tài liệu và chunk dở dang. Tuy nhiên, filesystem và database không có transaction chung: lỗi database sau khi ghi tệp có thể để lại tệp chưa có bản ghi tham chiếu.

Luồng hiện tại được xử lý ngay trong request upload; mã này không đưa công việc vào hàng đợi nền. Tài liệu dài có thể phải chờ nhiều batch Colab. Log backend hiển thị giai đoạn và thời gian xử lý.

Mã điều phối chính: `backend/services/ingestion_service.py`.

## 6. Luồng biên tập danh mục thủ tục

Sau khi nhập tài liệu, nhân sự thực hiện tiếp:

1. Tạo thủ tục với mã, tên, aliases, địa bàn và trạng thái.
2. Gắn tài liệu nguồn vào thủ tục.
3. Chọn phạm vi chunk thuộc thủ tục. Khi không chỉ định phạm vi, hệ thống dùng các chunk của tài liệu theo cơ chế nhập hiện tại.
4. Nhập các bước thực hiện và hồ sơ cần chuẩn bị.
5. Nhập cơ quan, thời hạn, lệ phí, cách nộp và kết quả nếu tài liệu có thông tin.
6. Chọn tài liệu nguồn cho từng dữ kiện; bước và hồ sơ có thể chỉ rõ chunk nguồn.

Backend kiểm tra tài liệu đã được liên kết với thủ tục và chunk dẫn nguồn thuộc đúng phạm vi. Việc này đặc biệt cần thiết khi một văn bản chứa nhiều thủ tục.

**Hệ thống hiện cần con người biên tập dữ kiện có cấu trúc.** Tạo embedding không tự động tạo đầy đủ danh mục thủ tục, các bước hay danh sách giấy tờ đã được kiểm chứng.

Mã chính: `backend/services/procedure_service.py`, `backend/models/procedure.py`, `frontend/src/pages/Procedures.tsx`.

## 7. Luồng xử lý một câu hỏi

### Bước 1: Frontend gửi request

React gửi `POST /api/chat` với nội dung câu hỏi và các trường tùy chọn như `conversation_id`, `procedure_id`, `jurisdiction` và `as_of`.

`procedure_id` là thủ tục người dùng chọn; `jurisdiction` là địa bàn; `as_of` là thời điểm dùng để lọc hiệu lực tài liệu. Nếu không truyền thời điểm, hệ thống sử dụng ngày hiện tại theo múi giờ Việt Nam.

### Bước 2: Chuẩn bị hội thoại

Backend kiểm tra quyền sở hữu hội thoại hoặc tạo hội thoại mới, lấy tối đa 12 message đã hoàn tất gần nhất, lưu câu hỏi và tạo message trả lời có trạng thái `pending`.

Nếu hội thoại đã có lượt đang xử lý, backend có thể trả lỗi 409 để tránh hai lượt chạy đồng thời. Lượt `pending` tồn đọng quá 10 phút được chuyển thành `interrupted` khi xử lý lượt tiếp theo theo logic hiện có.

### Bước 3: Xác định thủ tục trước khi tìm kiếm

Hệ thống ưu tiên thủ tục đã chọn trên giao diện. Nếu không có, backend đối chiếu câu hỏi với mã, tên và aliases trong danh mục thủ tục đang hoạt động; có sử dụng chuẩn hóa văn bản và quy tắc khớp từ.

Với câu hỏi tiếp thuộc dạng được bộ quy tắc nhận diện, ví dụ “Hồ sơ cần những gì?”, hệ thống có thể lấy thủ tục từ câu trả lời gần nhất trong lịch sử server. Nếu câu hỏi nêu rõ thủ tục mới hoặc tạo ra nhiều kết quả phù hợp, kết quả nhận diện mới được ưu tiên.

| Kết quả nhận diện | Hành động |
|---|---|
| `matched` | Tiếp tục tra cứu trong phạm vi thủ tục |
| `ambiguous` | Đưa ra các thủ tục phù hợp và yêu cầu chọn |
| `not_found` | Yêu cầu cung cấp tên/mã hoặc chọn thủ tục |

Ở hai trường hợp chưa xác định được một thủ tục, hệ thống chưa tìm vector trên toàn kho để đoán câu trả lời.

### Bước 4: Lọc nguồn hợp lệ

Backend chỉ lấy chunk đã gắn với thủ tục, có liên kết tài liệu tương ứng, và thỏa các điều kiện:

- Thủ tục và tài liệu đang hoạt động.
- Tài liệu còn hiệu lực ở thời điểm tra cứu, nếu có khai báo ngày hiệu lực.
- Địa bàn phù hợp với bộ lọc, nếu người dùng đã chọn địa bàn.
- Có tham chiếu nguồn hợp lệ; nguồn local cần còn tệp để mở.

Mặc định hệ thống giới hạn tập xét trong bộ nhớ ở 20.000 chunk. Vượt giới hạn sẽ báo lỗi yêu cầu chuyển sang chỉ mục phù hợp, thay vì âm thầm tìm trên một phần dữ liệu.

### Bước 5: Tìm kiếm kết hợp

Hai cách tìm kiếm có vai trò bổ sung cho nhau:

| Cách tìm | Cách hoạt động |
|---|---|
| BM25 | Chấm điểm theo từ trong câu hỏi và tiêu đề, mục, nội dung chunk; phù hợp với từ khóa cụ thể |
| Cosine vector | Tạo embedding câu hỏi rồi so sánh với embedding chunk; bổ sung khả năng tìm theo ngữ nghĩa |

Khi bật embedding, câu hỏi được gửi tới provider đang cấu hình. Với Colab, model/profile của các chunk phải khớp cấu hình hiện tại; nếu không khớp hoặc thiếu vector, backend yêu cầu lập lại chỉ mục.

Hệ thống dùng **RRF (Reciprocal Rank Fusion)** để hợp nhất các bảng xếp hạng, rồi chọn các kết quả đầu; `RETRIEVAL_TOP_K` mặc định là 4. Điểm RRF là điểm hợp nhất thứ hạng, không phải phần trăm câu trả lời đúng.

Vector hiện lưu dạng JSON trong database. Việc so sánh cosine thực hiện chính xác trong bộ nhớ backend, chưa dùng pgvector hoặc ANN.

Nếu chủ động cấu hình `EMBEDDING_PROVIDER=disabled`, tìm kiếm dùng BM25. Khi đang bật Colab mà Colab lỗi, luồng hiện tại báo lỗi; không tự động chuyển sang BM25 để hoàn tất lượt đó.

### Bước 6: Thu thập dữ kiện và gắn trích dẫn

Ngoài các chunk được xếp hạng, backend lấy bước thực hiện, hồ sơ và thông tin giải quyết đã biên tập cho thủ tục. Từng dữ kiện phải có nguồn trong phạm vi hợp lệ mới được đưa vào câu trả lời.

Nguồn cho dữ kiện có thể được bổ sung vào danh sách trích dẫn, nên số nguồn cuối cùng có thể nhiều hơn số chunk tìm kiếm ban đầu. Mỗi nguồn được đánh số `[1]`, `[2]`… và đi kèm tiêu đề, đoạn nội dung, vị trí nếu có, cùng URL do backend xác định.

Nếu chỉ dẫn tới tài liệu mà chưa chọn chunk, nguồn được đánh dấu ở cấp tài liệu; hệ thống không tự tạo số trang để làm như đã có vị trí trích dẫn cụ thể.

### Bước 7: Quyết định cách trả lời

Trước khi soạn nội dung chi tiết, hệ thống xét các nhánh:

- Chưa rõ thủ tục: yêu cầu làm rõ.
- Không có nguồn hợp lệ: thông báo thiếu dữ liệu phù hợp.
- Có nguồn theo địa phương nhưng chưa chọn địa bàn: yêu cầu chọn địa bàn trước khi trả nội dung áp dụng.
- Đủ điều kiện: tạo câu trả lời theo `ANSWER_MODE`.

**Chế độ `extractive`:** backend dựng câu trả lời từ dữ kiện có cấu trúc và trích đoạn. Các mục chính là bước thực hiện, hồ sơ, cơ quan, thời hạn, lệ phí và kết quả. Mục chưa có nguồn được ghi rõ là chưa có dữ liệu. Chế độ này không gọi LLM để sinh văn bản.

**Chế độ `llm`:** backend dựng context có giới hạn độ dài, thêm prompt, lịch sử trong ngân sách cấu hình và câu hỏi, rồi gọi dịch vụ LLM. Sau phần model sinh, backend ghép thêm nội dung chuẩn từ dữ kiện có nguồn và danh sách nguồn. Muốn dùng chế độ này cần cấu hình dịch vụ LLM riêng; API ViLegalBERT trên Colab chỉ đảm nhiệm embedding.

### Bước 8: Stream về trình duyệt và lưu kết quả

Backend trả dữ liệu bằng **SSE (Server-Sent Events)**: trình duyệt nhận nhiều sự kiện liên tiếp trên cùng response HTTP. Frontend lần lượt cập nhật thủ tục, nguồn, dữ liệu trả lời và các phần nội dung `delta`.

Trong chế độ `extractive`, backend đã dựng văn bản rồi chia thành từng phần để truyền; hiệu ứng hiện dần không có nghĩa ViLegalBERT đang sinh từng từ.

Khi hoàn tất, backend lưu nội dung, thủ tục, `answer_data`, snapshot nguồn, chuyển message sang `completed`, phát sự kiện `saved` rồi kết thúc bằng `[DONE]`. Nếu luồng lỗi hoặc bị ngắt, phần nội dung đã có được lưu với trạng thái `interrupted` khi cơ chế dọn dẹp của luồng thực thi được chạy.

Mã chính: `backend/routes/chat.py`, `backend/services/chat_service.py`, `backend/services/conversation_service.py`, `frontend/src/services/api.ts`.

## 8. Ví dụ một lượt tra cứu

Ví dụ sau chỉ minh họa luồng kỹ thuật, không cung cấp thông tin thủ tục thực tế.

Giả sử nhân sự đã nhập văn bản về thủ tục A, tạo thủ tục A trong danh mục, gắn đúng chunk và nhập các bước, giấy tờ có dẫn nguồn.

1. Người dân hỏi: “Thủ tục A cần giấy tờ gì?”.
2. React gửi câu hỏi tới Flask kèm cookie phiên và bộ lọc đã chọn.
3. Flask lưu lượt hỏi, xác định thủ tục A từ tên trong danh mục.
4. Backend lọc các chunk thuộc A theo trạng thái, hiệu lực, địa bàn và nguồn.
5. BM25 tìm theo từ khóa; Colab tạo vector câu hỏi để tìm thêm theo ngữ nghĩa nếu bật embedding.
6. RRF hợp nhất kết quả. Backend lấy thêm các giấy tờ có nguồn đã biên tập cho A.
7. Backend dựng câu trả lời, gửi dần về React, sau đó lưu nội dung và nguồn.
8. Người dân mở trích dẫn để tải tệp gốc qua API có xác thực.

Nếu người dân hỏi tiếp “Thời hạn bao lâu?”, quy tắc nhận diện câu hỏi tiếp có thể dùng thủ tục A từ lịch sử. Nếu chưa có thời hạn kèm nguồn hợp lệ, hệ thống báo thiếu dữ liệu cho mục đó.

## 9. Dữ liệu được lưu ở đâu?

| Vị trí / bảng | Nội dung |
|---|---|
| `data/raw/<checksum>` | Tệp nguồn local; tên lưu không có phần mở rộng là bình thường, tên tệp gốc nằm trong database |
| `users`, `auth_sessions` | Tài khoản, vai trò, mật khẩu hash, phiên và CSRF |
| `documents` | Metadata tài liệu, checksum, trạng thái, hiệu lực và tham chiếu nguồn |
| `chunks` | Văn bản đã chia đoạn, vị trí, loại nội dung, vector và định danh embedding |
| `procedures` | Mã, tên, aliases, địa bàn và thông tin giải quyết |
| `procedure_documents`, `procedure_chunks` | Liên kết tài liệu và phạm vi đoạn văn của từng thủ tục |
| `procedure_steps`, `procedure_requirements` | Bước thực hiện và giấy tờ kèm nguồn |
| `conversations`, `messages` | Chủ hội thoại, nội dung, trạng thái, thủ tục và snapshot nguồn |

Mở nguồn local sử dụng `/api/documents/<id>/file` và cần đăng nhập. Snapshot trong lịch sử giữ lại thông tin trích dẫn tại lúc trả lời; nó không bảo đảm tệp vẫn mở được sau khi nguồn bị xóa. Xóa bản ghi tài liệu hiện giữ tệp gốc trên đĩa, nhưng API mở nguồn vẫn cần bản ghi tồn tại.

Vì tệp và metadata nằm ở hai nơi, sao lưu cần bao gồm cả database lẫn `data/raw/`.

## 10. Khởi động và kiểm tra hệ thống

Để thực hiện đủ luồng hỏi đáp với Colab, cần database đã migration, API Colab đang chạy, backend và frontend. Hướng dẫn cài đặt và lệnh chạy đầy đủ nằm trong [README](../README.md).

Trình tự vận hành:

1. Kiểm tra PostgreSQL và cấu hình database trong `backend/.env`.
2. Chạy model/tokenizer và các cell API trên Colab, lấy URL, API key và profile hiện tại.
3. Cập nhật `backend/.env.colab`, khởi động backend và kiểm tra embedding.
4. Khởi động frontend; Vite chuyển request `/api` tới backend cổng 5000 theo cấu hình dự án.
5. Đăng nhập nhân sự, nhập tài liệu, biên tập thủ tục và gắn nguồn.
6. Đăng nhập người dân, hỏi thử, mở nguồn và kiểm tra lịch sử.

Với các setting embedding và `ANSWER_MODE`, thứ tự ưu tiên là biến môi trường tiến trình → `.env.colab` → `.env`. Sửa cấu hình cần khởi động lại backend.

URL hoặc API key Colab thay đổi nhưng pipeline/profile không đổi thì không cần tạo lại vector chỉ vì URL/key đổi. Khi đổi model hoặc profile, cần đồng bộ cấu hình và reindex các tài liệu liên quan để vector câu hỏi và vector tài liệu tương thích.

| Kiểm tra | Ý nghĩa |
|---|---|
| `GET /api/health` | Tiến trình backend phản hồi và cung cấp một số trạng thái cấu hình |
| `GET /api/ready` | Backend truy cập được các bảng database được kiểm tra |
| `scripts/check_embeddings.py` | Kiểm tra dịch vụ embedding thật và hợp đồng vector |
| Log backend | Xác định giai đoạn upload, batch embedding hoặc lỗi xử lý |

`health` và `ready` không xác nhận Colab đang hoạt động. Colab chạy theo phiên nên cần giữ runtime và endpoint hoạt động trong lúc sử dụng chức năng embedding.

Google Drive còn mã tích hợp và trường dữ liệu phục vụ phương án khác, nhưng kiến trúc đang được hướng dẫn trong README dùng tệp local. Muốn hiểu chính xác nơi lưu tệp khi vận hành cần đối chiếu cấu hình storage của backend.

## 11. Bản đồ mã nguồn để đọc tiếp

| Muốn hiểu phần nào | Tệp chính |
|---|---|
| Khởi tạo Flask, đăng ký API, xử lý lỗi | `backend/app.py` |
| Cấu hình và giá trị mặc định | `backend/config.py` |
| Nhận tài liệu, tải nguồn, reindex | `backend/routes/documents.py` |
| Điều phối nhập tài liệu | `backend/services/ingestion_service.py` |
| Trích xuất, làm sạch, chia đoạn | `backend/ingestion/` |
| Gọi Colab và kiểm tra vector | `backend/ai/colab_embeddings.py`, `backend/ai/embeddings.py` |
| API và pipeline Colab | `colab/README.md`, `colab/ViLegalBERT_Colab_API.ipynb` |
| Biên tập và xác định thủ tục | `backend/services/procedure_service.py` |
| Lọc nguồn được phép dùng | `backend/repositories/chunk_repository.py` |
| BM25, tìm vector, hợp nhất thứ hạng | `backend/services/retrieval_service.py`, `backend/ai/vectorstore.py`, `backend/services/reranking_service.py` |
| Dữ kiện, trích dẫn và câu trả lời chuẩn | `backend/services/answer_service.py` |
| Điều phối hỏi đáp và streaming | `backend/services/chat_service.py`, `backend/routes/chat.py` |
| Hội thoại và trạng thái message | `backend/services/conversation_service.py` |
| Giao diện chat và kết nối API | `frontend/src/App.tsx`, `frontend/src/services/api.ts` |

Tài liệu liên quan: [API](api.md), [tài khoản](accounts.md), [kịch bản kiểm thử người dùng](UAT.md), [hướng dẫn Colab](../colab/README.md).
