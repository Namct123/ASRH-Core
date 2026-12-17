# P2.1 · Giao thức thử tổng hợp trước khi viết worker

Ba bài toán riêng, không chọn bài theo kết quả. Mỗi bài có một phép kiểm chính. Không kết hợp thành kết luận chung. Các seed dùng để tạo đơn vị độc lập. Không bỏ mẫu, không chỉnh ngưỡng sau khi quan sát. Độ lớn hiệu ứng là trung bình ứng viên trừ đối chứng. Mức 0,05, khoảng percentile hai phía 95% từ 4000 lần bootstrap. Kiểm hoán vị đầy đủ trên các cặp hoặc nhãn nhóm. Cần giả định có thể hoán đổi dưới giả thuyết không. Quyết định PASS nếu bác bỏ theo hướng đăng ký, NEGATIVE_RESULT nếu chênh lệch ngược hướng mong đợi, INCONCLUSIVE nếu còn lại. Không diễn giải kết quả ngược chiều thành bằng chứng có ý nghĩa thống kê nếu phép kiểm không hỗ trợ.

- ML: mỗi seed tạo lại 80 điểm huấn luyện và 50 điểm kiểm riêng. Hai lớp đồng xác suất, Gauss một chiều tâm ±1, độ lệch chuẩn 1. Đo tỷ lệ lỗi phân loại. Đối chứng dự đoán lớp phổ biến, ứng viên chọn tâm lớp huấn luyện gần nhất.
- Compression: mỗi seed tạo một khối 512 byte giả ngẫu nhiên đều. So độ dài gốc và zlib mức 6. Kiểm tra giải nén đúng. Giữ kết quả bất lợi nếu có.
- Solar: mỗi seed sinh một ngày bức xạ đều từ 3 đến 6 kWh/m². So sản lượng 1 m² ở hiệu suất 0,18 và 0,19 trên hai nhóm ngày độc lập. Gán nhóm cố định theo seed trước khi chạy, kiểm hai phía.

8 cặp cho phép 256 phép đổi dấu, 6+6 ngày cho 924 phép đổi nhãn. Cỡ mẫu chọn để kiểm tra thuật toán ngoại tuyến, chưa phục vụ suy luận xác nhận. So khớp SHA-256 hàng thô, thống kê và quyết định khi replay trong thư mục sạch.
