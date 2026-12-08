# Chatbot RAG tra cứu thủ tục hành chính

## 1. Tổng quan dự án

Ứng dụng hỗ trợ tra cứu thủ tục hành chính bằng tiếng Việt từ văn bản nguồn. Công dân đặt câu hỏi, xác nhận thủ tục và các mục cần tra cứu, rồi nhận câu trả lời kèm đoạn trích để đối chiếu. Nhân sự quản lý tài liệu, xây dựng phạm vi nguồn theo từng thủ tục, bóc tách thông tin và duyệt nội dung trước khi công bố.

Hệ thống gồm giao diện React, API Flask, cơ sở dữ liệu PostgreSQL và dịch vụ mô hình chạy trên Google Colab. Backend dùng RAG để truy xuất bằng chứng trước khi gọi mô hình sinh nội dung. Hội thoại và nguồn trích dẫn được lưu theo tài khoản.

## 2. Đặc thù của tài liệu đầu vào

Văn bản hành chính có cấu trúc phân cấp như Chương, Mục, Điều, Khoản và Điểm. Nội dung về một thủ tục có thể nằm rải rác giữa phần mô tả riêng, quy định chung, phụ lục, biểu mẫu hoặc văn bản được dẫn chiếu. Hồ sơ, lệ phí và thời hạn cũng có thể thay đổi theo trường hợp, địa bàn và thời điểm hiệu lực. Vì vậy, pipeline giữ vị trí pháp lý, số hiệu văn bản và mốc trang khi có dữ liệu để khoanh vùng và dẫn nguồn.

| Định dạng | Cách đọc |
| --- | --- |
| PDF | Dùng `pypdf` để trích văn bản theo bố cục từng trang và lưu mốc trang. PDF ảnh cần được OCR để có lớp văn bản trước khi tải lên. |
| DOCX | Đọc đoạn văn và bảng theo thứ tự xuất hiện, dùng kiểu Heading/Title/Tiêu đề để bổ sung mốc cấu trúc. |
| TXT, MD | Đọc văn bản UTF-8, hỗ trợ BOM và nhận diện cấu trúc dựa trên nội dung. |

Yêu cầu tải lên có giới hạn 20 MiB, tính cả phần bao multipart. Văn bản trích xuất phải có nội dung và tối đa 300.000 ký tự.

## 3. Pipeline xử lý chi tiết

```mermaid
flowchart TD
    subgraph A["1. Lập chỉ mục kho tài liệu"]
        A1["Nhân sự tải tài liệu"] --> A2["Trích văn bản và nhận diện cấu trúc"]
        A2 --> A3["Chia đoạn và tạo embedding ViLegalBERT"]
        A3 --> A4["Lưu tài liệu, đoạn và vector trong PostgreSQL"]
    end
    subgraph B["2. Xây dựng và duyệt thủ tục"]
        B1["Tạo thủ tục và tìm vùng nguồn làm mốc"] --> B2["Mở rộng theo quy định chung và dẫn chiếu"]
        B2 --> B3["Lưu phạm vi nguồn theo thủ tục"]
        B3 --> B4["Qwen3-4B bóc tách các trường thành bản nháp"]
        B4 --> B5["Nhân sự đối chiếu, duyệt và công bố"]
    end
    subgraph C["3. Tra cứu và trả lời"]
        C1["Câu hỏi và lịch sử hội thoại"] --> C0["Xếp hạng thủ tục đã công bố theo danh mục và độ khớp với chunk riêng"]
        C0 --> C2["Qwen3-4B đề xuất thủ tục hoặc hỏi thêm"]
        C2 --> C3["Người dùng xác nhận lựa chọn"]
        C3 --> C4["Truy xuất chunk riêng và dùng chung của thủ tục đã xác nhận"]
        C4 --> C5["Qwen3-4B sinh câu trả lời kèm trích dẫn"]
        C5 --> C6["Lưu hội thoại và trả kết quả qua SSE"]
    end
    A4 --> B1
    B5 -->|"Danh mục đã công bố"| C0
    B3 -->|"Chunk procedure của các thủ tục đã công bố"| C0
    B3 -->|"Chunk procedure và shared của thủ tục đã xác nhận"| C4
```

