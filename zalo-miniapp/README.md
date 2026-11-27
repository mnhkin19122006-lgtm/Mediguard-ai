# MediGuard Zalo Mini App

Ứng dụng Mini App riêng cho người chăm sóc: đăng nhập bằng tài khoản MediGuard, chọn người cao tuổi đã được liên kết, xem lịch thuốc và trạng thái báo cáo Zalo OA. Màn hình chỉ đọc; việc xem tin `SENT` không chứng minh người nhận đã nhận hoặc đọc tin.

## Chạy và kiểm thử

1. `npm install`
2. `npm test`
3. `npm run build`
4. Dùng `npm run start` để xem trong môi trường phát triển của Zalo.

Sao chép `.env.example` thành `.env.local` trong thư mục này và đặt `VITE_MEDIGUARD_API_BASE_URL` thành URL HTTPS công khai của backend khi chuẩn bị phát hành. Không đưa token OA, JWT secret hoặc mật khẩu vào biến `VITE_`. Backend phải cho phép origin của Mini App qua `ALLOWED_ORIGINS` và có chứng chỉ HTTPS hợp lệ. Khi xem thử trên máy phát triển mà chưa đặt URL công khai, Vite chuyển tiếp `/api` từ cổng ứng dụng Mini App sang `127.0.0.1:8000`; không cần sửa `.env` của backend. Zalo trên điện thoại không truy cập được localhost của máy tính.

## Đưa vào Zalo

Tạo Mini App ID trong tài khoản Zalo Developer, cấu hình ID theo hướng dẫn của Zalo Mini App CLI, chạy `zmp login` rồi `npm run deploy`. Chỉ thực hiện khi có tài khoản và quyền phát hành. Chưa có App ID trong repository; chưa triển khai lên Zalo.

Ứng dụng hiện dùng xác thực MediGuard, không dùng Zalo SSO. Việc liên kết Zalo UID với tài khoản caregiver cần quy trình xác minh riêng trước khi có thể bỏ bước đăng nhập. Zalo OA gửi tin là hệ thống riêng; cấu hình OA hiện tại không tự kích hoạt Mini App. Tham khảo [mẫu chính thức của Zalo](https://github.com/Zalo-MiniApp/zmp-blank-templates/tree/vite-5-typescript) về `app-config.json`, Vite plugin và quy trình triển khai.
