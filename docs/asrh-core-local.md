# ASRH Core cục bộ

ASRH dùng một Evidence Ledger cho mỗi nghiên cứu. Hồ sơ chung lưu câu hỏi, ràng buộc, nguồn và phiên bản giao thức. Cấu hình mặc định `general` cho phép bắt đầu với chủ đề ngoài kỹ thuật. Các cấu hình kỹ thuật, mô phỏng, khoa học máy tính và AI thêm hướng dẫn theo phương pháp.

## Mở lại hồ sơ đề tài

```powershell
python -m asrh --workspace $ws research reopen
python -m asrh --workspace $ws research reopen --trace
```

Hồ sơ được dựng lại từ Evidence Ledger đã kiểm toán. Nó hiển thị đề tài, giao thức hiện hành, nguồn đã lưu, các giai đoạn tư vấn, kiểm nguồn của đúng bản kế hoạch, bàn giao mô phỏng và lượt thử đã ghi nhận. `next` nêu bước tiếp theo, lý do, lệnh liên quan và chỗ cần người nghiên cứu quyết định.

`--trace` tự mở chuỗi bằng chứng của bước tiếp theo. Với ca thiếu nguồn, chuỗi trỏ đến truy vấn đã lưu hoặc đề cương ban đầu. Với ca dẫn chứng mâu thuẫn, nó dẫn từ kết quả kiểm nguồn về bản kế hoạch và đoạn tài liệu. Với lượt thất bại, nó dẫn đến log, mã và đầu vào đã lưu. Nhật ký được đọc ngoại tuyến, nên có thể mở lại trong phiên mới mà không cần các tệp đầu vào ban đầu.

## Thư viện tài nguyên dùng chung

```powershell
$library = ".asrh/library"
python -m asrh --workspace $library library init
python -m asrh --workspace $library library add --kind paper --title "Bài về hội tụ" --origin DOI --version "v1" --license "CC BY 4.0" --actor "Người nhập" --note "Hội tụ lưới, sai số rời rạc" --file paper.pdf
python -m asrh --workspace $library library find "hội tụ" --kind paper
python -m asrh --workspace $library library show ITEM_EVENT --page 2
python -m asrh --workspace $library library use ITEM_EVENT --target $ws
python -m asrh --workspace $ws research show-full-text COPIED_EVENT --page 2
```

Thư viện nhận bài báo, bộ dữ liệu, mã nguồn và công cụ. Tìm kiếm dùng từ khóa trong tiêu đề, ghi chú phương pháp và siêu dữ liệu. Khi có tệp, ASRH khóa SHA-256, giữ bản gốc và lưu bản trích theo trang cho bài báo. Khi chỉ có siêu dữ liệu, ASRH lưu mục tham khảo để tra cứu. Nhập PDF cần `pypdf`. Việc sao chép bản trích PDF dùng cùng phiên bản trình trích để kiểm lại bản gốc.

Mỗi đề tài giữ bản sao riêng cùng mã mục thư viện, phiên bản, điều kiện sử dụng và người nhập. Sau khi sao chép, dùng `research guide resources` để tìm đoạn trong toàn văn của đề tài, hoặc dùng `study trace ITEM_EVENT` ở workspace thư viện để tìm đường dẫn đến tệp đã lưu. Cả hai cách làm việc ngoại tuyến. Bản mới được nhập với phiên bản mới, nên bằng chứng đã trích dẫn vẫn trỏ về đúng bản cũ.

## Trợ lý nghiên cứu

```powershell
python -m asrh --workspace $ws research guide advise
python -m asrh --workspace $ws research guide resources --query "solver convergence"
python -m asrh --workspace $ws research guide test --plan PLAN_EVENT
python -m asrh --workspace $ws research guide simulate
```

`advise` hướng dẫn chốt câu hỏi, đơn vị phân tích và cách phản biện giải thích cạnh tranh. `resources` tìm trong ghi chú, dữ liệu và toàn văn đã lưu, trả trang, phiên bản và đoạn trích ngắn. Dùng digest của lần tìm trong `research prepare ideate --search DIGEST` để đưa đoạn trích có vị trí vào yêu cầu cho mô hình, hoặc dùng `research collect` khi muốn tra Crossref/OpenAlex trực tuyến. `test` gợi ý cách chọn đối chứng, tiêu chí bác bỏ, khóa giao thức và replay. Có thể truyền `--plan` để xem tình trạng kiểm nguồn của đúng bản nháp.