### 3.1. Lập chỉ mục kho tài liệu dùng chung

1. Backend dùng SHA-256 của tệp cùng tiêu đề để nhận diện các lần tải lặp. Tệp mới được lưu cùng văn bản trích xuất và số hiệu nếu nhận diện được.
2. Bộ phân tích bố cục nhận diện tiêu đề, cấu trúc Điều/Khoản/Điểm, các vùng thủ tục, quy định chung, phụ lục và các dẫn chiếu. Mốc trang PDF và vị trí ký tự kết nối đoạn trích với văn bản gốc.
3. Hệ thống chia theo đơn vị cấu trúc trước. Đơn vị dài được chia thành đoạn tối đa khoảng 650 ký tự, chồng lấn 75 ký tự. Mỗi đoạn giữ mô tả ngữ cảnh từ tiêu đề vùng và mục.
4. Flask gửi tiêu đề ngữ cảnh và nội dung tới `/embed` theo lô 16 đoạn. Vector từng lô được lưu ngay. Tài liệu chuyển từ `indexing` sang `active` sau khi hoàn tất. Khi tiếp tục lần tải gián đoạn, backend chỉ vector hóa các đoạn còn thiếu.

### 3.2. Xây dựng cơ sở tri thức và công bố thủ tục

1. Nhân sự nhập tên và thông tin mô tả thủ tục, có thể gắn tài liệu nguồn ưu tiên. Backend tìm vùng làm mốc trong kho đang hoạt động, sau đó mở rộng theo cấu trúc, quy định liên quan và các dẫn chiếu tìm được. Khi chọn nguồn, hệ thống xét ngày hiệu lực và địa bàn dựa trên metadata hiện có.
2. Phạm vi của thủ tục được lưu trong `Procedure.fields._knowledge` với tài liệu gốc, ánh xạ ID đoạn sang vai trò `procedure` hoặc `shared` và chữ ký SHA-256 của dữ liệu dùng để xây dựng phạm vi.
3. Với từng trường, bộ truy xuất kết hợp BM25 trên văn bản đã chuẩn hóa và độ tương đồng cosine với vector ViLegalBERT. Việc xếp hạng có xét tiêu đề và phạm vi nguồn. Bóc tách và hỏi đáp dùng chung bộ truy xuất, chọn tối đa 12 đoạn mỗi trường.
4. Qwen3-4B bóc tách bảy trường gồm **đối tượng**, **điều kiện**, **lệ phí**, **thời gian xử lý**, **hồ sơ**, **cơ quan tiếp nhận** và **quy trình**. Bản nháp lưu tiến độ, giá trị, nguồn và cảnh báo theo trường. Backend kiểm tra chữ ký và tiến độ trước khi cập nhật để tránh ghi đè dữ liệu đã thay đổi.
5. Nhân sự đối chiếu bản nháp với nguồn và quyết định duyệt hoặc hủy. Khi duyệt, giá trị và nguồn hợp lệ được lưu vào thủ tục, rồi thủ tục chuyển sang `active` để xuất hiện trong danh mục tra cứu.

### 3.3. Hỏi đáp có trích dẫn

1. `POST /api/chat` nhận câu hỏi, tham chiếu hội thoại nếu có, ngày tra cứu và địa bàn nếu được cung cấp. Backend xếp hạng các thủ tục đã công bố dựa trên câu hỏi, thông tin danh mục, thủ tục gần nhất trong hội thoại và độ khớp với các chunk có vai trò `procedure` trong phạm vi đã lưu của từng thủ tục. Qwen3-4B nhận tối đa 12 ứng viên để đề xuất tối đa 5 thủ tục hoặc hỏi thêm. Backend gợi ý các trường tra cứu qua cụm từ trong câu hỏi.
2. Người dùng chọn thủ tục, trường thông tin, bổ sung bối cảnh nếu cần và xác nhận. Backend kiểm tra lựa chọn dựa trên đề xuất mới nhất của hội thoại.
3. Backend lấy các chunk có vai trò `procedure` và `shared` trong phạm vi đã lưu của thủ tục được xác nhận, lọc nguồn theo trạng thái, ngày hiệu lực và địa bàn rồi truy xuất riêng cho từng trường. Qwen3-4B sinh câu trả lời theo từng trường từ câu hỏi và các đoạn đã chọn.
4. Flask kiểm tra và đánh lại số trích dẫn theo danh sách nguồn chung. Sau khi lưu hội thoại, API trả câu trả lời hoàn chỉnh, dữ liệu có cấu trúc và nguồn qua SSE. Người dùng có thể mở đoạn trích hoặc tệp gốc tại trang PDF nếu có mốc trang.

