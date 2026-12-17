# Worker cục bộ P1.1

Mỗi lần chạy qua Queue.run_one khởi tạo một tiến trình Python tin cậy ở chế độ -I. Bộ điều phối gia hạn lease 3 giây khi khởi động và khoảng mỗi giây trong lúc chờ tiến trình. Mỗi lần gia hạn đều kiểm tra owner, attempt, biên nhận, giai đoạn, hạn thuê và deadline gốc. Nếu không còn quyền, bộ điều phối dừng tiến trình. Worker tùy chỉnh dùng API claim trực tiếp vẫn phải gọi heartbeat.

Mỗi job có tệp execution-ID.sqlite3 riêng trên ổ cục bộ. Worker kiểm tra mã attempt và giữ khóa ghi SQLite trong khi tính. Nếu bộ điều phối bị tắt, ứng viên phục hồi phải đợi worker cũ nhả khóa trước khi cấp lượt mới. Không xóa các tệp khóa khi còn tiến trình. Không dùng thư mục đồng bộ mạng hoặc chia sẻ nhiều máy.

Sau kiểm tra giá trị đầu ra và quyền ghi, giao dịch thứ nhất chốt artifact, biên nhận result_ready và số đo tài nguyên. Giao dịch tiếp theo ghi kết quả cuối đúng một lần. Nếu bị ngắt giữa hai bước, lệnh phục hồi hoàn tất từ biên nhận đã chốt. Nếu gián đoạn trước bước một, phép tính có thể phải chạy lại theo ngân sách. Không có bảo đảm thực thi đúng một lần với tác dụng phụ ngoài Ledger.

```mermaid
flowchart LR
 QUEUED --> RUNNING --> RESULT_READY --> COMPLETED
 RUNNING --> CHECKPOINTED --> RETRY_PENDING --> RUNNING
 RUNNING --> FAILED
 RUNNING --> CANCELLED
```

Trên Windows, bộ điều phối đọc GetProcessTimes và K32GetProcessMemoryInfo. Trên Linux, wait4 trả về rusage riêng của tiến trình. CPU là tổng thời gian user và kernel. RAM là bộ nhớ cư trú cực đại của từng worker. Không cộng tiến trình cháu, bộ điều phối hay bộ nhớ của hệ thống. Những lượt không đo được không được thay bằng 0. Đặt trước toàn bộ timeout mỗi lần thử và không hoàn lại, kể cả khi lỗi. Đây chưa phải giới hạn CPU cưỡng chế.
