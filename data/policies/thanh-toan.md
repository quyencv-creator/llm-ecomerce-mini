# Chính sách và quy trình thanh toán

## Phương thức thanh toán

Sàn chấp nhận: thanh toán khi nhận hàng (COD), thẻ quốc tế (Visa/Mastercard/JCB), chuyển khoản ngân hàng, ví điện tử.
COD áp dụng cho đơn dưới 10.000.000đ.

## Trạng thái thanh toán

| Trạng thái | Ý nghĩa |
|---|---|
| pending | Chưa thu tiền (COD chưa giao, hoặc chờ khách chuyển khoản) |
| succeeded | Cổng thanh toán đã xác nhận thu tiền |
| failed | Giao dịch bị từ chối hoặc hết hạn |
| refunded | Đã hoàn tiền một phần hoặc toàn bộ |

Nguồn dữ liệu chính xác là **cổng thanh toán**; dữ liệu trong hệ thống đơn hàng chỉ là bản sao và có thể trễ vài phút.

## Khách báo đã chuyển khoản nhưng đơn vẫn "pending"

1. Tra trạng thái trên cổng thanh toán bằng mã đơn.
2. Nếu cổng báo "succeeded": hệ thống đơn sẽ tự đồng bộ trong 15 phút; báo khách chờ.
3. Nếu cổng vẫn "pending" sau 2 giờ: yêu cầu khách gửi ảnh biên lai, chuyển ticket cho Finance.
4. Không xác nhận "đã nhận tiền" với khách khi cổng chưa báo "succeeded".

## Giao dịch bị trừ tiền hai lần

Chuyển ngay cho Finance kèm mã đơn và mã giao dịch cổng thanh toán. Finance hoàn khoản trùng trong 3 ngày làm việc.
