# P4.3 · Kiểm nguồn, phản biện và sửa dự thảo

## Từ một phiếu P4.2

Dùng mã mới, giữ lại hồ sơ cũ. Ví dụ dưới đây giả định độ trễ thấp hơn là tốt và mỗi tải truy vấn được sinh độc lập. Thay hai tham số theo thiết kế thực tế. Nếu chưa rõ, bỏ tham số để hệ thống giữ phiếu.

~~~powershell
python -m asrh plan refine --project audit-02 --from-project index-01 --objective lower --replication "One independent workload per pair"
python -m asrh plan verify --project audit-02
python -m asrh plan trace --project audit-02
~~~

Lệnh đọc lại sổ gốc, nhập các câu trong phần so sánh, ngách, phản biện và phản ví dụ của năm vai trò đã hoàn tất. Trường ngách và phản biện kết thúc bằng dấu hỏi được coi là câu hỏi. Giả thuyết, thiết kế và tiêu chí bác bỏ được xét riêng. Dữ liệu được chuyển sang Evidence Ledger mới kèm mã phiếu gốc. Quyết định duyệt không được chuyển. Phiếu gốc ở HOLD sẽ giữ bản sửa để người nghiên cứu xử lý.

Có thể thêm `--model qwen2.5:1.5b` khi đã cài mô hình và chạy Ollama trên 127.0.0.1 cổng 11434. Từng lượt chỉ nhận câu chưa kết luận được và tối đa một câu gần theo từ khóa cho mỗi tham chiếu trong bốn tham chiếu đầu. Lưu yêu cầu, đầu ra, phiên bản mô hình và lỗi. Nhận xét ngữ nghĩa chỉ mang tính tham khảo. Lệnh mặc định và lệnh verify không cần mô hình.

## Từ tài liệu mới

Dùng hai đến bốn tệp như [P4.2](FULLTEXT_PLANNER.md). Ví dụ dưới đây là dữ liệu giả để thử chức năng. Lưu `Method A uses blocks.` vào a.txt và `Method B caches pages.` vào b.txt. Lưu nội dung sau vào brief.json.

~~~json
{
  "topic": "Does caching reduce latency on bursty reads?",
  "claims": [
    {"text": "Method A uses blocks.", "refs": ["D1P1"]},
    {"text": "Method B caches pages.", "refs": ["D2"]}
  ],
  "control": "Equal memory, hardware and workload",
  "proposal": {
    "baseline": "Method A",
    "candidate": "Method B",
    "condition": "bursty reads",
    "metric": "read_latency",
    "unit": "ms",
    "hypothesis": "Method B reduces read latency compared with Method A.",
    "falsifier": "No significant difference.",
    "replication": "individual reads"
  }
}
~~~

~~~powershell
python -m asrh plan refine --project audit-new --brief brief.json --full-text a.txt --full-text b.txt --objective lower --replication "One independently sampled workload"
~~~

D1 chỉ tệp thứ nhất, D2P3 chỉ trang thứ ba tệp thứ hai. Dùng một câu hoàn chỉnh trên mỗi mục. Tách câu theo dấu chấm, chấm hỏi, chấm than trước khoảng trắng hoặc cuối chuỗi, tối đa 100 câu. Viết tắt, OCR, bảng và công thức có thể làm sai ranh giới. Tham chiếu trong câu được ưu tiên. Không tự động xác minh DOI, dịch thuật hoặc tính đúng đắn ngoài phạm vi văn bản cung cấp.

## Đọc kết quả

Xem `.asrh/v2/plans-v1/<project>/review.md` và ba tệp JSON cùng thư mục.

- `citation-audit.json` giữ kết quả ban đầu, vị trí và câu gốc. Chỉ câu trùng nguyên văn sau chuẩn hóa khoảng trắng mới đạt kiểm tra văn bản. Chênh lệch số hoặc từ phủ định trên cùng khung câu là dấu hiệu cần kiểm tra. Khi chỉ có một đối chiếu rõ ràng, hệ thống đề nghị đổi tham chiếu hoặc khôi phục nguyên câu rồi kiểm tra lại. Nếu các nguồn xung đột, không tự chọn bên.
- `evolution.json` ghi giả thuyết cũ và mới, chiều chênh lệch ứng viên trừ đối chứng, tiêu chí bác bỏ và kết quả kiểm lại từng câu trong `second_pass`. Kiểm tra cả phần đã rút và phần tự sửa. Chiều hiệu ứng và đơn vị lặp là giả định thiết kế do người chạy cung cấp. Khoảng 95% hoàn toàn ngược hướng là tín hiệu phản bác trong bản thăm dò. Khoảng chứa 0 chưa đủ kết luận.
- `gap.json` cho biết độ phủ ban đầu, số câu sau sửa, tín hiệu trùng, đoạn gần nhất theo từ khóa mỗi nguồn và truy vấn tiếp theo. Tín hiệu trùng có thể bỏ sót từ đồng nghĩa. Ngân sách là dự kiến. Giá trị khoa học cần chuyên gia đánh giá. Không suy luận tính mới từ số câu trùng thấp.

HOLD trả mã 2. PENDING_HUMAN_REVIEW cho phép kiểm tra dự thảo P2.1 theo [quy trình duyệt](RESEARCH_PLANNER.md). Không tự duyệt hoặc chạy. Đối chiếu lại số liệu, nguồn, đơn vị lặp, công suất và mức hiệu ứng thực tiễn trước khi quyết định. Lệnh verify kiểm băm, dựng lại các kết quả từ sổ và đối chiếu các bản sao. Giữ riêng toàn bộ hồ sơ như tài liệu nguồn.
