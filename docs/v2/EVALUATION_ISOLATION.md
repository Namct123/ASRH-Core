# EVALUATION ISOLATION

LIVE_ISOLATION_UNVERIFIED. Ticket fixture ràng buộc tám trường, kiểm hạn và chống dùng lại. Không sinh phiếu thật.

```mermaid
flowchart LR
 Candidate --> Binding --> Human
 Human -->|fixture| Check --> Receipt
 Human -->|live| DENY
```
