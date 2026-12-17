# P4.1 · Từ chủ đề đến phiếu duyệt

Bộ lập kế hoạch dùng quy tắc và hồ sơ thiết kế do người nghiên cứu xem xét. Không gọi LLM. Không thực thi thí nghiệm, tự phê duyệt, tự khóa hay tự công bố. Giao thức đầu ra là dự thảo phát triển tổng hợp schema 2. Việc chuẩn bị worker và chạy thật là bước riêng sau duyệt.

## Tạo phiếu

Từ gốc ASRH-Core, chạy một trong các lệnh sau với mã dự án chưa dùng. Có thể thay `asrh plan` bằng `asrh v2 plan`.

```powershell
python -m asrh plan create --project demo-ml --topic "Phân loại mất cân bằng trong học máy"
python -m asrh plan create --project demo-heat --topic "Sai phân hữu hạn cho phương trình nhiệt" --provider both --limit 7
python -m asrh plan create --project demo-sun --topic "Dự báo bức xạ mặt trời ngắn hạn"
```

Mặc định tìm trong danh mục mẫu ngoại tuyến gồm chín tiêu đề và DOI từ Crossref/OpenAlex. Dùng --catalog FILE với danh mục JSON cục bộ lớn hơn, là một mảng đối tượng có title và doi. Không đưa dữ liệu bí mật vào danh mục. Tham số --provider crossref, openalex hoặc both mới bật tra cứu mạng. Mỗi hồ sơ định nghĩa một truy vấn tiếng Anh chung và một truy vấn cho mỗi điều kiện. Chỉ chuỗi truy vấn được gửi đi. Giới hạn 1–20 bản ghi mỗi nguồn mỗi truy vấn. Thử lại tối đa một lần cho đúng nguồn khi HTTP 429, 502, 503 hoặc 504. Kiểm tra trạng thái từng nguồn trong phiếu. Không coi truy vấn lỗi là không tìm thấy bài.

## Cách đọc kết quả

Xem .asrh/v2/plans-v1/ID/review.md và review.json. Thư mục nằm dưới --workspace nếu có. Phiếu tóm tắt và bản JSON chứa dự thảo chưa phê duyệt. Chỉ xem xét đề xuất của đúng mã review_hash.

- Nhận dạng chủ đề tiếng Việt hoặc Anh theo cụm từ trong hồ sơ. Dừng HOLD nếu không xác định được duy nhất hồ sơ, thiếu hai tiêu đề khác nhau có DOI phù hợp hoặc preflight không đạt. CLI trả mã 2 cho HOLD.
- Lọc tiêu đề theo các nhóm từ khóa, gộp DOI chuẩn hóa. Chỉ lưu mức METADATA_ONLY. Các cặp locators trong review.json trỏ tới chỉ số ảnh chụp truy vấn và bản ghi, đếm từ 0. Mở plan trace để tra SHA-256 tệp. Dữ liệu trong objects/XX/HASH với XX là hai ký tự đầu.
- So sánh từng điều kiện với tiêu đề gần nhất. Ưu tiên điều kiện người dùng nêu, sau đó hướng chưa thấy trùng trên tiêu đề, cuối cùng theo thứ tự hồ sơ. Khi có dấu hiệu trùng, đề xuất kiểm tra khả năng tái lập. Không diễn giải kết quả bài báo từ tiêu đề. Mọi hướng đều UNVERIFIED về tính mới.
- Phản biện gồm phản ví dụ, nhiễu, kiểm soát, điểm đối chiếu toàn văn và quy tắc quyết định. Câu hỏi, giả thuyết và tham số xuất phát từ hồ sơ, không phải kết luận của các bài tìm thấy.
- Chỉ hướng đứng đầu có dự thảo giao thức. Tám cặp, mỗi cặp một seed, hoán vị đầy đủ 256 cách đổi dấu và bootstrap 4.000 lần. Thời gian 5 giây mỗi lượt, một lần thử lại khi hạ tầng lỗi. --cpu mặc định 80 giây dự trữ. Chưa kiểm công suất, tính hoán đổi hay thời gian thực của worker.

## Kiểm tra và quyết định

```powershell
python -m asrh plan show --project demo-ml
python -m asrh plan verify --project demo-ml
python -m asrh plan trace --project demo-ml
```

verify kiểm chuỗi, từng artifact, liên kết, hai bản phiếu và tạo lại đề xuất từ phản hồi đã lưu mà không truy vấn mạng. Không chỉnh sửa phiếu tại chỗ. Dùng mã dự án mới nếu đổi đề bài hay thiết kế.

Chỉ người duyệt thực hiện thao tác sau khi kiểm tra phạm vi, toàn văn, đối chứng, giả định, chi phí và phương pháp đo. Chọn approve hoặc reject một lần, thay các giá trị mẫu bên dưới. Không truyền mật khẩu hoặc khóa API. Hệ thống kiểm ràng buộc nội dung và ghi danh tính tự khai trên tài khoản cục bộ, chưa xác thực danh tính độc lập.

```powershell
python -m asrh plan approve --project demo-ml --review-hash HASH --reviewer "Tên người duyệt" --reason "Lý do cụ thể"
python -m asrh plan export --project demo-ml
```

Lệnh export chỉ ghi protocol.json khi đã duyệt, không ghi đè. Dùng [quy trình P2.1](CUSTOM_EXPERIMENTS.md) sau khi đã có worker tin cậy. Duyệt đề xuất không cấp quyền cho mã Python hoặc đánh giá kín.

## Lĩnh vực mới

Sao chép một đối tượng con từ [profiles.json](../../asrh/planning/profiles.json) sang một tệp JSON độc lập rồi dùng --profile FILE. Điều chỉnh query, anchors (mỗi nhóm phải có ít nhất một từ khớp), baseline, candidate, metric, unit, replication, alternative, input, control và confound. Mỗi mục trong options có condition, query, terms, counterexample và parameters. Khai báo 2–4 hướng. Tham số mỗi hướng ghi đè input chung. Thử với danh mục cục bộ trước khi bật mạng. Hệ thống hiện sinh thiết kế ghép cặp, một chỉ tiêu chính, hai phương án.
