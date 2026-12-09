# Hai ca nghiệm thu P2

Mô phỏng thư giãn nhiệt một nút dùng kịch bản tổng hợp, nghiệm giải tích và hai số bước Euler. Ba kịch bản được khóa trước khi viết worker. Hai độ phân giải chỉ cung cấp phép kiểm sai số số học trên các kịch bản đã định.

Ca quan sát lấy đúng bản CSV Palmer Penguins 0.1.0 có SHA-256 trong giao thức. Phép tính mô tả chênh lệch chiều dài vây trung bình Gentoo trừ Adelie, giữ toàn bộ hàng trong đầu ra thô. [Nguồn dữ liệu Palmer Penguins](https://allisonhorst.github.io/palmerpenguins/)

Từ gốc repo, chọn một thư mục ví dụ và đường dẫn đến dữ liệu đánh giá đã khóa. Với ca nhiệt, dùng `examples/p2/thermal/scenarios.json`. Với ca quan sát, trỏ tới bản CSV nguyên byte.

```powershell
$example = "examples/p2/thermal"
$evaluation = "$example/scenarios.json"
$ws = ".asrh/thermal-new"
python -m asrh --workspace $ws experiment freeze "$example/protocol.json"
$result = python -m asrh --workspace $ws experiment run --worker "$example/worker.py" --setup "$example/setup.json" --evaluation $evaluation | ConvertFrom-Json
python -m asrh --workspace $ws experiment replay $result.event
python -m asrh --workspace $ws experiment trace $result.event
python -m asrh --workspace $ws experiment raw $result.event --output original-raw.json
python -m asrh --workspace $ws evidence audit
```
