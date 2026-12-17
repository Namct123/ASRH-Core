# DESIGN DECISIONS

Tái sử dụng Ledger và transaction SQLite thay vì broker. Tham khảo [AstraCode](https://github.com/nvawntien/astracode) về định danh từng attempt. Ghi event và cập nhật job cùng giao dịch, không gửi message ra ngoài. Không bảo đảm mỗi worker chỉ chạy một lần.
