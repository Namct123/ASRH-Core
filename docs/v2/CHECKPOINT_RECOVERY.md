# CHECKPOINT RECOVERY

Dùng python -m asrh v2 recovery inspect --project ID. Nếu PAUSED dùng workflow resume. Nếu DEVELOPMENT, sau khi lease cũ hết hạn dùng recovery resume rồi analysis run khi đủ job. FAILED/HOLD yêu cầu kiểm tra, không sửa SQLite. Nếu DEVELOPMENT_REVIEW chỉ cần mở lại dashboard. Demo chủ động lưu giữa đường, worker thường có thể phải chạy lại toàn job.

```mermaid
flowchart LR
 Restart --> Audit --> Lease --> Compatibility --> Resume
 Audit -->|error| Stop
 Compatibility -->|mismatch| Stop
```
