# Dashboard

Dùng python -m asrh v2 dashboard --project ID rồi mở http://127.0.0.1:8766. Trang chỉ đọc cập nhật mỗi 10 giây. Mỗi dự án khác dùng --project và --port riêng.

CLI budget status, API /api/status và giao diện cùng đọc snapshot. measured_cpu tính bằng giây cho các lượt có số đo, kể cả lượt lỗi. peak_rss_bytes là đỉnh lớn nhất của một worker, hiển thị theo MiB. So sánh measured_attempts với reserved_attempts để biết số lượt thiếu dữ liệu. cpu_reserved là tổng dự trữ dùng cho kiểm soát ngân sách. last_heartbeat là mốc gần nhất trong dự án. Dùng jobs list để xem từng trạng thái và hạn thuê. Nhật ký usage chứa số đo sau khi tiến trình kết thúc. Mở project export để đối chiếu bằng attempt.
