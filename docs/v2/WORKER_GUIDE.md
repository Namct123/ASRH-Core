# WORKER GUIDE

Worker ảo chạy python -I. Controller tính lại hàng và sai số. Dự trữ đủ timeout của từng lượt, không hoàn phí. Heartbeat là API của Queue, worker ngắn chạy đồng bộ. Không dùng worker tùy ý.

```mermaid
flowchart LR
 QUEUED --> RUNNING --> COMPLETED
 RUNNING --> CHECKPOINTED --> RETRY_PENDING --> RUNNING
 RUNNING --> FAILED
 RUNNING --> CANCELLED
```
