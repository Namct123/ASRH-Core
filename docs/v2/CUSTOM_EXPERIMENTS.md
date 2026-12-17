# P2.1 · Thực nghiệm Python cục bộ

Dùng Python 3.11+ từ gốc repo. [Ba ví dụ đã đăng ký](../../examples/p21/README.md) dùng dữ liệu tổng hợp. Chỉ chạy mã đã đọc và tin cậy. Worker có quyền của tài khoản hiện tại. Cờ -I -S, thư mục tạm và danh sách biến môi trường giới hạn không cách ly quyền tệp, tiến trình hoặc mạng. Không chạy mã tải về chưa kiểm tra. Không cung cấp secret hoặc dữ liệu niêm phong.

## Chạy ngay

```powershell
$name = 'ml'
$base = "examples/p21/$name"
python -m asrh v2 protocol preflight --file "$base.json" --worker "$base.py"
python -m asrh v2 experiment run --file "$base.json" --worker "$base.py" --trusted-python --project "trial-$name"
python -m asrh v2 evidence verify --project "trial-$name"
python -m asrh v2 dashboard --project "trial-$name"
```

Thay ml bằng compression hoặc solar. Dùng ID dự án mới mỗi lần tạo. Lệnh experiment run ghi giao thức, mã, dữ liệu đầu vào và dấu môi trường, khóa trước khi chạy, tính thống kê, đóng gói, chạy lại trong thư mục sạch, kiểm mã băm và xuất báo cáo. Replay dùng cùng mã và môi trường. PDF cần Tectonic có cache và Times New Roman. Dữ liệu cùng gói ZIP nằm tại .asrh/v2/projects-v2/ID. Gói có thể chứa dữ liệu riêng. Chỉ giải nén gói tin cậy rồi chạy python replay.py --trusted-python trong thư mục đã giải nén.

## Tạo đề tài riêng

Sao chép cặp [ml.json](../../examples/p21/ml.json) và [ml.py](../../examples/p21/ml.py) cho thiết kế ghép cặp hoặc [solar.json](../../examples/p21/solar.json) và [solar.py](../../examples/p21/solar.py) cho hai nhóm độc lập. Đặt synthetic thành false nếu dùng dữ liệu phát triển cục bộ có quyền sử dụng. Giai đoạn duy nhất là development. Đăng ký trước khi xem kết quả.

- Mỗi giao thức schema 2 có một biến chính trong metrics, hai phương pháp baseline và candidate, câu hỏi, giả thuyết, ngân sách và kế hoạch phân tích. Tên biến bắt đầu bằng chữ ASCII, đơn vị ví dụ fraction, byte, kWh. Giá trị domain phân loại dự án, không thay đổi phép tính.
- Mỗi case là một đơn vị lặp độc lập. Khai báo id và seed duy nhất, input là đối tượng JSON tùy chọn nội dung. Mô tả đơn vị ở analysis.replication. Không tách timestep hay điểm trong cùng một lần huấn luyện thành các đơn vị lặp. Với independent thêm arm bằng baseline hoặc candidate.
- Worker là một tệp Python tối đa 1 MiB dùng thư viện chuẩn, đọc đúng một case JSON từ stdin. Ghi một đối tượng JSON lên stdout tối đa 4 MiB. Không in log lên stdout. Trả id, metric, unit và hai số baseline, candidate nếu paired hoặc đúng một số với tên nhánh đã nhận nếu independent. Có thể thêm raw chứa chi tiết. Không trả quyết định hay p-value. Thiếu mẫu, trùng khóa, số không hữu hạn, sai đơn vị hoặc sai id đều chặn phân tích. Hệ thống kiểm cấu trúc và tính lại thống kê. Người nghiên cứu kiểm ý nghĩa của phép đo do worker tạo.
- Bản mã đã lưu trong Ledger được dùng cho mọi lượt. protocol preflight kiểm thiết kế và kiểm cú pháp khi kèm --worker. Chỉ khai báo tệp ở project create không tự chạy mã. Phải cho phép lại qua --trusted-python ở lệnh thực thi hoặc phục hồi. Giữ nguyên checkout và phiên bản Python khi tái lập.

## Kế hoạch thống kê

Hiệu ứng là trung bình ứng viên trừ đối chứng. Thống kê gồm n, trung bình, độ lệch chuẩn mẫu, chênh lệch và khoảng bootstrap percentile hai phía với nội suy tuyến tính. Lấy lại từng cặp hoặc trong từng nhóm riêng. Dùng seed đăng ký cho hoán vị và seed + 1 cho bootstrap. Mỗi nhánh cần ít nhất hai đơn vị, tối đa 256 case. Không bù dữ liệu thiếu.

Dưới giả thuyết không có thể hoán đổi nhãn, kiểm paired đổi dấu từng chênh lệch và independent hoán vị nhãn giữ nguyên cỡ nhóm. Người nghiên cứu cần kiểm tính độc lập và giả định hoán đổi được. alternative nhận less, greater, two-sided. Hai phía so trị tuyệt đối. Tính cả các trường hợp bằng quan sát. permutations bằng exact cho tối đa 16 cặp hoặc 18 đơn vị độc lập. Để dùng Monte Carlo, đặt số nguyên từ 1000 đến 20000. p bằng (số lần cực đoan + 1) / (số lần lấy mẫu + 1). bootstrap cũng nhận 1000 đến 20000.

PASS khi p không vượt alpha. NEGATIVE_RESULT ghi nhận hiệu ứng ngược hướng đăng ký một phía, không suy ra ý nghĩa thống kê theo chiều ngược. INCONCLUSIVE khi chưa đủ bằng chứng còn lại. Khoảng bootstrap không phải quy tắc quyết định. Không chọn lại giả thuyết sau khi chạy. Chưa có hiệu chỉnh đa kiểm định hay bootstrap cụm. Giao thức riêng không tạo thành một kiểm định gộp.

## Chạy từng bước và truy vết

```powershell
$p = 'manual-ml'
python -m asrh v2 project create --project $p --file examples/p21/ml.json --worker examples/p21/ml.py
python -m asrh v2 protocol lock --project $p
python -m asrh v2 workflow start --project $p
python -m asrh v2 worker start --project $p --trusted-python
$d = python -m asrh v2 analysis run --project $p | ConvertFrom-Json
python -m asrh v2 evidence trace --project $p --event $d.digest
python -m asrh v2 report build --project $p
python -m asrh v2 reproduction export --project $p
```

Sau gián đoạn dùng recovery resume --project ID --trusted-python. Trace đi từ decision qua claim, metrics, result, result_ready tới worker_output, reservation và project. artifacts.stdout trỏ byte stdout và artifacts.raw trỏ JSON chuẩn hóa. Tra hash tại objects/XX/HASH với XX là hai ký tự đầu. evidence verify đối chiếu đầu ra với case, mã worker, thống kê và quyết định mà không chạy lại Python của người dùng.

Để đối chiếu ba ví dụ bằng SciPy tùy chọn, chạy lần lượt với mã dự án p21ml, p21compression, p21solar rồi dùng python -m scripts.check_p21_scipy. Chỉ dùng cho ba ví dụ này vì quy ước p hai phía của các phần mềm có thể khác nhau.
