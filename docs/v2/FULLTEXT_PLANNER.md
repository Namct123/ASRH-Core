# P4.2 · Phản biện chủ đề tự do trên máy

Chuẩn bị 2–4 tệp PDF có lớp chữ, TXT hoặc Markdown UTF-8 mà bạn có quyền xử lý. Mỗi tệp tối đa 25 MB. TXT và Markdown dùng ký tự form feed để tách trang. Cài phần phụ thuộc PDF bằng `python -m pip install ".[pdf]"` nếu cần. Chuẩn bị trước máy chủ Ollama trên 127.0.0.1 cổng 11434 và mô hình cục bộ. Thay tên mô hình và đường dẫn bên dưới theo máy.

~~~powershell
python -m asrh plan explore --project codec-01 --topic "How can a neural audio codec preserve speech quality under packet loss at fixed low bitrate?" --model qwen2.5-coder:7b --full-text first.pdf --full-text second.pdf
python -m asrh plan show --project codec-01
python -m asrh plan verify --project codec-01
python -m asrh plan trace --project codec-01
~~~

Không cần profile. Lệnh explore không tải mô hình, không gửi tài liệu ra dịch vụ bên ngoài và không tra cứu trực tuyến. Có thể tìm bài bằng [luồng P4.1](RESEARCH_PLANNER.md) trước khi nhập bản toàn văn hợp lệ. Đặt tên tệp theo DOI hoặc mã bài để dễ đối chiếu. Mỗi lần sửa dùng mã dự án mới.

## Năm vai trò

1. Phân tích câu hỏi và từ khóa tiếng Anh từ nguyên văn chủ đề.
2. Đối chiếu trích đoạn, chỉ ra một câu hỏi còn bỏ ngỏ và đề xuất truy vấn tiếp theo.
3. Từ câu hỏi và ngách, đề xuất hai phương án, dự đoán, giải thích cạnh tranh và điều kiện bác bỏ.
4. Đọc lại chủ đề, trích đoạn và đề xuất để tìm công trình trùng hoặc phản ví dụ.
5. Chỉ nhận đề xuất để kiểm tra yếu tố gây nhiễu, đối chứng và lỗi lặp.

Các lượt gọi riêng dùng cùng một mô hình, không có công cụ thực thi. Mô hình nhỏ có thể dịch sai thuật ngữ hoặc bỏ sót điều kiện. Kiểm tra câu hỏi đã diễn giải với nguyên văn. Các vai trò không phải năm chuyên gia độc lập.

## Kiểm tra trước khi duyệt

Xem `.asrh/v2/plans-v1/<project>/review.md` và `review.json`. Hệ thống quét các cửa sổ tối đa 360 ký tự trên mọi trang, yêu cầu trùng ít nhất hai từ khóa và chọn tối đa ba trang mỗi nguồn theo số từ khớp. D2P5 là nguồn thứ hai, trang PDF thứ năm. Khoảng ký tự tính từ 0, không gồm điểm cuối, trong văn bản đã chuẩn hóa khoảng trắng. Phần chữ trong hình và bảng có thể thiếu hoặc sai thứ tự. Một đoạn đúng vị trí vẫn có thể bị diễn giải sai. Cần đối chiếu toàn văn, kiểm tra truy vấn bổ sung và tính mới. Không dùng phiếu như kết luận khoa học.

Evidence Ledger giữ byte nguồn, trang trích xuất, yêu cầu và phản hồi từng vai trò cùng thông tin mô hình. Lệnh verify kiểm tra băm, dựng lại lựa chọn đoạn và phiếu từ văn bản cùng phản hồi đã lưu, không chạy lại bộ đọc PDF hoặc mô hình. Lệnh trace hiển thị mã đối tượng trong sổ. Bảo vệ cả thư mục như tài liệu gốc.

HOLD (mã thoát 2) yêu cầu xem lại nguồn, đầu ra mô hình, phản biện hoặc thiết kế. PENDING_HUMAN_REVIEW chỉ cho phép xem xét một dự thảo P2.1 thăm dò trên dữ liệu tổng hợp. Tám cặp, kiểm định hoán vị hai phía và ngân sách mặc định 80 giây CPU chỉ dùng để thử luồng. Người nghiên cứu cần kiểm tra đơn vị độc lập, tính hoán đổi, công suất, tiêu chí bác bỏ và worker. Dùng [cổng duyệt P4.1](RESEARCH_PLANNER.md) trước khi xuất giao thức. Không có worker hay thí nghiệm nào tự chạy.

## Chấm lại khi quy tắc thiết kế thay đổi

Dùng `python -m asrh plan reassess --from-project codec-01 --project codec-02` để kiểm tra lại phản hồi của phiên bản prompt 4. Lệnh kiểm toán hồ sơ gốc và sao chép nguồn cùng biên nhận sang sổ mới. Mã phiếu cũ được giữ làm tham chiếu. Không chuyển quyết định duyệt, không gọi mô hình. Khoảng trắng trong tên chỉ số được đổi thành dấu gạch dưới. Nếu ngách là câu trần thuật, giao thức lấy câu hỏi của vai trò phân tích.
