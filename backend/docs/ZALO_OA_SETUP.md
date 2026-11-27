# Thiết lập gửi báo cáo Zalo OA

MediGuard gửi báo cáo văn bản tới hộp chat Zalo thông qua **Official Account (OA)**. Mini App là giao diện xem dữ liệu; cấu hình Mini App ID không tự bật chức năng gửi tin OA.

## Chuẩn bị trên Zalo

1. Tạo hoặc dùng OA hợp lệ và ứng dụng Zalo Developer đã được OA cấp quyền gửi tin qua OpenAPI.
2. Lấy **OA ID**, **App ID** và **OA access token** qua luồng ủy quyền của Zalo. Không dùng Mini App access token thay cho OA access token.
3. Người nhận cần quan tâm hoặc tương tác với OA theo điều kiện của loại tin. Lấy `user_id` thuộc OA qua API danh sách/chi tiết người dùng hoặc sự kiện tương tác. Không dùng số điện thoại, OA ID hay ID nội bộ MediGuard làm UID người nhận.
4. Xác minh người nhận là caregiver được phép nhận dữ liệu của đúng hồ sơ người cao tuổi trước khi ánh xạ UID.

Tham khảo [ủy quyền OA](https://stc-developers.zdn.vn/docs/v2/official-account/bat-dau/xac-thuc-va-uy-quyen-cho-ung-dung-new) và [API gửi tin tư vấn](https://stc-developers.zdn.vn/docs/v2/official-account/tin-nhan/tin-tu-van/gui-tin-tu-van-trich-dan). Quyền gửi, hạn mức và loại tin được Zalo quyết định theo OA và tương tác thực tế.

## Nhập cấu hình trên máy chủ

Trong `.env` **ở thư mục gốc dự án**, nhập các giá trị thật (không gửi token qua chat):

```dotenv
ZALO_OA_ID=<OA ID>
ZALO_APP_ID=<App ID của ứng dụng đã được OA ủy quyền>
ZALO_ACCESS_TOKEN=<OA access token>
ZALO_RECIPIENT_IDS={"<elder_id>":"<caregiver_oa_user_id>"}
```

`elder_id` là ID hồ sơ người cao tuổi trong MediGuard. Mỗi cặp ID → UID phải được đối chiếu với caregiver thực tế. Không dùng chung UID cho nhiều hồ sơ nếu chưa xác nhận người đó được phép xem từng hồ sơ. Khởi động lại backend sau khi lưu `.env`; token hiện được đọc lúc tiến trình khởi động.

Truy cập `GET /api/zalo/config`: `missing` phải rỗng và `status` là `configured`. Đây **chỉ là kiểm tra cấu hình**, chưa chứng minh kết nối hoặc khả năng gửi. Không nhấn “Gửi thử” khi chưa có người nhận đồng ý nhận tin thử. Khi kiểm tra có chủ đích, `SENT` chỉ có nghĩa Zalo trả thành công kèm `message_id`; không chứng minh đã nhận hay đọc. Nếu trạng thái `UNKNOWN`, kiểm tra ở Zalo trước khi thử lại để tránh gửi trùng.

OA access token theo tài liệu Zalo có thời hạn khoảng **25 giờ**; mã hiện tại dùng token tĩnh trong `.env` và **chưa tự gia hạn**. Cần thay token và khởi động lại backend trước khi hết hạn, hoặc triển khai cơ chế refresh token có lưu trữ an toàn trước khi dùng liên tục. Việc cấu hình OA không sửa lỗi readiness của bộ nhắc thuốc: các hồ sơ có lịch thuốc vẫn cần múi giờ được xác minh và backend cần khởi động lại để scheduler hoạt động.
