# MEDIGUARD AI
> **Trợ lý AI hỗ trợ quản lý lịch dùng thuốc tại nhà cho người cao tuổi**
> Lĩnh vực: Voice AI, Computer Vision, An toàn y tế & IoT.

---

## 1. Nguyên Tắc An Toàn Cốt Lõi (Core Safety Principles)
1. **AI không thay thế bác sĩ/dược sĩ**: Hệ thống không đưa ra chẩn đoán, không tự đổi liều, không tự khuyên uống bù khi quên.
2. **Lưu nhật ký theo Sự kiện bất biến (Append-Only Event Log)**:
   Không dùng cờ `is_taken: bool`. Tách biệt tuyệt đối 3 trạng thái:
   - `user_responded`: Người cao tuổi đã bấm nút hoặc phản hồi bằng giọng nói.
   - `device_recorded`: Camera hoặc cảm biến hộp thuốc đã ghi nhận thao tác.
   - `caregiver_confirmed`: Người thân/người chăm sóc đã kiểm tra và xác nhận.
3. **Lịch dùng thuốc bắt buộc có xác minh (`verified_by`)**: Không ai có thể tự tạo lịch mà không có sự kiểm tra từ người chăm sóc.
4. **Computer Vision phân loại 3 trạng thái**:
   - `Phù hợp trong phạm vi kiểm tra` (Độ tin cậy cao)
   - `Không khớp` (Khác mẫu thuốc đã lưu)
   - `Chưa đủ độ tin cậy` (Ảnh mờ, thiếu sáng -> chuyển người nhà xác minh)

---

## 2. Hướng Dẫn Cài Đặt & Chạy Nhanh

### Bước 1: Chuẩn bị biến môi trường
```bash
cp .env.example .env
```
Mở file `.env`, tạo `SECRET_KEY` ngẫu nhiên dài ít nhất 32 ký tự và kiểm tra cấu hình mã PIN, Telegram token và database URL. Backend sẽ từ chối khởi động nếu thiếu khóa này. Nếu chạy Docker Compose, đặt thêm `POSTGRES_PASSWORD`, `MINIO_ROOT_USER` và `MINIO_ROOT_PASSWORD` thành các giá trị riêng, không để trống. Dùng chữ và số cho `POSTGRES_PASSWORD` vì mật khẩu này được ghép vào URL kết nối PostgreSQL. Với volume PostgreSQL đã có dữ liệu, giữ nguyên mật khẩu cũ hoặc đổi mật khẩu trong PostgreSQL trước khi sửa `.env`.

### Bước 2: Chạy Backend (FastAPI)
```bash
cd backend
pip install -r requirements.txt
python -m alembic upgrade head
python main.py
```
Backend API & Swagger Docs sẽ chạy tại: `http://localhost:8000/docs`. Lệnh migration cũng được chạy tự động khi dùng `run_app.bat` hoặc `run_phone_5g.bat`. Bản demo dùng SQLite theo `DATABASE_URL=sqlite:///./mediguard.db`; chưa cần Docker hay PostgreSQL. Trước khi thử nhắc thuốc, xác nhận múi giờ cho từng hồ sơ người cao tuổi trong phần quản lý lịch, hoặc chỉ đặt `MEDIGUARD_DEFAULT_TIMEZONE` khi mọi hồ sơ demo cùng một múi giờ đã xác minh.

### Bước 3: Chạy Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Giao diện ứng dụng chạy tại: `http://localhost:5173`

### Bước 4: Chạy Trên Điện Thoại (5G/4G Từ Xa)
Chỉ cần nhấp đúp file:
```bash
run_phone_5g.bat
```
Hệ thống sẽ tự động bật Backend, Frontend, kích hoạt Cloudflare Tunnel và mở trang mã QR trên trình duyệt. Bạn chỉ cần bật 5G trên điện thoại và quét mã QR để sử dụng!

Link HTTPS này dùng được trên Safari (iOS) và Chrome (Android) dù điện thoại ở mạng khác. API đi qua cùng link tunnel nhờ Vite proxy. Máy tính chạy backend, frontend và tunnel phải luôn bật; link `trycloudflare.com` có thể thay đổi sau mỗi lần khởi động. Đây là cách dùng thử từ xa, chưa phải máy chủ hoạt động liên tục.

Trên iPhone, nút micro dùng ghi âm ngắn rồi gửi tới backend để chuyển giọng nói tiếng Việt thành văn bản qua Groq Whisper; cần cấu hình `GROQ_API_KEY`. Bản ghi chỉ được xử lý trong bộ nhớ, không lưu vào thư mục ứng dụng. Safari vẫn cần được cấp quyền micro cho trang web.

