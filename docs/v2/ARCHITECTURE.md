# ARCHITECTURE

Một tiến trình CLI điều phối các worker tin cậy. Dashboard dùng cùng hàm snapshot. Tách mỗi dự án trên ổ cục bộ.

```mermaid
flowchart LR
 CLI --> Policy --> Queue --> SQLite
 Queue --> RK4 --> CAS
 Dashboard --> Snapshot --> SQLite
```
