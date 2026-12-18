# ASRH Core

Autonomous Scientific Research Harness (ASRH) tổ chức công việc của AI agent theo giao thức nghiên cứu, ngân sách thực thi và chuỗi bằng chứng có thể kiểm toán. Người nghiên cứu phê duyệt các quyết định khoa học.

## Trợ lý nghiên cứu cục bộ

ASRH có các lệnh hướng dẫn nghiên cứu, lưu và truy xuất toàn văn, kiểm bằng chứng theo phát biểu, thiết kế thử nghiệm và chạy mô phỏng đã đăng ký. Evidence Ledger hỗ trợ kiểm toán ngoại tuyến. Tra cứu Crossref, OpenAlex và tải PDF qua HTTPS cần thao tác rõ ràng.

```shell
python -m asrh --workspace .asrh/demo research init "Câu hỏi nghiên cứu" --constraints "Dùng bằng chứng đã lưu"
python -m asrh --workspace .asrh/demo research guide advise
python -m asrh experiment methods
python -m asrh workflow --help
```

[Hướng dẫn nghiên cứu cục bộ](docs/asrh-core-local.md) có mẫu giao thức phân loại, hồi quy và số đo ghép cặp, cùng lệnh chạy lại và trích xuất kết quả gốc. Dùng `workflow` cho các lệnh mô phỏng có tên trùng với CLI thử nghiệm bên dưới, hoặc đặt `--workspace` trước tên lệnh.

## Chạy thử ngoại tuyến

Dùng Python 3.11 trở lên. Ví dụ tổng hợp chạy bằng thư viện chuẩn. Lệnh dưới đây chạy từ thư mục repo.

```shell
python -m asrh freeze runs/demo examples/protocol.json examples/worker.py examples/input.json
python -m asrh run runs/demo
python -m asrh status runs/demo
python -m asrh dashboard runs/demo
python -m unittest discover -s tests -v
```

