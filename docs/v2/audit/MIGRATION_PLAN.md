# MIGRATION PLAN

Không chuyển đổi campaign. Dry-run kiểm tra namespace mới và phiên bản. Tạo riêng SQLite v1 cho mỗi project v2, từ chối schema lạ. Rollback bằng cách ngừng worker và dùng CLI cũ tại workspace cũ, giữ nguyên bản v2. Sao lưu cả CAS và SQLite khi đóng hết kết nối.