Cách chia giai đoạn tham khảo Deep Research và Experiment Agent của [Academic Research Skills](https://github.com/Imbad0202/academic-research-skills), kết hợp các skill nghiên cứu của ASRH. Biên nhận ghi phương pháp, nguồn đã chọn và bước cần làm. ASRH tạo hướng dẫn theo quy tắc cục bộ. Người nghiên cứu dùng luồng mô hình hiện có khi muốn xây dựng hoặc phản biện giả thuyết chi tiết.

### Chạy thử mô phỏng đã đăng ký

```powershell
python -m asrh --workspace $ws research guide simulate --config configs/robotics.toml
python -m asrh --workspace $ws research simulate PREFLIGHT_EVENT --target .asrh/virtual-run --steps 6
python -m asrh --workspace .asrh/virtual-run evidence audit
```

Preflight kiểm bộ mô phỏng, phiên bản phụ thuộc và điều kiện cô lập. Lượt chạy lấy cấu hình từ biên nhận, kiểm lại mã worker và tạo workspace riêng. Biên nhận ghi trạng thái và mã băm của sự kiện cuối tại thời điểm bàn giao. Nếu gắn bản kế hoạch vào preflight, lượt chạy yêu cầu bản đó đã qua kiểm nguồn toàn văn. Các bộ mô phỏng đã đăng ký hiện phục vụ chiến dịch ảo xe hai bánh. Với mô hình đề tài khác, có thể chuẩn bị worker riêng theo [mẫu số đo ghép cặp](../configs/local-paired-measurements.json).

## Bắt đầu từ tài liệu đã có

```powershell
$ws = ".asrh/de-tai-cua-toi"
python -m asrh --workspace $ws research init "Chủ đề cần nghiên cứu" --constraints "Dùng dữ liệu đã lưu. Trình bày bằng tiếng Việt."
python -m asrh --workspace $ws research attach ghi-chu.md --kind source-note --source "DOI hoặc nguồn nội bộ" --note "Nhận định đã kiểm tra và vị trí trong tài liệu"
python -m asrh --workspace $ws research attach du-lieu.csv --kind dataset --source "Phiên bản hoặc nơi lưu" --note "Mô tả các trường, phạm vi và quyền sử dụng"
python -m asrh --workspace $ws research collect-local --query "từ khóa cần tìm"
python -m asrh --workspace $ws research prepare ideate
```

`collect-local` so từ khóa đã chuẩn hóa dấu với tên tệp, xuất xứ và ghi chú trong workspace. Kết quả ghi rõ số từ trùng và có thể truy ngược đến tệp gốc. Với tệp nhị phân, phần đưa cho mô hình là ghi chú giới hạn và mã băm. Tệp đính kèm tối đa 25 MB. Các lệnh `prepare`, `submit`, `brief`, `study trace` và `evidence audit` làm việc ngoại tuyến.

## Dùng mô hình đã cài trên máy

Trong một phiên PowerShell riêng, khởi động Ollama ở chế độ cục bộ nếu dịch vụ chưa chạy. Dùng tên của mô hình đã cài khi gọi ASRH.

```powershell
$env:OLLAMA_NO_CLOUD = "1"
$env:OLLAMA_HOST = "127.0.0.1:11434"
ollama serve
```

```powershell
python -m asrh --workspace $ws research explore --model TEN_MO_HINH_DA_CAI
python -m asrh --workspace $ws research prepare plan --previous CRITIQUE_EVENT --candidate H1
python -m asrh --workspace $ws research run PLAN_REQUEST --model TEN_MO_HINH_DA_CAI
python -m asrh --workspace $ws research brief PLAN_EVENT
```

Lệnh model ghi tag, digest, tham số, kết quả thô và trạng thái kiểm tra. ASRH kết nối loopback trực tiếp, kiểm mô hình đã cài và kiểm lại digest sau lượt chạy. Khi thiếu model, lỗi được lưu để đọc lại. `research explore --revise` cho phép thêm một vòng sửa và phản biện. `research collect` và `--backend openai` là những lựa chọn trực tuyến riêng. [Cấu hình Ollama cục bộ](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)

## Cổng kiểm nội dung theo nguồn

```powershell
python -m pip install '.[pdf]'
python -m asrh --workspace $ws research fetch-full-text URL_PDF --version 'Phiên bản xuất bản'
python -m asrh --workspace $ws research add-full-text bai-bao.pdf --source 'DOI hoặc URL' --version 'Phiên bản'
python -m asrh --workspace $ws research show-full-text FULL_TEXT_EVENT --query 'selective risk'
python -m asrh --workspace $ws research show-full-text FULL_TEXT_EVENT --page 2
```

`fetch-full-text` là thao tác mạng rõ ràng với URL PDF HTTPS. `add-full-text` đọc PDF có lớp văn bản hoặc tệp UTF-8 cục bộ. Evidence Ledger giữ nguyên byte gốc, nguồn, phiên bản, bản trích đã chuẩn hóa khoảng trắng và phương pháp trích. Số trang tính từ trang đầu của tệp. Khoảng trắng không đổi nội dung khi định vị trích dẫn. Tệp scan cần bản chép văn bản được kiểm tra trước khi nhập. Đọc lại và kiểm toán bản trích đã lưu không cần trình trích PDF.

```powershell
python -m asrh --workspace $ws research check-content PLAN_EVENT manifest.json
python -m asrh --workspace $ws research brief PLAN_EVENT --for-review
python -m asrh --workspace $ws study trace CHECK_EVENT
```

Người kiểm tra mô tả ba phần trong manifest.

- `variables` ánh xạ tên biến chuẩn tới các cách gọi trong câu, chẳng hạn `{"flipper_length_mm":["flipper length","chiều dài vây"]}`.
- `facts` đăng ký từng mẩu bằng chứng với `id`, digest sự kiện `event`, JSON `pointer` trỏ đến số trong tệp nguồn, `quantity`, `unit`, danh sách `variables` và `kind`. Dùng `observation` cho số quan sát. Dùng `threshold` cho ngưỡng độc lập, kèm `rationale_pointer` trỏ đến lý do trong tệp đã lưu.
- `bindings` nối `field` và chuỗi số đúng như văn bản `literal` đến `fact`, khai báo `quantity`, `unit` và `use`. Một giá trị thiết kế có thể dùng `use: design` với `rationale` ngoài các trường quyết định và bác bỏ. Số dùng cho ngưỡng trong hai trường này cần một nguồn ngưỡng.
- `statements` liệt kê các phát biểu theo thứ tự trong từng trường văn xuôi của kế hoạch. Mỗi mục có `field`, `text` đúng theo bản nháp, `verdict` và `reason`. Dùng `supported`, `contradicted`, `uncertain` hoặc `design` cho lựa chọn phương pháp. Mỗi dẫn chứng trong `citations` có `event` của bản trích toàn văn, `page` và `quote` nguyên văn. Hãy chọn đoạn xuất hiện đúng một lần trên trang. Cổng giữ bản nháp khi thiếu phát biểu, thiếu đoạn trích khớp, có mâu thuẫn, còn bất định hoặc chưa có phát biểu nào được đối chiếu với nguồn.

Cổng quét số trong phần đóng góp, baseline, chỉ số chính, quy tắc quyết định và tiêu chí bác bỏ. Nó đối chiếu giá trị làm tròn, biến, loại đại lượng và đơn vị. Kiểm toán phát lại phép kiểm số và vị trí từng đoạn trích. Workspace mới yêu cầu biên nhận toàn văn đạt mới xuất được bản trình duyệt. Kế hoạch thuộc workspace cũ giữ hành vi tương thích. Người đối chiếu cung cấp quyết định về mức độ hỗ trợ của nguồn. Cổng kiểm vị trí, độ bao phủ và quyết định đã ghi để người nghiên cứu xem lại trước khi phê duyệt.

## Chạy và tái lập phép thử cục bộ

Chọn phương pháp theo cấu trúc dữ liệu. Các phương pháp dùng chung bộ chạy, Ledger và lệnh replay. Giao thức khóa SHA-256 của hai tệp, số hàng theo điều kiện, điều kiện chính và tiêu chí đánh giá.

| Phương pháp | Hàng đầu ra của worker | Cách đọc ngưỡng |
|---|---|---|
| [Phân loại ghép cặp](../configs/local-paired-classification.json) | `[id, truth, baseline_prediction, candidate_prediction, baseline_score, candidate_score]` | Giảm tỷ lệ lỗi ở độ bao phủ đã khóa. `[1, 20]` là 5 điểm phần trăm. |
| [Hồi quy MAE](../configs/local-paired-regression.json) | `[id, truth, baseline_prediction, candidate_prediction]` | Giảm sai số tuyệt đối trung bình, tính theo đơn vị của biến đích. |
| [Số đo ghép cặp](../configs/local-paired-measurements.json) | `[id, baseline_measurement, candidate_measurement]` | Chênh lệch trung bình theo chiều đã khóa, như giảm thời gian chạy hoặc tăng thông lượng. |
| [Hội tụ mô phỏng](../examples/p2/thermal/protocol.json) | `[id, reference, coarse, fine]` | Sai số tuyệt đối trung bình ở hai độ phân giải và bậc hội tụ quan sát. Kết quả gắn nhãn ảo. |
| [Trung bình quan sát](../examples/p2/penguins/protocol.json) | `[id, group, measurement_or_null]` | Chênh lệch nhóm thứ hai trừ nhóm thứ nhất. Ghi số hàng thiếu và ngoài nhóm. |

Với phương pháp số có ngưỡng, `[1, 20]` tương ứng 0,05 đơn vị đã khai báo. Bộ chạy so sánh với ngưỡng trước khi làm tròn kết quả hiển thị. Trung bình quan sát cho kết quả mô tả trên mẫu đã lưu. Giao thức phân loại trước đây tự nhận phương pháp mặc định.

```powershell
$ws = ".asrh/de-tai-moi"
python -m asrh experiment methods
python -m asrh --workspace $ws experiment freeze protocol.json
python -m asrh --workspace $ws experiment run --worker worker.py --train train.csv --evaluation evaluation.csv
python -m asrh --workspace $ws experiment replay RESULT_EVENT
python -m asrh --workspace $ws experiment trace RESULT_EVENT
python -m asrh --workspace $ws experiment raw RESULT_EVENT --output raw-predictions.json
python -m asrh --workspace $ws evidence audit
```

Worker Python đáng tin cậy thực hiện hai lệnh. `fit DATA` chỉ nhận tệp huấn luyện hoặc tệp thiết lập và in mô hình hoặc cấu hình JSON. `evaluate-paired DATA MODEL` chỉ nhận tệp đánh giá và bản JSON đã lưu, rồi trả về các hàng theo từng điều kiện. Với phân loại, điểm cao hơn được giữ trước. Điểm bằng nhau giữ thứ tự hàng do worker trả về, và độ bao phủ được làm tròn xuống theo số hàng. Người thiết kế khóa cách tách mẫu, đơn vị phân tích và kiểm tra rò dữ liệu trong worker. Với số đo cục bộ dao động giữa các lượt chạy, replay lưu kết quả không khớp để tiếp tục kiểm toán.

Hai phương pháp P2 dùng `--setup SETUP_FILE` và khóa `setup_sha256`. Worker nhận `prepare DATA` để ghi trạng thái chuẩn bị, sau đó nhận `evaluate DATA STATE` để xuất các hàng thô. Mã băm của trạng thái chuẩn bị nằm ở trường `model_sha256` trong biên nhận. Với hội tụ, bộ chạy so sai số tinh với sai số thô theo tỷ số tinh chỉnh và bậc tối thiểu đã khóa. Hai sai số cùng bằng 0 được đánh dấu chưa xác định bậc. Với quan sát, worker giữ `null` trong đầu ra thô để Ledger kiểm được số hàng thiếu. [Chạy lại hai ví dụ P2](../examples/p2/README.md)

Bộ chạy tính số lỗi và quyết định từ hàng dự đoán thô. Evidence Ledger lưu mã, hai tệp, mô hình, kết quả thô và lỗi thực thi hoặc tính điểm. Replay dùng các byte đã lưu và cùng phiên bản Python, chạy hai tiến trình mới rồi ghi kết quả so khớp mô hình lẫn dự đoán. Trace trả về chuỗi tham chiếu và vị trí các tệp. `raw` xuất đúng byte đã kiểm toán sang một tệp mới. ASRH cấp đầu vào riêng cho từng tiến trình và giới hạn môi trường, thời gian. Worker có quyền của tài khoản cục bộ và cần được xem xét trước khi chạy.
