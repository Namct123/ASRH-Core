# WORKFLOW ENGINE

Workflow nhập giao thức đã có câu hỏi và giả thuyết. Chờ duyệt sau phân tích. Các trạng thái sau review chỉ có trong thiết kế. Archive hủy job chưa xong.

```mermaid
flowchart LR
 Import --> PREFLIGHT --> PROTOCOL_LOCKED --> DEVELOPMENT --> DEVELOPMENT_REVIEW
 Import --> HOLD
 DEVELOPMENT --> FAILED
 DEVELOPMENT --> PAUSED --> DEVELOPMENT
```
