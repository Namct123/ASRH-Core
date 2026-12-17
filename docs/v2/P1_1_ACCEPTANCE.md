# P1.1 · Tiêu chí thử nghiệm trước triển khai

Dùng duy nhất oscillator tổng hợp đã đăng ký, không mở campaign lịch sử. Giữ nguyên ba seed, mô hình, cách tính và đối chứng. Thử worker chậm hơn lease 3 s với timeout 10 s, tối đa một lần thử lại, ngân sách 50 s. Đối chiếu từng hàng với worker tất định và SHA-256 trong Ledger.

- Lượt dài phải phát heartbeat tự động trước hạn. Worker khác không chiếm được cùng job. Không gia hạn quá deadline.
- Đo CPU user + kernel và bộ nhớ cư trú cực đại của chính tiến trình con từ hệ điều hành. Phân biệt không đo được với số 0. Không thay đổi quy tắc dự trữ ngân sách.
- Ngắt tiến trình điều phối trong khi worker chạy, trong giao dịch lưu kết quả và ngay sau commit. Kiểm tra phục hồi, checkpoint, kết quả muộn, số lần đặt trước và số lần áp dụng. Giữ nguyên kết quả đã commit, không chạy đồng thời cùng job cục bộ, không ghi trùng. Phép tính chưa commit có thể phải thực hiện lại.
- Chạy lại test cũ, thử khôi phục 110/256 phiên tổng hợp, kiểm tra API và gói replay trong thư mục sạch. Không suy rộng sang mất điện hoặc worker phân tán.