## 4. Cơ sở dữ liệu

PostgreSQL lưu cả dữ liệu nghiệp vụ và cơ sở tri thức. SQLAlchemy quản lý model. Tệp gốc được lưu dạng nhị phân. Metadata, vector và thông tin linh hoạt theo trường được lưu trong các cột JSON. Backend tính BM25 và cosine trong Python. Khi thiếu `DATABASE_URL`, Flask mặc định dùng SQLite.

| Bảng | Dữ liệu chính |
| --- | --- |
| `users` | Tài khoản `citizen` hoặc `staff`, mật khẩu băm scrypt và trạng thái tài khoản. |
| `auth_sessions` | Phiên đăng nhập, mã băm token phiên, mã CSRF và thời điểm hết hạn. |
| `document` | Tên tài liệu, tệp gốc, văn bản trích xuất và metadata bố cục, trạng thái, hiệu lực. |
| `chunk` | Đoạn thuộc tài liệu, thứ tự, mô tả ngữ cảnh, phạm vi và vector embedding. |
| `procedure` | Mã, tên, trường nghiệp vụ, tài liệu liên kết và phạm vi cơ sở tri thức. |
| `draft` | Bản nháp theo thủ tục, giá trị đề xuất, tiến độ và bằng chứng theo trường. |
| `conversation` | Hội thoại thuộc người dùng, tiêu đề và thời điểm tạo. |
| `message` | Nội dung tin nhắn, vai trò, nguồn trích dẫn và dữ liệu trả lời. |

### Sơ đồ quan hệ thực thể (ERD)

```mermaid
erDiagram
    users ||..o{ auth_sessions : "có phiên"
    users ||..o{ conversation : "sở hữu"
    conversation ||..o{ message : "chứa"
    document ||..o{ chunk : "gồm các đoạn"
    procedure ||..o{ draft : "có bản nháp"
    procedure |o..o{ message : "ứng dụng · procedure_id"
    procedure }o..o{ document : "JSON · source_ids"
    procedure }o..o{ chunk : "JSON · _knowledge.chunks"

    users {
        varchar(36) id PK
        varchar(64) username UK
        varchar(200) full_name
        text password_hash
        varchar(20) role
        boolean is_active
        integer failed_logins
        timestamptz locked_until "NULL"
        timestamptz created_at
    }

    auth_sessions {
        varchar(64) token_hash PK
        varchar(36) user_id FK "ON DELETE CASCADE"
        varchar(64) csrf_token
        timestamptz expires_at "NULL"
    }

    conversation {
        integer id PK
        varchar(36) user_id FK
        varchar(100) title
        timestamptz created_at "NULL"
    }

    message {
        integer id PK
        integer conversation_id FK
        varchar(12) role
        text content
        json sources
        varchar(36) procedure_id "NULL, tham chiếu ở tầng ứng dụng"
        json answer_data "NULL"
    }

    document {
        varchar(36) id PK
        varchar(300) title
        varchar(300) filename
        bytea file
        text text
        json metadata_fields
    }

    chunk {
        varchar(36) id PK
        varchar(36) document_id FK
        integer position
        text content
        text contextual_description
        varchar(20) scope
        varchar(300) procedure_name "NULL"
        varchar(600) procedure_key "NULL"
        json vector
    }

    procedure {
        varchar(36) id PK
        varchar(100) code UK
        varchar(500) name
        json fields
        json source_ids
    }

    draft {
        varchar(36) id PK
        varchar(36) procedure_id FK
        json proposal
        json evidence
        timestamptz created_at "NULL"
    }
```

