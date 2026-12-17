# USER GUIDE

Đặt $p='new1'. Mỗi lệnh bên dưới theo sau python -m asrh v2 và thêm --project $p. Dùng cùng --workspace nếu đổi thư mục. Đầu vào mẫu examples/v2/oscillator.json.

1. protocol preflight --file PATH rồi project create --file PATH.
2. protocol lock rồi workflow start. Khóa chỉ cho phép synthetic.
3. worker start --limit 3, jobs list, analysis run.
4. evidence trace --event DIGEST với digest do analysis run trả về. Đọc artifacts.raw trong event result ở objects/XX/HASH, XX là hai ký tự đầu.
5. report build và reproduction export. Giải nén ZIP tin cậy vào thư mục mới rồi chạy python replay.py tại đó. Đọc matched và so hash. Lệnh demo đã xuất ZIP.
