# EVIDENCE LEDGER

Mỗi CAS object dùng SHA-256. Chuỗi journal khóa thứ tự, parents chỉ trỏ bản ghi trước. evidence verify kiểm chuỗi, file, liên kết và đối chiếu queue. project export xuất event, không chép CAS. Lưu journal_head riêng để đối chiếu khi cần.

```mermaid
flowchart LR
 Protocol --> Reservation --> Raw --> Metrics --> Claim --> Decision --> Report
```