### Từ điển dữ liệu

#### `users`

| Cột | Kiểu PostgreSQL | Ý nghĩa |
| --- | --- | --- |
| `id` | `varchar(36)` | Khóa chính, UUID của tài khoản. |
| `username` | `varchar(64)` | Tên đăng nhập duy nhất. |
| `full_name` | `varchar(200)` | Họ tên hiển thị. |
| `password_hash` | `text` | Mật khẩu đã băm bằng scrypt. |
| `role` | `varchar(20)` | Vai trò `citizen` hoặc `staff`. |
| `is_active` | `boolean` | Cho biết tài khoản có đang hoạt động hay không. |
| `failed_logins` | `integer` | Số lần đăng nhập sai dùng để xét khóa tạm thời. |
| `locked_until` | `timestamptz` | Thời điểm hết khóa tạm thời. Có thể là `NULL`. |
| `created_at` | `timestamptz` | Thời điểm tạo tài khoản. |

#### `auth_sessions`

| Cột | Kiểu PostgreSQL | Ý nghĩa |
| --- | --- | --- |
| `token_hash` | `varchar(64)` | Khóa chính, mã băm SHA-256 của token phiên. |
| `user_id` | `varchar(36)` | Khóa ngoại đến `users.id`. Xóa tài khoản sẽ xóa các phiên tương ứng ở tầng database. |
| `csrf_token` | `varchar(64)` | Token CSRF của phiên, dùng để xác thực các yêu cầu thay đổi dữ liệu. |
| `expires_at` | `timestamptz` | Thời điểm phiên hết hạn. `NULL` biểu thị phiên không có hạn cố định ở phía server. |

#### `document`

| Cột | Kiểu PostgreSQL | Ý nghĩa |
| --- | --- | --- |
| `id` | `varchar(36)` | Khóa chính, UUID của tài liệu. |
| `title` | `varchar(300)` | Tiêu đề hiển thị trong kho tài liệu. |
| `filename` | `varchar(300)` | Tên tệp gốc khi tải lên. |
| `file` | `bytea` | Nội dung nhị phân của tệp gốc. |
| `text` | `text` | Văn bản trích xuất dùng để phân tích bố cục và hiển thị đoạn nguồn. |
| `metadata_fields` | `json` | Bố cục, số hiệu, trạng thái lập chỉ mục, mã băm tệp và thông tin hiệu lực hoặc địa bàn khi có. |

#### `chunk`

| Cột | Kiểu PostgreSQL | Ý nghĩa |
| --- | --- | --- |
| `id` | `varchar(36)` | Khóa chính, UUID của đoạn. |
| `document_id` | `varchar(36)` | Khóa ngoại đến `document.id`, xác định tài liệu chứa đoạn. |
| `position` | `integer` | Thứ tự của đoạn trong tài liệu. |
| `content` | `text` | Nội dung văn bản của đoạn. |
| `contextual_description` | `text` | Mô tả ngữ cảnh từ tiêu đề vùng và mục, được ghép với nội dung để tạo embedding. |
| `scope` | `varchar(20)` | Loại vùng trong bố cục tài liệu, chẳng hạn vùng thủ tục hoặc quy định chung. |
| `procedure_name` | `varchar(300)` | Tên thủ tục gắn với đoạn nếu có. Có thể là `NULL`. |
| `procedure_key` | `varchar(600)` | Khóa nhận diện thủ tục gắn với đoạn nếu có. Có thể là `NULL`. |
| `vector` | `json` | Mảng số lưu embedding của đoạn. Mảng rỗng biểu thị đoạn đang chờ vector hóa. |

#### `procedure`