Mở dashboard tại [127.0.0.1:8765](http://127.0.0.1:8765). Giao thức mẫu cho phép một lượt chạy. Dùng thư mục mới khi bắt đầu lần tái lập hoặc phiên bản giao thức mới.

## Thành phần

| Đường dẫn | Chức năng |
| --- | --- |
| [AGENTS.md](AGENTS.md) và [.agents/skills](.agents/skills) | Quy tắc và 28 kỹ năng nghiên cứu từ hình thành giả thuyết đến kiểm toán, phản biện và viết báo cáo |
| [asrh/agents.py](asrh/agents.py) | Danh mục vai trò, provider ngoại tuyến theo handler và provider Codex xác thực |
| [asrh/campaign.py](asrh/campaign.py), [asrh/lab.py](asrh/lab.py) | Khóa giao thức, mã worker và đầu vào; chạy worker tin cậy với trần số lượt và thời gian |
| [asrh/ledger.py](asrh/ledger.py) | Evidence Ledger nối chuỗi SHA-256, kiểm tra hash artifact và lưu biên nhận kể cả khi thất bại |
| [asrh/agent_evaluation.py](asrh/agent_evaluation.py) | Phản biện theo bốn vai trò và benchmark tổng hợp cho ba cấu hình agent |
| [asrh/literature.py](asrh/literature.py) | Tra cứu metadata Crossref khi nhóm nghiên cứu cho phép dùng mạng |

## Dùng cho nghiên cứu mới

1. Viết câu hỏi, giả thuyết, chỉ tiêu chính và ngân sách trước khi freeze. Giao thức phải chỉ rõ giai đoạn development hoặc exploratory, cùng danh sách dependency ghim phiên bản.
2. Worker nhận một đối tượng JSON qua stdin và xuất một đối tượng có hai trường `result` và `cpu_seconds` qua stdout. Số CPU do worker tự ghi; timeout theo thời gian thực. Mỗi lượt trừ toàn bộ thời gian đã đặt trước khỏi ngân sách, kể cả lượt lỗi hoặc bị gián đoạn. Báo cáo trạng thái chứa hash của protocol, mã, đầu vào và kết quả.
3. Nếu dùng agent, chuẩn bị gói bằng chứng đã được phép chia sẻ. Lệnh `python -m asrh auth-status` kiểm tra Codex CLI đã được xác thực bằng ChatGPT trên máy. Hai lệnh dưới đây gọi dịch vụ trực tuyến. Thay `MODEL` bằng model được tài khoản hỗ trợ.

   ```shell
   python -m asrh agent-review approved-packet.json runs/review --model MODEL
   python -m asrh agent-benchmark runs/benchmark --model MODEL
   ```

   Gói phản biện là đối tượng JSON có khóa là ID bằng chứng. Bộ benchmark dùng sáu phiên với số lượt và giới hạn thời gian mỗi lượt bằng nhau giữa ba cấu hình. Báo cáo ghi token quan sát được. Phản hồi agent là nhận xét tư vấn, cần người nghiên cứu kiểm tra.
4. Để đánh giá xác nhận, lưu tập kín dưới quyền evaluator riêng, khóa ứng viên và giao thức, rồi xác minh cách ly tại nơi triển khai. CLI này chỉ thực thi giai đoạn phát triển và thăm dò.

Worker chạy trong tiến trình và thư mục tạm riêng với biến môi trường giới hạn. Đây là ranh giới chạy mã tin cậy. Quyền thư mục, quyền mạng, giới hạn CPU cưỡng chế và tài khoản evaluator cần được thiết lập ở tầng triển khai. Ledger kiểm tra tính toàn vẹn nội bộ; lưu journal head đã kiểm chứng ở nơi độc lập nếu cần phát hiện thay thế toàn bộ ledger.

Bản public gồm framework, quy tắc, skills và ví dụ tổng hợp. Chưa chọn giấy phép tái sử dụng.

## ASRH 2.0 dev

[Khởi động demo ngoại tuyến](docs/v2/GETTING_STARTED.md) · [Hướng dẫn](docs/v2/USER_GUIDE.md) · [Giới hạn](docs/v2/KNOWN_LIMITATIONS.md). Dùng python -m asrh v2 --help. Bản này chỉ chạy fixture tổng hợp.

### Thực nghiệm Python P2.1

[Hướng dẫn giao thức, worker và kiểm định](docs/v2/CUSTOM_EXPERIMENTS.md) · [Ví dụ máy học, nén dữ liệu và năng lượng](examples/p21/README.md). Chỉ cho phép thực thi Python đã kiểm tra.

### Kiểm chứng nhiều mô hình và xếp hạng P4.4

Dùng `python -m asrh plan challenge` với các phiếu P4.3 và mô hình NLI cục bộ để tìm phản chứng, kiểm lại bản sửa và xếp thứ tự xem xét. [Cách chạy và giới hạn](docs/v2/CHALLENGE.md).

### Tự phản biện và sửa dự thảo P4.3

Dùng `python -m asrh plan refine` để kiểm từng câu theo nguồn, xem trước bản sửa và đánh giá ngách. [Hướng dẫn chạy và kiểm toán](docs/v2/REVISION.md).

### Phản biện toàn văn P4.2

Dùng `python -m asrh plan explore` với chủ đề tự do, mô hình Ollama đã cài và 2–4 toàn văn cục bộ. [Hướng dẫn chạy năm vai trò và kiểm toán ngoại tuyến](docs/v2/FULLTEXT_PLANNER.md).

### Lập kế hoạch nghiên cứu P4.1

Dùng python -m asrh plan create --project demo-ml --topic 'Phân loại mất cân bằng' để lập phiếu ngoại tuyến. [Hướng dẫn tìm tài liệu, phản biện và duyệt giao thức](docs/v2/RESEARCH_PLANNER.md).
