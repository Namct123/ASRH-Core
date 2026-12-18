<p align="center">
  <img src="docs/assets/asrh-logo.svg" alt="ASRH Core" width="96" height="96" />
</p>

<h1 align="center">ASRH Core</h1>

<p align="center">
  <strong>Autonomous Scientific Research Harness</strong><br />
  Lập kế hoạch cùng AI, chạy thực nghiệm có kiểm soát và truy từng kết quả về dữ liệu đầu vào.
</p>

<p align="center">
  <a href="https://github.com/Namct123/ASRH-Core/actions/workflows/check.yml"><img src="https://github.com/Namct123/ASRH-Core/actions/workflows/check.yml/badge.svg?branch=main" alt="Core checks" /></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%2B-2563EB" alt="Python 3.11+" /></a>
  <a href="docs/RESEARCH_SKILLS.md"><img src="https://img.shields.io/badge/Research%20skills-28-087D92" alt="28 kỹ năng nghiên cứu" /></a>
  <a href="#bắt-đầu-nhanh"><img src="https://img.shields.io/badge/Mode-offline%20first-0F172A" alt="Ưu tiên ngoại tuyến" /></a>
  <a href="#lộ-trình"><img src="https://img.shields.io/badge/Status-development-64748B" alt="Đang phát triển" /></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>Tiếng Việt</strong><br />
  <a href="#bắt-đầu-nhanh">Bắt đầu nhanh</a> ·
  <a href="docs/README.md">Tài liệu</a> ·
  <a href="#kiến-trúc">Kiến trúc</a> ·
  <a href="#ví-dụ">Ví dụ</a> ·
  <a href="#kỹ-năng-nghiên-cứu">Kỹ năng nghiên cứu</a> ·
  <a href="#lộ-trình">Lộ trình</a>
</p>

## Tổng quan

ASRH Core là framework Python ưu tiên chạy cục bộ cho nhà nghiên cứu và kỹ sư cần giải thích cách tạo ra một kết quả tính toán. Hệ thống liên kết câu hỏi, giao thức, mã worker, đầu vào và kết quả kể cả khi gián đoạn. Agent AI có thể đề xuất giả thuyết và phản biện diễn giải dựa trên đoạn nguồn. Người nghiên cứu chọn giả định, kiểm tra mã và quyết định có tiếp tục hay không. Evidence Ledger lưu từng lượt chạy và mã băm để truy phát biểu về phép đo. Có thể chạy lại trong thư mục mới để đối chiếu kết quả.

## Điểm nổi bật

- **Lập kế hoạch từ nguồn.** Tìm trong danh mục cục bộ hoặc chủ động bật Crossref và OpenAlex. Lưu phản hồi để kiểm tra ngoại tuyến.
- **Phản biện từng câu.** Đối chiếu đoạn trích, tìm phản chứng và xem bất đồng giữa các mô hình cục bộ.
- **Khóa thực nghiệm.** Kiểm tra chỉ số, đơn vị, các ca, worker và ngân sách trước khi chạy.
- **Tiếp tục sau gián đoạn.** SQLite lưu lượt thử, thời hạn giữ việc và kết quả đã ghi. Bộ giám sát tự gửi heartbeat và lưu số đo CPU, bộ nhớ khi có.
- **Ước lượng hiệu ứng.** So sánh các cặp quan sát hoặc hai nhóm độc lập bằng kiểm định hoán vị và khoảng bootstrap.
- **Kiểm toán kết quả.** Kiểm tra chuỗi SHA-256, lần theo sự kiện cha và đối chiếu kết quả thô với lần chạy lại.

## ASRH trong thực tế

**Hệ số cản có làm giảm độ lớn chuyển vị sau hai giây?** Demo ngoại tuyến so sánh ba quỹ đạo ảo với nghiệm giải tích. Một lượt thử được chủ động ngắt. Dashboard cho thấy ba công việc hoàn tất, một lượt gián đoạn và không có công việc thất bại.

