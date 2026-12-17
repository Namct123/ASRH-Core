# CHECKPOINT RECOVERY

Dùng python -m asrh v2 recovery inspect --project ID. Nếu PAUSED dùng workflow resume. Nếu DEVELOPMENT, sau khi lease cũ hết hạn dùng recovery resume rồi analysis run khi đủ job. FAILED/HOLD yêu cầu kiểm tra, không sửa SQLite. Nếu DEVELOPMENT_REVIEW chỉ cần mở lại dashboard. Demo chủ động lưu giữa đường, worker thường có thể phải chạy lại toàn job.

```mermaid
flowchart LR
 Restart --> Audit --> Lease --> Compatibility --> Resume
 Audit -->|error| Stop
 Compatibility -->|mismatch| Stop
```

## Khi tiến trình bị ngắt

Chạy `python -m asrh v2 recovery resume --project ID` với đúng workspace. Lệnh kiểm tra Ledger, hoàn tất RESULT_READY đã ghi và chờ lease đang chạy trong khoảng tối đa một timeout giao thức cộng một giây khi không có việc khả dụng. Nếu worker cũ vẫn giữ khóa, job chưa được cấp lại. Kiểm tra jobs list trước khi tiếp tục. Lệnh không tự bỏ qua HOLD, FAILED hoặc PAUSED.

Hồ sơ đã khóa bằng bản mã khác vẫn đọc được bằng evidence verify. Cần đúng checkout và môi trường đã khóa để tiếp tục thực nghiệm cũ. Không sửa dấu môi trường để vượt cổng.
