# AGENT SYSTEM

agents advise chỉ đọc stage, trạng thái preflight và số lỗi. Ghi packet và gợi ý, chặn lặp ở cùng stage. Không gọi provider trả phí.

```mermaid
flowchart LR
 Stage --> Skill --> OfflineRule --> Ledger --> Human
```