[![Dashboard dao động ảo với ba công việc hoàn tất và chuyển vị cuối theo từng hệ số cản](docs/assets/screenshots/dashboard.png)](docs/assets/screenshots/dashboard.png)

[Xem bằng chứng](docs/assets/screenshots/evidence.png) · [Xem kết quả thống kê](docs/assets/screenshots/experiment.png) · [Đọc báo cáo đã tạo](docs/assets/screenshots/report.png)

Dashboard hiện dùng nhãn tiếng Việt. Mọi ảnh đều dùng dữ liệu tổng hợp. [Chạy demo](#bắt-đầu-nhanh) hoặc [xem kết quả mẫu](docs/DEMO.md).

## Bắt đầu nhanh

### Yêu cầu và cài đặt

Dùng Git và Python **3.11 trở lên**. Chạy ở thư mục gốc của kho để CLI tìm thấy ví dụ và skill. Sau khi clone, demo dùng thư viện chuẩn và chạy ngoại tuyến, không cần GPU hay thông tin đăng nhập.

```bash
git clone https://github.com/Namct123/ASRH-Core.git
cd ASRH-Core
python -m venv .venv
```

Kích hoạt môi trường bằng `.\.venv\Scripts\Activate.ps1` trong PowerShell hoặc `source .venv/bin/activate` trong Bash. Nếu hệ thống đặt tên Python 3 là `python3`, dùng tên đó khi tạo môi trường.

### Chạy demo ngoại tuyến và kiểm tra bằng chứng

```bash
python -m asrh v2 doctor
python -m asrh v2 demo --project demo1
python -m asrh v2 evidence verify --project demo1
python -m asrh v2 dashboard --project demo1
```

Tìm `"matched": true` trong kết quả demo. Lệnh kiểm tra trả về `journal_head` và số lượt tham chiếu artifact. Khi lệnh cuối đang chạy, mở **`http://127.0.0.1:8766`** trên cùng máy. Dừng máy chủ chỉ đọc bằng Ctrl+C.

Dùng **mã dự án mới** khi chạy demo khác. Giữ `demo1` để xem lại dự án cũ. Báo cáo và `reproduction.zip` nằm trong `.asrh/v2/projects-v2/demo1/`. Xuất PDF là tùy chọn, cần Tectonic có bộ nhớ đệm và phông chữ phù hợp. [Thiết lập và xử lý lỗi](docs/DEMO.md)

## Kiến trúc

### Kiến trúc hệ thống

Bộ lập kế hoạch và bộ thực thi có **sổ bằng chứng riêng**. Người nghiên cứu kiểm tra đúng bản đề xuất, xuất giao thức đã duyệt và cung cấp worker đã kiểm tra. Demo tích hợp đi thẳng vào bộ thực thi.

```mermaid
flowchart TB
    R[Researcher] --> C[Python CLI]
    C --> P[Research planner]
    S[Local sources] --> P
    AI[Local AI] --> P
    P --> H[Human review]
    H -. Manual handoff .-> V[Preflight and lock]
    C --> V
    V --> Q[SQLite job queue]
    Q --> W[Worker process]
    W --> A[Controller analysis]
    A --> E[Execution ledger]
    E --> D[Dashboard]
    E --> F[Report and replay]
```

### Vòng đời nghiên cứu

| Bước | Trách nhiệm |
| --- | --- |
| 1–2 · Câu hỏi và nguồn | **Con người có công cụ hỗ trợ.** Giới hạn phạm vi, thu thập tài liệu và kiểm tra quyền sử dụng. |
| 3–4 · Giả thuyết và thiết kế | **Có hỗ trợ.** So sánh phương án, chọn chỉ số và xác định đơn vị lặp độc lập. |
| 5–6 · Kiểm tra và cho phép | **Kiểm tra tự động, con người quyết định.** Đọc preflight, kiểm tra mã và cho phép chạy. Phải duyệt rõ ràng mới xuất được giao thức từ bộ lập kế hoạch. |
| 7–8 · Thực thi và phân tích | **Tự động sau khi khởi chạy.** Xử lý các ca đã đăng ký và tính thống kê từ kết quả đã ghi. |
| 9–10 · Phát biểu và tái lập | **Phối hợp.** Kiểm tra liên kết, chạy lại gói và thẩm định ý nghĩa khoa học trước khi báo cáo. |

### Thực thi và phục hồi

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> RUNNING
    RUNNING --> CHECKPOINTED
    CHECKPOINTED --> RESULT_READY
    RUNNING --> RESULT_READY
    RESULT_READY --> COMPLETED
    RUNNING --> RETRY_PENDING
    CHECKPOINTED --> RETRY_PENDING
    RETRY_PENDING --> RUNNING
    RUNNING --> FAILED
    CHECKPOINTED --> FAILED
    QUEUED --> CANCELLED : Archive
    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

Mỗi lượt thử có mã riêng và một khoảng thời gian giữ việc gọi là lease. Heartbeat gia hạn lease trong giới hạn thời gian. Mô phỏng dao động có thể tiếp tục từ checkpoint tương thích. Ca Python tùy biến có thể cần chạy lại từ đầu vào. Khi phục hồi, hệ thống có thể áp dụng kết quả đã lưu tạm hoặc thử lại lượt gián đoạn đủ điều kiện. Sơ đồ minh họa một đường lưu trữ dự án. Khi đưa dự án vào lưu trữ, mọi việc ngoài `COMPLETED` và `FAILED` chuyển sang `CANCELLED`.

Worker có thể phải tính lại phần chưa ghi thành công. Bộ điều phối từ chối kết quả trùng hoặc quá hạn và kiểm tra việc áp dụng kết quả nhiều lần. CPU đặt trước được tính vào ngân sách. CPU đo được và bộ nhớ cư trú cực đại phản ánh tiến trình con khi thu được số liệu. [Chi tiết phục hồi](docs/v2/CHECKPOINT_RECOVERY.md)

### Truy xuất bằng chứng

```mermaid
flowchart TB
    P[Question and protocol] --> J[Registered cases]
    I[Inputs and worker identity] --> J
    J --> T[Attempt and reservation]
    T --> X[Raw result]
    X --> M[Metrics]
    M --> C[Recorded claim]
    C --> D[Development decision]
    D --> R[Report receipt]
    D --> B[Replay receipt]
```

Sơ đồ thể hiện quan hệ phụ thuộc dữ liệu. Mỗi sự kiện liên kết với sự kiện cha và các artifact định danh bằng mã băm nội dung. Giao thức chỉ định worker tích hợp hoặc gắn với mã nguồn worker tùy biến. Bản sửa kế hoạch giữ mã băm phiếu trước. [Truy kết quả bằng CLI](docs/DEMO.md#trace-a-result).

## Năng lực nghiên cứu

| Nhóm | Nội dung có thể kiểm tra |
| --- | --- |
| [Tìm tài liệu](docs/v2/RESEARCH_PLANNER.md) | Bản lưu metadata cục bộ hoặc từ mạng, lỗi từng nguồn và ngách đề xuất. Trùng tiêu đề chưa đủ để kết luận tính mới. |
| [Phát triển giả thuyết](docs/v2/FULLTEXT_PLANNER.md) | Phép so sánh, giải thích cạnh tranh, chỉ tiêu đo được và điều kiện bác bỏ. |
| [Phản biện đa vai trò](asrh/planning/deliberation.py) | Năm lượt gọi Ollama riêng để phân tích chủ đề, tổng hợp, đề xuất, phản biện và kiểm phương pháp. Các vai trò dùng chung mô hình. |
| [Kiểm chứng và sửa phát biểu](docs/v2/REVISION.md) | Câu gốc, vị trí trên trang, đề nghị sửa, câu chưa giải quyết và thiết kế mới. |
| [Kiểm chứng nhiều mô hình](docs/v2/CHALLENGE.md) | Các bộ phân loại cục bộ, đoạn phản chứng, vòng sửa hữu hạn, thứ hạng bằng nhau và lý do ưu tiên từng cặp. |
| [Thiết kế thực nghiệm](docs/v2/CUSTOM_EXPERIMENTS.md) | Một chỉ tiêu, thiết kế ghép cặp hoặc độc lập, kế hoạch phân tích cố định và worker Python tin cậy. |
| [Thực thi và phục hồi](docs/v2/WORKER_GUIDE.md) | Lượt thử, lỗi, hạn chạy, ngân sách đặt trước và số đo tài nguyên. |
| [Thống kê](asrh/v2/inference.py) | Chênh lệch ứng viên trừ đối chứng, p-value hoán vị, khoảng bootstrap và quyết định ở giai đoạn phát triển. |
| [Tái lập và báo cáo](asrh/v2/demo.py) | Danh mục tái lập, mã băm kết quả thô và báo cáo tạo từ số đo đã kiểm tra. |

## Kỹ năng nghiên cứu

[28 tệp skill](docs/RESEARCH_SKILLS.md) mô tả đầu vào, phạm vi công việc, đầu ra và giới hạn. Codex có thể tái sử dụng các hướng dẫn này từ kho. Chạy `python -m asrh v2 skills list` để xem danh mục và mã băm. Bộ tư vấn v2 ánh xạ bốn giai đoạn sang skill. Thao tác liệt kê không chạy hoặc chứng nhận skill.

| Nhóm | Mục đích | Số skill |
| --- | --- | ---: |
| [Tài liệu](docs/RESEARCH_SKILLS.md#literature) | Tìm và sàng lọc bài báo | 3 |
| [Giả thuyết](docs/RESEARCH_SKILLS.md#hypotheses) | Đề xuất, phản biện, xếp hạng | 5 |
| [Thiết kế](docs/RESEARCH_SKILLS.md#design) | Chọn đối chứng và thử loại bỏ thành phần | 3 |
| [Mô hình hóa](docs/RESEARCH_SKILLS.md#modeling) | Xác định giả định và kiểm tra đơn vị | 4 |
| [Tính toán](docs/RESEARCH_SKILLS.md#computation) | Lập trình và kiểm tra mô phỏng | 3 |
| [Thống kê](docs/RESEARCH_SKILLS.md#statistics) | Ước lượng hiệu ứng và bất định | 2 |
| [Kiểm toán](docs/RESEARCH_SKILLS.md#audit) | Truy vết phát biểu và tái lập | 4 |
| [Phản biện và viết](docs/RESEARCH_SKILLS.md#review-and-writing) | Phản biện, minh họa, sửa bản thảo | 4 |

## Liêm chính nghiên cứu

**Tính toàn vẹn** cho biết nhật ký còn khớp với dữ liệu tham chiếu hay không. **Khả năng tái lập** kiểm tra lần chạy lại cùng mã và môi trường. **Giá trị khoa học** đòi hỏi thiết kế, đối chứng và giả định phù hợp. **Kiểm nghiệm độc lập** cần bằng chứng hoặc cách triển khai riêng và thuộc trách nhiệm của nhóm nghiên cứu.

Giữ cả lượt thất bại và kết quả âm. Chọn đơn vị lặp trước khi ước lượng bất định. Kiểm tra giả định hoán đổi trước khi diễn giải phép kiểm hoán vị. Quỹ đạo ảo riêng lẻ chưa xác nhận hiện tượng vật lý. [Hướng dẫn liêm chính](docs/v2/SCIENTIFIC_INTEGRITY.md)

## Công nghệ

| Lớp | Công nghệ | Vai trò |
| --- | --- | --- |
| Lõi | Python 3.11+, argparse, subprocess | CLI và giám sát worker cục bộ |
| Lưu trữ | SQLite, SHA-256, tệp | Trạng thái, nhật ký và artifact |
| Thống kê | Thư viện chuẩn Python | Lấy mẫu lại và kiểm định hoán vị |
| Dashboard | Máy chủ HTTP Python, HTML | Hiển thị cục bộ chỉ đọc |
| Báo cáo | Markdown, CSV, JSON, ZIP | Kiểm tra và tái lập |
| Tùy chọn | Tectonic, pypdf | Xuất PDF và trích văn bản |
| AI cục bộ tùy chọn | Ollama, ONNX Runtime, tokenizers, NumPy | Vai trò và phân loại cặp câu |
| Dịch vụ ngoài khi bật | Crossref, OpenAlex, Codex CLI xác thực | Metadata hoặc phản biện trực tuyến |
| Kiểm thử | unittest, GitHub Actions | Windows và Linux |

## Ví dụ

| Ví dụ | Phương pháp | Yêu cầu |
| --- | --- | --- |
| [Dao động ảo](examples/v2/oscillator.json) | So RK4 với nghiệm giải tích | Lõi |
| [Phân loại](examples/p21/ml.py) | Tâm lớp gần nhất và lớp phổ biến | Python tin cậy |
| [Nén dữ liệu](examples/p21/compression.py) | So byte gốc với zlib | Python tin cậy |
| [Năng lượng mặt trời](examples/p21/solar.py) | So sản lượng mô phỏng của hai nhóm ngày | Python tin cậy |
| [Lập kế hoạch](docs/v2/RESEARCH_PLANNER.md) | Sàng lọc tiêu đề ngoại tuyến | Lõi |
| [Toàn văn](docs/v2/FULLTEXT_PLANNER.md) | Năm vai trò đọc đoạn trích | Ollama, gói PDF nếu đọc PDF |
| [Sửa bản thảo](docs/v2/REVISION.md) | Đối chiếu đề cương với hai văn bản | Lõi cho văn bản thuần |
| [Phản biện](docs/v2/CHALLENGE.md) | Xếp hạng đề xuất P4.3 | Gói NLI và trọng số cục bộ |
| [Phục hồi](docs/DEMO.md#recovery-benchmark) | Khởi động lại sau ngắt có kiểm soát | Lõi |

<details>
<summary>Chạy thử nghiệm phân loại trên dữ liệu tổng hợp</summary>

Đọc [giao thức](examples/p21/ml.json) và [worker](examples/p21/ml.py) trước. Chỉ chạy mã bạn tin cậy.

```bash
python -m asrh v2 protocol preflight --file examples/p21/ml.json --worker examples/p21/ml.py
python -m asrh v2 experiment run --file examples/p21/ml.json --worker examples/p21/ml.py --trusted-python --project trial-ml
python -m asrh v2 evidence verify --project trial-ml
```

Worker đọc một ca JSON từ stdin và ghi một quan sát JSON ra stdout. Bộ điều phối tính thống kê. Để mở rộng, sao chép [cặp tệp mẫu](examples/p21/README.md), định nghĩa phép đo mới và kiểm tra bằng preflight.

</details>

## Phát triển và kiểm thử

[So sánh các phiên bản phản biện](docs/v2/QUALITY_BENCHMARK.md) trên 216 ca tổng hợp về kỹ thuật, kinh tế định lượng và logistics. Có thể truy lại từng ca tiến bộ, thoái lui và bản sửa kèm nguồn khi ngoại tuyến.

```bash
python -m unittest discover -s tests -v
python -m scripts.verify_v2_local
python -m asrh v2 benchmark run --project recovery-demo
python -m asrh v2 evidence verify --project recovery-demo
```

[Ma trận CI](.github/workflows/check.yml) chạy bộ kiểm thử trên Ubuntu và Windows với Python 3.11 và 3.13. Các phép kiểm bổ sung và benchmark phục hồi chạy riêng. [Kết quả, môi trường và giới hạn](docs/DEMO.md#recovery-benchmark)

## Cấu trúc kho

```text
.agents/skills/   Hướng dẫn nghiên cứu
asrh/
  planning/       Đề xuất, phản biện và xếp hạng
  v2/             Giao thức, hàng đợi, phân tích và báo cáo
  workflows/      Nghiên cứu, tài liệu và mô phỏng
  ledger.py       Kho bằng chứng và nhật ký
configs/          Cấu hình luồng cục bộ
docs/             Hướng dẫn và tài sản nhận diện
examples/         Giao thức, đầu vào và worker
scripts/          Tiện ích và phép kiểm cục bộ
tests/            Kiểm thử đơn vị và tích hợp
AGENTS.md         Quy tắc nghiên cứu và bảo trì
```

## Bảo mật và phạm vi tin cậy

- **Kiểm tra worker trước khi chạy.** Worker có quyền của tài khoản hiện tại. Thư mục tạm, trình thông dịch cách ly và biến môi trường giới hạn vẫn cho phép truy cập tệp hoặc mạng.
- **Xử lý nguồn và phản hồi mô hình như dữ liệu.** Không đưa bí mật vào prompt, giao thức hoặc artifact. Chỉ gửi tài liệu được phép đến nhà cung cấp ngoài.
- **Giữ dashboard cục bộ.** Không công khai điểm truy cập HTTP qua proxy. Kiểm tra gói tái lập trước khi chia sẻ hoặc chạy.
- **Bảo vệ nhật ký.** Lưu riêng mã băm đầu chuỗi đã kiểm để phát hiện việc thay thế toàn bộ sổ. Mã băm không xác thực danh tính người duyệt. [Mô hình bảo mật](docs/v2/SECURITY_MODEL.md)

## Giới hạn

Bộ thực thi hỗ trợ thực nghiệm phát triển có giới hạn. Chưa xác minh cách ly evaluator thực tế. Chưa cưỡng chế trần CPU ở cấp hệ điều hành. Replay cần môi trường tương thích. Các mô hình có thể cùng thiên lệch. Tìm kiếm không ra kết quả chưa chứng minh tính mới. [Giới hạn hiện tại](docs/v2/KNOWN_LIMITATIONS.md)

## Lộ trình

| Trạng thái | Phạm vi |
| --- | --- |
| Đã có | Lập kế hoạch cục bộ, worker tin cậy, kiểm tra phục hồi, kiểm toán ngoại tuyến và tái lập |
| Đang phát triển | Đánh giá bằng chứng đa mô hình, vai trò tư vấn cục bộ và dashboard chỉ đọc còn ít chế độ xem |
| Định hướng | Tăng mức cách ly, xác thực phê duyệt và mở rộng kiểm thử phục hồi. Chưa chốt phạm vi hay thời gian. |

Xem [lộ trình dự án](docs/v2/ROADMAP.md). Phát hiện plugin và [kiểm tra manifest specCAD](docs/v2/SPECCAD_INTEGRATION.md) chưa xác nhận luồng từ CAD đến mô phỏng.

## Tài liệu

[Trung tâm tài liệu](docs/README.md) · [Tra cứu CLI](docs/v2/CLI_REFERENCE.md) · [Thực nghiệm tùy biến](docs/v2/CUSTOM_EXPERIMENTS.md) · [Lệnh campaign và Codex trước đây](docs/CLASSIC.vi.md)

## Đóng góp

Đọc [AGENTS.md](AGENTS.md) và [hướng dẫn phát triển](docs/v2/DEVELOPER_GUIDE.md). Đính kèm ví dụ tổng hợp nhỏ tái hiện vấn đề và các phép kiểm đã chạy. Giữ thông tin đăng nhập, dữ liệu riêng và thư mục nghiên cứu ngoài thay đổi.

## Trích dẫn

Khi báo cáo công trình có dùng ASRH Core, ghi [địa chỉ kho](https://github.com/Namct123/ASRH-Core), commit chính xác, giao thức và môi trường. Trích dẫn riêng các bài báo và bộ dữ liệu gốc.

## Giấy phép

Kho này chưa lựa chọn giấy phép tái sử dụng.
