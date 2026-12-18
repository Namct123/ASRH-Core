# P4.4 · Hội đồng kiểm chứng và xếp hạng ngách

Lệnh `plan challenge` chỉ hỗ trợ người nghiên cứu chọn việc cần xem xét. Không duyệt, xuất hoặc chạy giao thức. Đầu vào là 1–12 [phiếu P4.3](REVISION.md) đã lưu trên máy. Có thể bổ sung tối đa bốn toàn văn dùng chung bằng `--full-text`. Chỉ dùng tài liệu được phép xử lý. Lệnh không truy cập mạng.

## Chuẩn bị mô hình

Cài phụ thuộc tùy chọn bằng `python -m pip install ".[nli]"`. Chuẩn bị trước 2–4 thư mục checkpoint đáng tin cậy. Mỗi thư mục cần config.json có model_type, max_position_embeddings và id2label gồm entailment, contradiction, neutral, tokenizer.json tương thích và model_quantized.onnx đặt ở gốc. Dùng mô hình ONNX tự chứa cho phân loại cặp văn bản với ba logits, đầu vào int64. Không chạy mã Python từ kho mô hình. Kiểm tra giấy phép, nguồn và mã băm trước khi dùng.

Hai checkpoint tiếng Anh đã thử là [MobileBERT](https://huggingface.co/Xenova/mobilebert-uncased-mnli/tree/8b0ea66ab7b190bba77418ba03b67d69cfc9a1ee) và [DeBERTa](https://huggingface.co/Xenova/nli-deberta-v3-xsmall/tree/2a4f614a701367a02d51389039afc998faeda637). Chép tệp từ onnx/model_quantized.onnx của từng kho vào gốc thư mục tương ứng. Không đưa trọng số vào Git.

~~~powershell
python -m asrh plan challenge --project panel-01 --candidate audit-01 --candidate audit-02 --nli models/mobilebert --nli models/deberta --rounds 3
python -m asrh plan verify --project panel-01
python -m asrh plan trace --project panel-01
~~~

Mỗi mô hình chỉ nhận câu nguồn và phát biểu. Các bộ trọng số phải khác mã băm và khác model_type. Các mô hình vẫn có thể dùng chung dữ liệu huấn luyện hoặc mắc cùng lỗi. Chưa hiệu chuẩn cho tiếng Việt. Hệ thống lưu từng vector điểm, thứ tự nhãn, phiên bản runtime, băm trọng số và tokenizer. Điểm softmax chưa được hiệu chuẩn thành xác suất đúng.

## Phản chứng và vòng sửa

1. Đọc bản ghi P4.3 từ Evidence Ledger, lưu phiếu tham chiếu và bản sao nguồn trong sổ mới. Quét tất cả các trang có lớp chữ trong phạm vi đầu vào từng hồ sơ và các tài liệu bổ sung. Xử lý cả phát biểu ban đầu và giả thuyết dự thảo.
2. Chọn tối đa bốn câu theo mức trùng từ, dấu hiệu phủ định, sai số và vị trí khác với trích dẫn. Đây là tìm kiếm có giới hạn. Không có kết quả không chứng minh giả thuyết đúng. Mọi cặp đều được ghi lại. Một cặp chỉ được suy luận một lần mỗi hồ sơ và được dùng lại khi kiểm tra bản sửa.
3. Đòi hỏi tất cả mô hình chọn cùng nhãn và mỗi điểm đạt ít nhất 0,80. Giữ riêng bất đồng, điểm thấp, lỗi và câu không đủ liên quan. Ngoài trường hợp trùng nguyên văn hay sai số/phủ định trên cùng khung câu, cần ít nhất hai từ chung và 60% từ khóa phát biểu để sử dụng tín hiệu. Bộ lọc này có thể bỏ sót cách diễn đạt khác nhau.
4. Mỗi vòng chỉ đổi một phát biểu. Xét bản sửa đã kiểm chữ từ P4.3 hoặc đề nghị thay bằng nguyên văn một phản chứng duy nhất khi không có tín hiệu ủng hộ cạnh tranh. Luôn để người nghiên cứu kiểm tra thay đổi ý nghĩa. Giữ lại phiên bản lỗi. Dừng khi ổn định, lặp, lỗi mô hình, bản sửa thiếu hỗ trợ hoặc đạt 1–5 vòng. Trạng thái ổn định vẫn có thể còn câu chưa giải quyết.

## Xếp hạng và kiểm toán

Xem review.md, review.json và ranking.json trong `.asrh/v2/plans-v1/<project>/`. Xét lần lượt tình trạng cảnh báo, đủ mô hình, không có tín hiệu phản chứng còn mở, chưa bị gắn cờ trùng, tỷ lệ và số câu riêng biệt có tín hiệu hỗ trợ. Một phát biểu trùng lặp có bất đồng sẽ không được cộng điểm. Số câu có thể thiên về hồ sơ dài. Đối chiếu từng cặp trong comparisons để thấy tiêu chí phân thứ tự. Các hồ sơ bằng nhau giữ đồng hạng.

Thêm `--priorities priorities.json` để dùng điểm do người nghiên cứu cung cấp cho tất cả ứng viên. Dùng số nguyên 1–5. Ưu tiên giá trị cao, khả thi cao và chi phí thấp sau các tiêu chí bằng chứng. Không tự suy diễn kinh phí, tác động hoặc tính mới.

~~~json
{
  "audit-01": {"value": 4, "feasibility": 3, "cost": 2},
  "audit-02": {"value": 4, "feasibility": 4, "cost": 3}
}
~~~

Lệnh verify tái dựng việc chọn câu, phân loại đồng thuận, lịch sử sửa và bảng xếp hạng từ phiếu đã lưu. Không cần trọng số hay thư viện NLI khi kiểm toán. Muốn chạy lại suy luận, tạo mã dự án khác. Xếp hạng không thay đổi quyết định hay gỡ HOLD ở hồ sơ gốc.