| Cột | Kiểu PostgreSQL | Ý nghĩa |
| --- | --- | --- |
| `id` | `varchar(36)` | Khóa chính, UUID của thủ tục. |
| `code` | `varchar(100)` | Mã duy nhất của thủ tục. Mã mới có dạng `TT-<UUID>`. |
| `name` | `varchar(500)` | Tên thủ tục trong danh mục. |
| `fields` | `json` | Trạng thái, nhóm, bí danh, tình huống phổ biến, nội dung nghiệp vụ đã lưu, trích dẫn theo mục và phạm vi cơ sở tri thức. |
| `source_ids` | `json` | Danh sách ID tài liệu ưu tiên khi xây cơ sở tri thức, tham chiếu `document.id` ở tầng ứng dụng. |

Trong `fields`, khóa `_knowledge` lưu `signature` để kiểm tra thay đổi, `roots` là danh sách ID tài liệu gốc và `chunks` là ánh xạ ID đoạn sang vai trò `procedure` hoặc `shared`. Khóa `field_sources` lưu đoạn trích theo từng mục như lệ phí hoặc hồ sơ. Bảy mục nghiệp vụ được liệt kê ở phần [xây dựng và công bố thủ tục](#32-xây-dựng-cơ-sở-tri-thức-và-công-bố-thủ-tục).

#### `draft`

| Cột | Kiểu PostgreSQL | Ý nghĩa |
| --- | --- | --- |
| `id` | `varchar(36)` | Khóa chính, UUID của bản nháp. |
| `procedure_id` | `varchar(36)` | Khóa ngoại đến `procedure.id`. |
| `proposal` | `json` | Giá trị đề xuất cho từng mục nghiệp vụ. |
| `evidence` | `json` | Chữ ký cơ sở tri thức, tiến độ bóc tách, nguồn và cảnh báo theo mục. |
| `created_at` | `timestamptz` | Thời điểm tạo bản nháp. Schema cho phép `NULL`. |

#### `conversation`

| Cột | Kiểu PostgreSQL | Ý nghĩa |
| --- | --- | --- |
| `id` | `integer` | Khóa chính của hội thoại. |
| `user_id` | `varchar(36)` | Khóa ngoại đến `users.id`, xác định chủ sở hữu hội thoại. |
| `title` | `varchar(100)` | Tiêu đề hiển thị trong danh sách hội thoại. |
| `created_at` | `timestamptz` | Thời điểm tạo hội thoại. Schema cho phép `NULL`. |

#### `message`

| Cột | Kiểu PostgreSQL | Ý nghĩa |
| --- | --- | --- |
| `id` | `integer` | Khóa chính của tin nhắn. |
| `conversation_id` | `integer` | Khóa ngoại đến `conversation.id`. |
| `role` | `varchar(12)` | Vai trò của người gửi, như `user` hoặc `assistant`. |
| `content` | `text` | Nội dung câu hỏi, đề xuất hoặc câu trả lời. |
| `sources` | `json` | Danh sách đoạn nguồn và thông tin trích dẫn kèm tin nhắn. |
| `procedure_id` | `varchar(36)` | ID thủ tục đã tra cứu, tham chiếu `procedure.id` ở tầng ứng dụng. Có thể là `NULL`. |
| `answer_data` | `json` | Dữ liệu có cấu trúc như đề xuất chưa xác nhận hoặc lựa chọn đã xác nhận. Có thể là `NULL`. |

## 5. Cách thức triển khai

| Thành phần | Cách triển khai |
| --- | --- |
| Dịch vụ mô hình | Chạy notebook Colab. Flask backend gọi hai endpoint `/embed` và `/generate` qua tunnel HTTPS ngrok với Bearer token. Giữ runtime Colab hoạt động trong thời gian sử dụng. |
| PostgreSQL | Cấp database và tài khoản cho ứng dụng, sau đó cấu hình `DATABASE_URL`. Flask tạo bảng còn thiếu khi khởi động. Chạy migration SQL ở mục 9 nếu dùng schema cũ. |
| Flask API | Trên máy phát triển, dùng lệnh ở mục 9. Khi phục vụ qua HTTPS, chạy ứng dụng qua máy chủ WSGI, đặt `AUTH_COOKIE_SECURE=true` và đặt `FRONTEND_ORIGIN` theo URL giao diện. |
| Giao diện React | Khi phát triển, Vite chuyển tiếp `/api` tới Flask. Khi triển khai, chạy `npm ci` và `npm run build` trong `frontend/`, phục vụ `frontend/dist/` và cấu hình reverse proxy chuyển `/api` cùng origin tới Flask. Cho phép phản hồi SSE đi qua proxy. |

Workflow [GitHub Actions](.github/workflows/ci.yml) chạy kiểm thử backend, kiểm thử frontend và build frontend khi push hoặc mở pull request.

## 6. Đánh giá RAGAS

- **Mô hình chấm điểm** theo cấu hình báo cáo là OpenAI GPT-4o mini (`gpt-4o-mini`). Đây cũng là giá trị mặc định của `RAGAS_MODEL` trong script.
- **Mô hình embedding đánh giá** theo cấu hình báo cáo là OpenAI `text-embedding-3-small`, dùng cho **Answer Relevancy**. Workbook lưu kết quả theo mẫu và bảng tổng hợp. Script hiện tại gọi `COLAB_URL/embed` để lấy embedding đánh giá, còn notebook trong repo phục vụ ViLegalBERT tại endpoint này. Để tái lập cấu hình embedding của báo cáo, endpoint dùng khi đánh giá cần phục vụ `text-embedding-3-small` theo giao diện `ColabEmbeddings`.

Bảng trình bày hai bộ điểm từ tệp `ragas_results.xlsx` đính kèm báo cáo. **Điểm tổng hợp trong Excel** là giá trị ghi sẵn ở sheet `summary`. **Điểm trung bình của 40 câu hỏi** được tính lại từ các điểm theo từng câu ở sheet `results` và là cơ sở cho phần phân tích bên dưới. Các giá trị được làm tròn đến bốn chữ số thập phân.

| Chỉ số RAGAS | Khía cạnh được đánh giá | Điểm tổng hợp trong Excel | Điểm trung bình của 40 câu hỏi |
| --- | --- | ---: | ---: |
| Faithfulness | Mức độ các khẳng định trong câu trả lời có căn cứ từ đoạn nguồn đã truy xuất | 0,7875 | 0,7953 |
| Answer Relevancy | Mức độ nội dung câu trả lời bám sát câu hỏi của người dùng | 0,5213 | 0,4779 |
| Context Recall | Mức độ các đoạn đã truy xuất bao phủ thông tin cần thiết trong đáp án tham chiếu | 0,8007 | 0,8042 |
| Context Precision | Mức độ các đoạn liên quan đến đáp án tham chiếu được ưu tiên trong thứ tự truy xuất | 0,9956 | 0,9963 |

#### Diễn giải điểm trung bình của 40 câu hỏi

- **Faithfulness – 0,7953.** Chỉ số này xem xét câu trả lời sau khi sinh và đánh giá mức độ các khẳng định được những đoạn nguồn cung cấp cho mô hình hỗ trợ. Phần điểm còn thiếu phản ánh các câu trả lời có khẳng định chưa được nguồn hỗ trợ đầy đủ theo đánh giá của RAGAS.
- **Answer Relevancy – 0,4779.** Đây là điểm trung bình thấp nhất trong lần đánh giá. Nó phản ánh mức độ câu trả lời đi đúng trọng tâm của câu hỏi. Chẳng hạn, với câu hỏi về nơi nộp hồ sơ, phần trình bày dài về giấy tờ có thể làm câu trả lời kém tập trung dù giấy tờ đó được nêu trong nguồn. Ví dụ này minh họa cách đọc chỉ số. Cần đối chiếu từng câu hỏi và câu trả lời để xác định nguyên nhân điểm thấp trong bộ đánh giá.
- **Context Recall – 0,8042.** Các đoạn truy xuất bao phủ phần lớn thông tin trong đáp án tham chiếu theo điểm trung bình. Nếu đáp án cần cả mức lệ phí và trường hợp miễn lệ phí, việc chỉ tìm được đoạn nêu mức thu có thể làm giảm điểm này.
- **Context Precision – 0,9963.** Các đoạn liên quan thường được xếp rất cao trong kết quả truy xuất. Điều này có thể xảy ra cùng với Context Recall thấp hơn, chẳng hạn khi hệ thống xếp đúng đoạn về mức thu ở vị trí đầu nhưng chưa lấy được đoạn về miễn lệ phí.

Các chỉ số đo những khía cạnh khác nhau trên từng mẫu rồi được lấy trung bình. Chẳng hạn, Context Precision đạt 0,9963 là điểm về thứ tự truy xuất, còn Answer Relevancy đạt 0,4779 là điểm về nội dung câu trả lời cuối. Cặp điểm này cho thấy việc xếp các đoạn liên quan lên đầu có thể đi cùng với câu trả lời chưa bám sát nhu cầu người hỏi. Các điểm trung bình cũng chưa cho biết có bao nhiêu câu trả lời đạt một ngưỡng cụ thể.

Chênh lệch lớn nhất giữa hai cột là **Answer Relevancy**, khoảng **0,0434 điểm**, với giá trị tính lại thấp hơn giá trị tổng hợp ghi sẵn. Các chỉ số còn lại chênh dưới 0,0080 điểm. Workbook chưa cho biết nguyên nhân của sự khác biệt này.

[Script đánh giá](evaluation/evaluate_ragas.py) đọc CSV có hai cột `question` và `ground_truth`, đăng nhập API, tự xác nhận thủ tục đầu tiên cùng các trường được đề xuất, lấy câu trả lời và nội dung nguồn, rồi chấm bốn chỉ số. Script ghi đè tệp `evaluation/results/ragas_results.xlsx` với hai sheet `results` và `summary`. CSV hiện có trong repo chứa một câu mẫu. Để chạy lại trên bộ 40 câu, cần bộ câu hỏi và đáp án tham chiếu tương ứng.

## 7. Tech Stack

| Lớp | Công nghệ |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, React Markdown, Vitest |
| Backend | Python, Flask, Flask-CORS, Flask-SQLAlchemy, Pydantic, HTTPX |
| Dữ liệu | PostgreSQL, Psycopg 3, SQLite mặc định khi thiếu cấu hình database |
| Xử lý tài liệu | pypdf, python-docx, phân tích bố cục văn bản pháp lý |
| Truy xuất và sinh nội dung | BM25, cosine similarity, ViLegalBERT, Qwen3-4B, Hugging Face Transformers, PyTorch |
| Hạ tầng mô hình | Google Colab, ngrok |
| Đánh giá | RAGAS, OpenAI SDK, pandas, openpyxl |
| Kiểm thử tự động | unittest, Vitest, GitHub Actions |

## 8. Cây thư mục dự án

```text
.
├── .github/workflows/ci.yml
├── backend/
│   ├── app.py                 # Khởi tạo Flask và đăng ký API
│   ├── .env.example
│   ├── requirements.txt
│   ├── controllers/           # Điều phối yêu cầu HTTP
│   ├── routes/                # Khai báo endpoint
│   ├── models/                # Model tài khoản, tri thức và hội thoại
│   ├── schemas/               # Kiểm tra dữ liệu đầu vào
│   ├── services/
│   │   ├── ingestion/         # Đọc, phân tích bố cục và chia đoạn
│   │   └── rag/               # Truy xuất, nhận diện ý định, sinh nội dung
│   │       └── prompts/       # Prompt bóc tách và hỏi đáp
│   ├── ingestion/            # Mã xử lý tài liệu từ cấu trúc trước
│   ├── rag/                  # Mã RAG từ cấu trúc trước
│   ├── migrations/
│   └── tests/
├── colab/
│   └── RAG_Models.ipynb       # API embedding, sinh nội dung và tunnel
├── docs/legacy/
├── evaluation/
│   ├── data/questions.csv
│   ├── evaluate_ragas.py
│   └── results/ragas_results.xlsx
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── views/
│   ├── package.json
│   └── vite.config.ts
├── readmedn.md
└── README.md
```

## 9. Hướng dẫn chạy

Các lệnh dưới đây dùng PowerShell trên Windows. CI sử dụng Python 3.12 và Node.js 24. Cài và khởi động PostgreSQL trước khi thực hiện các bước.

### 9.1. Khởi động mô hình trên Colab

1. Mở [notebook RAG](colab/RAG_Models.ipynb) và chọn runtime GPU để dùng đầy đủ chức năng vector hóa, bóc tách và hỏi đáp. ViLegalBERT cũng chạy được trên CPU.
2. Thêm các Colab Secrets `NGROK_AUTHTOKEN`, `NGROK_DOMAIN` và `COLAB_API_KEY`, sau đó cấp quyền cho notebook đọc chúng.
3. Chạy các ô theo thứ tự và đăng nhập Hugging Face bằng tài khoản có quyền tải ViLegalBERT. Giữ notebook hoạt động và lấy URL HTTPS của tunnel.

### 9.2. Tạo PostgreSQL và cấu hình API

Chạy một lần bằng tài khoản quản trị PostgreSQL. Lệnh `createuser` yêu cầu đặt mật khẩu cho `cps_app`.

```powershell
createuser -h localhost -p 5432 -U postgres -P cps_app
createdb -h localhost -p 5432 -U postgres -O cps_app cps_db
Copy-Item backend/.env.example backend/.env
```

Điền `backend/.env`. Mã hóa theo URL nếu mật khẩu chứa ký tự đặc biệt như `@` hoặc `#`.

```dotenv
DATABASE_URL=postgresql+psycopg://cps_app:MAT_KHAU_CPS_APP@localhost:5432/cps_db
COLAB_URL=https://TEN_MIEN_NGROK
COLAB_API_KEY=GIA_TRI_TRUNG_VOI_COLAB_SECRET
```

Khi dùng database cũ, chạy migration sau với tài khoản sở hữu bảng để nâng chiều dài tên thủ tục lên 500 ký tự.

```powershell
psql -h localhost -p 5432 -U cps_app -d cps_db -v ON_ERROR_STOP=1 -f backend/migrations/20261129_procedure_name_length.sql
```

### 9.3. Khởi động backend và frontend

Từ thư mục gốc, cài thư viện Python, tạo tài khoản nhân sự một lần rồi chạy Flask. Lệnh `create-staff` yêu cầu nhập và xác nhận mật khẩu.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Set-Location backend
..\.venv\Scripts\python.exe -X utf8 -m flask --app app:create_app auth create-staff --username staff_demo --full-name "Nhân sự thử nghiệm"
..\.venv\Scripts\python.exe -X utf8 -m flask --app app:create_app run --host 127.0.0.1 --port 5000
```

Mở PowerShell khác tại thư mục gốc để kiểm tra backend và chạy giao diện.

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/ready
Set-Location frontend
npm ci
npm run dev
```

Mở <http://127.0.0.1:5173>. Đăng nhập bằng tài khoản nhân sự, tải tài liệu, tạo thủ tục, bấm **Tạo cơ sở tri thức**, tạo thông tin và duyệt bản nháp. Sau đó đặt câu hỏi về thủ tục đã công bố, xác nhận lựa chọn và mở một nguồn trích dẫn để kiểm tra. Có thể đăng ký tài khoản công dân qua giao diện.

### 9.4. Chạy bộ đánh giá có trong repo

Chuẩn bị thủ tục đã công bố và tài khoản đăng nhập. Trong `backend/.env`, bổ sung `EVAL_USERNAME`, `EVAL_PASSWORD` và `OPENAI_API_KEY`. Có thể đặt `EVAL_API_BASE` nếu API chạy ở địa chỉ khác hoặc `RAGAS_MODEL` để đổi mô hình chấm. Script lấy embedding từ URL và khóa Colab đã cấu hình. Chạy từ thư mục gốc khi backend và endpoint embedding đang hoạt động.

```powershell
.\.venv\Scripts\python.exe -m pip install "ragas>=0.4,<0.5" openai pandas openpyxl
.\.venv\Scripts\python.exe -X utf8 evaluation/evaluate_ragas.py
```
