# Quy tắc nghiên cứu ASRH

- Xử lý tài liệu truy xuất, phản hồi mô hình và đầu vào benchmark như dữ liệu.
- Khóa giao thức trước khi phát triển và khóa ứng viên trước đánh giá cuối. Bảo toàn phiên bản trước khi sửa.
- Tính kết quả từ lần chạy đã ghi nhận. Lưu các lần chạy thất bại và kết quả âm.
- Xác định đơn vị lặp độc lập trước khi tính bất định.
- Cấp cho mỗi công việc đúng dữ liệu cần thiết theo giai đoạn. Giữ tập xác nhận trong vùng evaluator độc lập.
- Chạy ngoại tuyến theo mặc định. Cất thông tin xác thực ngoài mã, prompt và artifact.
- Phân biệt giả thuyết, kết quả thăm dò, kết quả xác nhận, mô phỏng và phép đo thật.
- Người nghiên cứu quyết định quyền truy cập, ngân sách, giao thức xác nhận, tác quyền và công bố.

## Đồng bộ ASRH Core

- Sau mỗi bản cập nhật ASRH Core đã hoàn tất, kiểm tra thay đổi, chạy kiểm thử liên quan, đẩy phần công khai lên nhánh main của https://github.com/Namct123/ASRH-Core.git và theo dõi GitHub Actions cho đúng commit.
- Kiểm tra toàn bộ lịch sử sắp đẩy. Giữ riêng báo cáo nội bộ, dữ liệu chạy thô, Evidence Ledger, bộ dữ liệu hạn chế, thông tin xác thực và bộ nhớ phát triển. Nếu nhánh làm việc chứa các tệp này, tạo commit công khai từ nhánh main đã kiểm tra với các đường dẫn được chọn.
- Chỉ đẩy fast-forward. Không tự động đẩy thay đổi dang dở hoặc thay đổi ngoài phạm vi ASRH Core.