Nếu đóng gói app Android/iOS bằng Capacitor hoặc triển khai frontend ở một nơi khác backend, đặt `VITE_API_BASE_URL=https://api.ten-mien-cua-ban` **trước khi build frontend**. Backend phải truy cập được từ Internet qua HTTPS, và `ALLOWED_ORIGINS` phải chứa origin của frontend/app. Không dùng `localhost` hoặc IP Wi-Fi của máy tính trong bản mobile dùng qua 4G/5G.

Để QR hồ sơ đi khám mở được trên điện thoại bác sĩ khi dùng app Capacitor, đặt thêm `VITE_PUBLIC_APP_URL=https://ten-mien-frontend-cua-ban` trước khi build. Bản web HTTPS tự dùng origin hiện tại. Mã QR mới đặt mã truy cập trong URL fragment để tránh xuất hiện trong request URL/access log; liên kết cũ dùng query vẫn hoạt động đến khi hết hạn. Mã QR từ `localhost` chỉ phục vụ thử nghiệm trên cùng máy.

Khi nâng cấp cơ sở dữ liệu hiện có, sao lưu dữ liệu rồi chạy `cd backend` và `python -m alembic upgrade head` với `DATABASE_URL` trỏ đúng cơ sở dữ liệu của ứng dụng. Migration cũng chạy được trên cơ sở dữ liệu SQLite mới; đã kiểm thử cả trường hợp ứng dụng tạo bảng trước khi chạy Alembic. Với Docker Compose, dịch vụ `migrate` chạy Alembic tự động sau khi PostgreSQL sẵn sàng; backend chỉ khởi động khi migration thành công.

### Bước 5: Chạy Kiểm Thử An Toàn (Safety Tests)
```bash
cd backend
pytest tests/
```

---

## 3. Cấu hình trợ lý AI Groq

Đặt `GROQ_API_KEY` trong `.env` và tùy chọn `GROQ_MODEL` (mặc định `openai/gpt-oss-20b`), sau đó khởi động lại backend. Khi chạy Docker Compose, hai biến này được chuyển vào container backend. Trong giao diện Admin, mở Cài đặt để cập nhật khóa và model, rồi thử một câu hỏi để kiểm tra kết nối. Caregiver có thể xem trạng thái và dùng trợ lý AI nhưng không thay đổi cấu hình toàn hệ thống. Khóa Gemini/OpenAI cũ không còn được gọi trong luồng trò chuyện chính. Groq dùng API Chat Completions tương thích OpenAI; không cần khóa OpenAI.

## 4. Cấu hình gửi báo cáo Zalo

Hướng dẫn từng bước: [backend/docs/ZALO_OA_SETUP.md](backend/docs/ZALO_OA_SETUP.md).

Điền `ZALO_OA_ID`, `ZALO_APP_ID`, `ZALO_ACCESS_TOKEN` và `ZALO_RECIPIENT_IDS` trong `.env`, rồi khởi động lại backend. `ZALO_RECIPIENT_IDS` là JSON ánh xạ **ID hồ sơ người cao tuổi → UID Zalo của người chăm sóc**, ví dụ `{"1":"uid-nguoi-nhan"}`. Không dùng OA ID hoặc số điện thoại làm UID người nhận. UID phải thuộc người chăm sóc được phép nhận báo cáo của hồ sơ đó.

Theo [tài liệu Zalo](https://stc-developers.zdn.vn/docs/v2/official-account/tin-nhan/tin-tu-van/gui-tin-tu-van-trich-dan), API gửi tin dùng `recipient.user_id` và trả `data.message_id` khi thành công. Ứng dụng chỉ ghi `SENT` khi HTTP thành công, `error=0` và có mã tin nhắn. `SENT` không xác nhận người nhận đã nhận hoặc đọc tin; ảnh đối chiếu được xem trong MediGuard.

Thiếu cấu hình trả HTTP 503; lỗi nhà cung cấp trả 502; timeout trả 504. Kết quả chưa rõ được ghi `UNKNOWN`; kiểm tra trước khi gửi lại để tránh trùng tin. Lỗi được lưu vào lịch sử và hiển thị trên giao diện. Các bản ghi cũ từng ghi `DELIVERED` mà không có mã nhà cung cấp được giữ lại với trạng thái `UNVERIFIED`.

Gọi điện nhà mạng, chuyển cuộc gọi, ZNS và lịch gọi hậu phẫu chưa có tích hợp thực tế: trả `UNAVAILABLE`/`NOT_IMPLEMENTED`, không tạo mã cuộc gọi hoặc tin nhắn giả. Webhook Zalo trả 503 cho đến khi có xác thực và xử lý sự kiện thực tế. Việc điền khóa API không tự hoàn thiện các tính năng này.

## 5. Bản quyền & Định hướng
Dự án được xây dựng với mục tiêu nhân văn, hỗ trợ người cao tuổi Việt Nam sống vui khỏe và an tâm dùng thuốc đúng giờ.
