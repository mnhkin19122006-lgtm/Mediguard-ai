# ĐỀ XUẤT DỰ ÁN CHI TIẾT (DETAILED PROJECT PROPOSAL)

# **MEDIGUARD AI — HỆ SINH THẠI TRỢ LÝ AI QUẢN LÝ DÙNG THUỐC & GIÁM SÁT SỨC KHỎE TẠI NHÀ CHO NGƯỜI CAO TUỔI & BỆNH NHÂN HẬU PHẪU**

---

## MẪU THÔNG TIN DỰ ÁN

| Mục | Chi tiết |
| :--- | :--- |
| **Tên dự án** | MediGuard AI (Care & Tele-Adherence) |
| **Lĩnh vực** | Y tế số (Digital Health), Trí tuệ nhân tại (Healthcare AI), IoT & Tele-health |
| **Đối tượng mục tiêu** | Người cao tuổi, bệnh nhân sau phẫu thuật tại nhà, người chăm sóc/gia đình, cơ sở y tế đối tác |
| **Giai đoạn hiện tại** | Đã hoàn thiện kiến trúc lõi, vượt qua 437 bài kiểm thử tự động, sẵn sàng triển khai Thử nghiệm Lâm sàng (Pilot) |
| **Phiên bản tài liệu** | 3.0 (Chi tiết toàn diện) |
| **Ngày lập** | Tháng 10/2026 |
| **Ngôn ngữ tài liệu** | Tiếng Việt |

---

## 1. TÓM TẮT ĐIỀU HÀNH (EXECUTIVE SUMMARY)

**MediGuard AI** là giải pháp công nghệ y tế tiên phong kết hợp **Trí tuệ nhân tạo giọng nói tiếng Việt (Voice AI)**, **Thị giác máy tính (Computer Vision)** và **Quy trình phân loại lâm sàng chuẩn hóa (Clinical Triage)** nhằm giải quyết bài toán nhức nhối: *quên thuốc, uống nhầm thuốc và thiếu sót trong theo dõi sau xuất viện của người cao tuổi và bệnh nhân phẫu thuật tại Việt Nam*.

Hệ sinh thái kết nối chặt chẽ ba bên thông qua mô hình tam giác:

1. **Người bệnh / Người cao tuổi:** Tiếp cận công nghệ qua giao diện Kiosk/Tablet thân thiện, hỗ trợ giọng nói tiếng Việt tự nhiên và camera kiểm tra thuốc "chạm-ít" (zero-touch).
2. **Gia đình / Người chăm sóc (Caregiver):** Giám sát trạng thái uống thuốc theo thời gian thực qua Cổng Web/Zalo Mini App, phê duyệt lịch thuốc và nhận cảnh báo khẩn cấp tức thời (Zalo/Telegram).
3. **Cơ sở y tế / Bác sĩ:** Quản lý hàng trăm bệnh nhân ngoại trú bằng Tổng đài AI gọi hỏi thăm tự động theo phác đồ y khoa, tự động phát hiện dấu hiệu cảnh báo sớm (Red-Flag Symptoms) và điều phối can thiệp kịp thời.

**Điểm mấu chốt an toàn:** AI tuyệt đối không thay thế bác sĩ/dược sĩ; hệ thống không chẩn đoán, không tự đổi liều, không khuyên uống bù khi quên; mọi lịch thuốc bắt buộc có xác minh (`verified_by`) từ người chăm sóc; nhật ký sự kiện bất biến (Append-Only Event Log) ngăn chặn sửa/xóa lịch sử.

---

## 2. BỐI CẢNH & TÍNH CẤP THIẾT

### 2.1. Thách thức thực tiễn tại Việt Nam

| Thách thức | Chi tiết |
| :--- | :--- |
| **Già hóa dân số nhanh** | Việt Nam là một trong những quốc gia già hóa nhanh nhất thế giới. Dự kiến đến năm 2035, người từ 60 tuổi trở lên chiếm trên 20% dân số. |
| **Đa trị liệu (Polypharmacy)** | Một người cao tuổi trung bình mắc 3–4 bệnh mạn tính (tăng huyết áp, đái tháo đường, tim mạch, thoái hóa khớp...), dùng 4–8 loại thuốc/ngày vào các khung giờ khác nhau. |
| **Tỷ lệ không tuân thủ dùng thuốc cao** | 45%–60% bệnh nhân mạn tính và người cao tuổi quên liều, tự ý bỏ cữ hoặc uống nhầm thuốc, dẫn đến tái nhập viện đột ngột, đột quỵ, suy tạng. |
| **Rào cản công nghệ** | Đa số ứng dụng nhắc thuốc hiện nay đòi hỏi thao tác phức tạp, chữ nhỏ, giao diện khó dùng và không hỗ trợ giọng nói tiếng Việt chuyên sâu. |
| **Quá tải bệnh viện & khoảng trống hậu phẫu** | Sau phẫu thuật/xuất viện, bác sĩ thiếu công cụ theo dõi diễn biến tại nhà trong "thời điểm vàng" 7 ngày đầu, dẫn đến không phát hiện sớm biến chứng nhiễm trùng, chảy máu, tắc ruột. |

### 2.2. Cơ hội thị trường

* Chuyển đổi số y tế theo định hướng của Bộ Y tế và Đề án 06, thúc đẩy mô hình chăm sóc sức khỏe ban đầu tại nhà.
* Nhu cầu sẵn sàng chi trả của thế hệ con cái (Gen Y/Gen Z) để đảm bảo an toàn, sức khỏe cho cha mẹ sống riêng hoặc đi làm xa.
* Thiếu các giải pháp an toàn y tế đầu tiên được thiết kế riêng cho người cao tuổi Việt Nam (giải pháp WCAG AAA, giọng nói tiếng Việt natural, kiểm tra thuốc bằng camera).

---

## 3. MỤC TIÊU DỰ ÁN

### 3.1. Mục tiêu tổng thể

Xây dựng và triển khai hệ sinh thái MediGuard AI — một nền tảng hỗ trợ quản lý dùng thuốc, giám sát an toàn y tế tại nhà cho người cao tuổi và bệnh nhân hậu phẫu, đặt sự an toàn của người bệnh làm trọng tâm cao nhất, sẵn sàng cho Thử nghiệm Lâm sàng (Pilot) tại cơ sở y tế đối tác.

### 3.2. Mục tiêu cụ thể (định lượng)

| STT | Mục tiêu | Chỉ số ket quả mong đợi |
|:---:|:---|:---:|
| 1 | Tỷ lệ tuân thủ dùng thuốc (Adherence Rate) | Nâng từ ~50% lên **≥ 88%** |
| 2 | Độ nhạy phát hiện triệu chứng nguy hiểm (Red-Flag Sensitivity) | **100%** các triệu chứng cấp cứu định sẵn được chuyển luồng cấp cứu trong < 3 phút |
| 3 | Độ trễ phản hồi giọng nói tiếng Việt | **< 800ms** |
| 4 | Mức độ an tâm của người chăm sóc (CSAT) | **≥ 4.5/5.0** |
| 5 | Tiết kiệm thời gian nhân viên y tế | Giảm **70%** thời gian gọi điện thủ công rà soát hậu phẫu |
| 6 | Tỷ lệ sự cố an toàn nghiêm trọng | **0** sự cố do AI tự chẩn đoán/đổi liều |

---

## 4. GIẢI PHÁP & CÁC PHÂN HỆ CHỨC NĂNG CHÍNH

MediGuard AI được cấu thành bởi **4 phân hệ chính** hoạt động đồng bộ:

```mermaid
flowchart TB
    subgraph EU["1. PHÂN HỆ BỆNH NHÂN / NGƯỜI CAO TUỔI (KIOSK & MOBILE WEB)"]
        E1["Giao diện Senior-Friendly (Chữ lớn, tương phản cao WCAG AAA)"]
        E2["Trợ lý Voice AI tiếng Việt (Edge-TTS + Groq Whisper STT)"]
        E3["Computer Vision kiểm tra khay thuốc & vỉ thuốc"]
        E4["Nút báo động SOS & ghi nhận triệu chứng tức thời"]
        E5["Nhắc nhở cục bộ (cache âm thanh), hoạt động khi mất mạng ngắn"]
    end

    subgraph CG["2. PHÂN HỆ GIA ĐÌNH & NGƯỜI CHĂM SÓC"]
        C1["Dashboard giám sát tuân thủ theo thời gian thực"]
        C2["Quản lý & Xác minh cữ thuốc (verified_by)"]
        C3["Thông báo đa kênh (Zalo ZNS / Telegram Bot)"]
        C4["Tạo mã QR Visit Share cho bác sĩ khi tái khám"]
        C5["Xem nhật ký sự kiện bất biến (không thể sửa/xóa)"]
    end

    subgraph CT["3. PHÂN HỆ ĐIỀU PHỐI LÂM SÀNG & TỔNG ĐÀI HẬU PHẪU"]
        M1["Tổng đài AI Voicebot gọi tự động theo phác đồ y khoa"]
        M2["Bảng điều phối Triage Board (Đỏ / Cam / Vàng / Xanh)"]
        M3["Từ điển phương ngữ tiếng Việt sang mã triệu chứng lâm sàng"]
        M4["SLA Monitor giám sát tốc độ xử lý ca cấp tính"]
    end

    subgraph CE["4. HẠ TẦNG LÕI & AN TOÀN DỮ LIỆU"]
        E1["FastAPI Engine + RBAC Auth + JWT"]
        E2["APScheduler Rolling Horizon + WebSocket Real-time"]
        E3["Append-Only Interaction Log (Event Sourcing, DB Trigger)"]
        E4["OpenCV Image Verification & LLM Clinical Extractor (Rule-first)"]
        E5["Bộ lọc an toàn chặn 'uống bù', 'tăng liều', 'khuyên tự chữa'"]
    end

    EU <-->|WebSocket & REST API| CE
    CG <-->|REST API & WebSockets| CE
    CT <-->|Telephony Webhooks & REST| CE
```

### 4.1. Phân hệ Kiosk / Ứng dụng Người cao tuổi (Senior App)

* **Giao diện thân thiện tối đa:** Nút bấm to (`SeniorButton`), độ tương phản cao đạt chuẩn trợ năng WCAG AAA, phông chữ lớn, biểu tượng trực quan, loại bỏ menu lồng ghép phức tạp.
* **Hội thoại giọng nói tự nhiên (Voice-First):** Giọng đọc nhân tạo truyền cảm bản địa (`vi-VN-HoaiMyNeural`, `vi-VN-NamMinhNeural`), kết hợp bộ nhớ đệm âm thanh (Audio Pre-caching) giúp phản hồi tức thì với độ trễ < 0.5s.
* **Nhận diện thuốc thông minh:** Camera giá đỡ (Stand Camera) hoặc camera điện thoại chụp ảnh khay thuốc phân liều. Thuật toán đối chiếu hình thái học (Hu Moments) và biểu đồ màu sắc (HSV Color Histograms) so khớp ảnh thực tế với ảnh mẫu đã chia sẵn.
* **Khóa an toàn Kiosk (PIN Protection):** Ngăn người bệnh bấm nhầm vào cài đặt hệ thống; chỉ người chăm sóc có mã PIN bảo mật mới mở khóa cấu hình.
* **Bảo vệ khi mất kết nối:** Lưu cache cục bộ các câu thoại quan trọng; cơ chế Durable Reminder Delivery tự động phát lại (replay) thông báo nhắc khi thiết bị kết nối lại mạng.

### 4.2. Phân hệ Người chăm sóc & Gia đình (Caregiver Portal & Zalo Mini App)

* **Giám sát từ xa liên tục:** Con cái xem tiến độ uống thuốc của cha mẹ theo từng mốc giờ (Sáng - Trưa - Chiều - Tối) cùng tỷ lệ tuân thủ (Adherence Rate %).
* **Cảnh báo vi phạm cữ thuốc (Overdue Escalation):** Nếu sau 15 phút từ lúc phát chuông nhắc mà người bệnh chưa xác nhận, hệ thống tự động bắn tin nhắn cảnh báo có gắn cờ đỏ đến Zalo/Telegram của người nhà.
* **Hồ sơ chia sẻ khi đi khám (Visit Share QR):** Tạo trang web tóm tắt lịch sử dùng thuốc và các triệu chứng đã ghi nhận trong 30 ngày qua dưới dạng mã QR bảo mật. Bác sĩ quét mã QR là nắm bắt ngay tiền sử bệnh án mà không cần đăng nhập.
* **Tích hợp Zalo:** Nhận thông báo chăm sóc sức khỏe chính thống qua Zalo OA/ZNS và tra cứu trực tiếp qua Zalo Mini App.
* **Phân quyền RBAC:** Người chăm sóc chỉ xem bệnh nhân được gán trong bảng liên kết `caregiver_elder_link`.

### 4.3. Phân hệ Điều phối Lâm sàng & Tổng đài AI Hậu phẫu (Clinical Triage)

* **Voicebot hỏi thăm tự động theo phác đồ y khoa:** Kịch bản chăm sóc theo ngày cho các ca phẫu thuật phổ biến:
  - Ngoại tổng quát (General Surgery 7 ngày)
  - Sản khoa / Mổ lấy thai (C-Section 7 ngày)
  - Nha khoa cấy ghép Implant (Dental 3 ngày)
* **Từ điển triệu chứng địa phương (Vietnamese Medical Lexicon):** Hiểu cách diễn đạt dân dã ba miền (ví dụ: "hâm hấp sốt", "nóng hầm hập", "rỉ nước vàng", "đỏ lựng chân chỉ", "đau nhói buốt") và chuẩn hóa về mã triệu chứng lâm sàng.
* **Bảng phân luồng ca bệnh (Triage Board):** Phân loại tự động các cuộc gọi thành 4 cấp độ:
  - **Đỏ (Red Flag/Khẩn cấp):** Sốt cao, vết mổ bục chỉ, khó thở, đau ngực dữ dội. Kích hoạt chuông báo SLA điều dưỡng phải gọi lại trong vòng 15 phút.
  - **Cam (Orange Flag):** Đau tăng dần từ ngày thứ 3, vết mổ rỉ dịch mủ, sốt nhẹ kéo dài, bí đại tiện >72h. Xem xét trong 4 giờ.
  - **Vàng (Yellow Flag):** Cuộc gọi ngắt quãng, trả lời chưa rõ, bệnh nhân có thắc mắc. Giải đáp trong 12 giờ.
  - **Xanh (Green Flag):** Diễn tiến bình thường theo lộ trình hồi phục.

### 4.4. Hạ tầng lõi & An toàn dữ liệu (Core Engine)

* **FastAPI Engine + RBAC Auth:** Phân tách quyền nghiêm ngặt giữa Bệnh nhân (Elder), Người nhà (Caregiver), Nhân viên y tế (Clinician) và Quản trị viên (Admin).
* **APScheduler Rolling Horizon + WebSocket:** Đẩy thông tin nhắc nhở tức thì xuống thiết bị Kiosk; cơ chế Reconnect Replay bảo đảm không thất lạc thông báo.
* **Append-Only Interaction Log (Event Sourcing):** Không dùng cờ `is_taken: bool`. Tách biệt 3 trạng thái: `user_responded`, `device_recorded`, `caregiver_confirmed`. Database Trigger chặn 100% lệnh `UPDATE`/`DELETE` ở cả tầng ORM và SQLite.
* **OpenCV Image Verification & LLM Clinical Extractor:** Phân loại ảnh thuốc thành 3 trạng thái an toàn: `Phù hợp`, `Không khớp`, `Chưa đủ độ tin cậy`.
* **Bộ lọc an toàn y tế (Rule-first, Zero-Hallucination):** Chặn các yêu cầu nguy hiểm ("uống bù", "gấp đôi", "tăng li-dose"); cấp báo cấp tính ("đau ngực", "khó thở").

---

## 5. NGUYÊN TẮC AN TOÀN Y TẾ CỐT LÕI (CORE SAFETY PRINCIPLES)

> [!IMPORTANT]
> **1. AI tuyệt đối không thay thế Bác sĩ / Dược sĩ:** Hệ thống không tự ý chẩn đoán bệnh, không tự đổi liều, và **tuyệt đối không bao giờ khuyên người bệnh "uống bù gấp đôi" khi quên liều**. Khi phát hiện triệu chứng nguy hiểm, hệ thống kích hoạt quy trình điều hướng khẩn cấp (Emergency Triage).

> [!NOTE]
> **2. Nhật ký sự kiện bất biến (Append-Only Event Sourcing):** Không dùng cờ `is_taken: bool` đơn giản. Mọi hành vi tuân thủ thuốc được bóc tách và đối chiếu minh bạch: `user_responded`, `device_recorded`, `caregiver_confirmed`. Dữ liệu được bảo vệ bằng Database Trigger, ngăn chặn 100% việc sửa/xóa nhật ký lịch sử.

> [!TIP]
> **3. Ràng buộc thẩm định lịch thuốc (`verified_by`):** Người cao tuổi không thể tự ý thêm/bớt/sửa lịch dùng thuốc trên thiết bị Kiosk. Mọi thay đổi về đơn thuốc bắt buộc phải có tài khoản Người chăm sóc (Caregiver) hoặc Điều phối viên Y tế xác minh.

> [!WARNING]
> **4. Thị giác máy tính 3 trạng thái an toàn (No-Guess Computer Vision):** Hệ thống phân loại ảnh thuốc thành: (1) *Phù hợp*; (2) *Không khớp*; (3) *Chưa đủ độ tin cậy (Low confidence)*. Khi gặp ảnh mờ, góc chụp khuất hoặc thiếu sáng, AI tuyệt đối không suy đoán mà sẽ chuyển ảnh sang điện thoại người thân để xác nhận trực quan.

---

## 6. KIẾN TRÚC KỸ THUẬT & CÔNG NGHỆ ÁP DỤNG

### 6.1. Công nghệ sử dụng (Technology Stack)

| Tầng kiến trúc | Công nghệ lựa chọn | Lý do lựa chọn |
|:---|:---|:---|
| **Frontend** | React 18, Vite, Tailwind CSS, JavaScript, Lucide Icons | Tốc độ tải trang siêu nhanh, cấu trúc module rõ ràng, hỗ trợ PWA & đóng gói di động qua Capacitor. |
| **Backend API** | Python 3.11, FastAPI, Pydantic v2 | Hiệu năng xử lý bất đồng bộ (asyncio) vượt trội, tự động sinh chuẩn OpenAPI/Swagger docs. |
| **Database & ORM** | SQLite (WAL Mode, dev), PostgreSQL (prod), SQLAlchemy, Alembic | Cơ chế khóa ngoại toàn vẹn, hỗ trợ migrations tự động và chỉ mục tổng hợp. |
| **Voice & Speech** | Microsoft Edge-TTS, Groq Whisper (STT) | Giọng đọc tiếng Việt tự nhiên nhất, tốc độ STT siêu tốc (< 1s) với chi phí tối ưu. |
| **Computer Vision** | OpenCV (Python), NumPy | Thuật toán đối chiếu hình thái & không gian màu HSV nhẹ, chạy trực tiếp trên máy chủ không phụ thuộc GPU đắt đỏ. |
| **AI / LLM** | Groq (`openai/gpt-oss-20b`) / Gemini / OpenAI failover | Khả năng suy luận ngữ cảnh y tế nhanh, trích xuất thực thể JSON chính xác, cơ chế chuyển đổi dự phòng. |
| **Real-time & Telephony** | WebSockets (In-process Manager), APScheduler, Webhooks, Celery, Redis | Đẩy thông tin nhắc nhở tức thì; cơ chế Durable Reminder Delivery. |
| **Bảo mật & Phân quyền** | JWT (HS256), Passlib (Bcrypt), RBAC Policy, Security Middleware | Phân tách quyền nghiêm ngặt giữa 4 vai trò người dùng. |
| **Storage** | MinIO / S3 (AES-256 encrypted voice recordings), Local storage | Lưu trữ bản ghi âm và ảnh thuốc mã hóa. |
| **Message Queue** | Redis + Celery | Call scheduler & retry engine cho cuộc gọi viễn thông. |
| **Container** | Docker, Docker Compose | Triển khai nhất quán trên dev/staging/production. |

### 6.2. Sơ đồ kiến trúc hạ tầng (Docker Compose)

```text
PostgreSQL 16  <--->  Backend FastAPI (API + WebSocket + APScheduler)
Redis 7          <--->  Celery Worker (Call Scheduler & Retry Engine)
MinIO (S3)       <--->  Backend (encrypted voice recordings & images)
                 <--->  Frontend React + Vite (port 5173)
                 <--->  Groq API / Edge-TTS / Zalo OA / Telegram Bot
```

### 6.3. Bảo mật & tuân thủ pháp lý

* Mã hóa chuẩn AES-256 đối với thông tin danh tính và bản ghi âm.
* Áp dụng RBAC phân quyền chặt chẽ; mã QR Visit Share sử dụng URL fragment (không để lộ access token trong log máy chủ).
* Tuân thủ **Nghị định 13/2023/NĐ-CP** về Bảo vệ dữ liệu cá nhân y tế; trường `consent_voice_monitoring` và thời điểm đồng ý `consent_recorded_at`.
* Định hướng tiêu chuẩn bảo mật y tế HIPAA/HL7 FHIR cho giai đoạn thương mại hóa.

---

## 7. KẾ HOẠCH TRIỂN KHAI & LỘ TRÌNH PHÁT TRIỂN (ROADMAP)

Dự án được phân chia thành 4 giai đoạn chiến lược trong vòng 12 tháng:

```mermaid
flowchart LR
    M1["GIAI ĐOẠN 1 (Đã hoàn thành)<br>Nghiên cứu & Hoàn thiện Core Engine<br><i>437 bài kiểm thử an toàn</i>"]
    M2["GIAI ĐOẠN 2 (Tháng 1 - 3)<br>Thử nghiệm Lâm sàng (Pilot)<br><i>50 - 100 bệnh nhân & 1-2 khoa phòng</i>"]
    M3["GIAI ĐOẠN 3 (Tháng 4 - 6)<br>Tích hợp Viễn thông & Mobile Native<br><i>Voice call nhà mạng, App Store/CH Play</i>"]
    M4["GIAI ĐOẠN 4 (Tháng 7 - 12)<br>Thương mại hóa & Chứng nhận Y tế<br><i>Mở rộng B2B Bệnh viện & B2C Gia đình</i>"]

    M1 --> M2 --> M3 --> M4
```

### 7.1. Giai đoạn 1: Nghiên cứu, Phát triển & Hoàn thiện Lõi An toàn (ĐÃ HOÀN THÀNH)

* Xây dựng trọn vẹn kiến trúc Backend (FastAPI) và Frontend (React + Vite).
* Hoàn thiện phân hệ Kiosk, phân hệ Người chăm sóc, và Bảng Triage lâm sàng.
* Thực hiện rà soát an ninh và vượt qua **437 bài kiểm thử đơn vị & tích hợp**, giải quyết triệt các bài toán khó về chống giả mạo quyền, nhật ký bất biến và chỉ mục cơ sở dữ liệu tốc độ cao.

### 7.2. Giai đoạn 2: Thử nghiệm Pilot Thực địa (Tháng 1 – Tháng 3)

* **Quy mô:** Triển khai thử nghiệm tại 1–2 cơ sở y tế (Khoa Lão khoa hoặc Ngoại tổng quát) và 50 hộ gia đình có người cao tuổi sống tại đô thị.
* **Nội dung:**
  - Bố trí máy tính bảng Kiosk tại nhà người bệnh hoặc cài đặt ứng dụng web trên điện thoại có kết nối 4G/5G.
  - Kiểm thử khả năng nhận dạng thuốc thực tế trong điều kiện ánh sáng gia đình Việt Nam.
  - Thu thập phản hồi về độ nhạy của Voicebot và tinh chỉnh từ điển phương ngữ tiếng Việt.
* **Mục tiêu đạt được:** Tỷ lệ tuân thủ dùng thuốc đạt > 85%, tỷ lệ hài lòng của gia đình đạt > 90%.
* **Điều kiện khởi động:** Rà soát và đóng các lỗi an toàn mức nghiêm trọng còn mở; chạy lại bộ kiểm thử trên bản triển khai cuối cùng; nhân viên y tế duyệt nội dung hiển thị và quy trình chuyển tiếp.

### 7.3. Giai đoạn 3: Tích hợp Viễn thông Quốc gia & Đóng gói Ứng dụng Di động (Tháng 4 – Tháng 6)

* **Tích hợp Voice SIP Trunking:** Liên kết với hạ tầng viễn thông (Stringee / Viettel / VNPT) để Voicebot có thể trực tiếp thực hiện cuộc gọi viễn thông (PSTN Call) đến điện thoại "cục gạch" của người cao tuổi mà không bắt buộc phải có Internet.
* **Đóng gói Native Mobile App:** Xuất bản ứng dụng chính thức lên Google Play Store và Apple App Store (sử dụng Capacitor).
* **Kết nối Thiết bị Ngoại vi (IoT):** Nghiên cứu tích hợp Bluetooth (BLE) với máy đo huyết áp Omron và máy đo đường huyết để tự động cập nhật chỉ số sinh tồn (Vitals).

### 7.4. Giai đoạn 4: Quy chuẩn Hóa, Chứng nhận Pháp lý & Mở rộng (Tháng 7 – Tháng 12)

* Hoàn thiện hồ sơ tuân thủ theo Nghị định 13/2023/NĐ-CP về Bảo vệ dữ liệu cá nhân y tế và định hướng tiêu chuẩn bảo mật y tế HIPAA/HL7 FHIR.
* Mở rộng hợp tác thương mại với các hệ thống bệnh viện đa khoa, chuỗi phòng khám và viện dưỡng lão (mô hình B2B).
* Phát hành gói dịch vụ cá nhân cao cấp cho người chăm sóc gia đình (mô hình B2C Subscription).

---

## 8. MÔ HÌNH KINH DOANH & PHÂN TÍCH TÀI CHÍNH

MediGuard AI hướng đến mô hình kinh doanh kết hợp (B2B2C):

```
+-----------------------------------------------------------------------------------------+
|                                    CÁC DÒNG DOANH THU                                   |
+--------------------------------------------+--------------------------------------------+
|        KÊNH B2B (BỆNH VIỆN / CLINIC)       |          KÊNH B2C (HỘ GIA ĐÌNH)            |
| - Phí phần mềm SaaS quản lý theo dõi bệnh  | - Gói thuê bao tháng MediGuard Family      |
|   nhân sau xuất viện (tính theo giường/ca) |   (nhắc thuốc qua Zalo, gọi AI hỏi thăm)   |
| - Tích hợp hệ thống HIS/EMR của bệnh viện  | - Bán combo Thiết bị Kiosk / Tablet gia đình|
| - Hợp tác bảo hiểm y tế tư nhân            | - Dịch vụ tư vấn dược sĩ & kết nối y tá    |
+--------------------------------------------+--------------------------------------------+
```

### 8.1. Dự toán ngân sách triển khai giai đoạn Pilot (Ước tính, 3 tháng)

| Hạng mục chi phí | Nội dung chi tiết | Dự toán (VNĐ) |
|:---|:---|---:|
| **Hạ tầng Cloud & Server** | VPS máy chủ Cloud (PostgreSQL, FastAPI, Docker), Băng thông & Cloudflare Tunnel an toàn | 25.000.000 |
| **Chi phí API & AI Inference** | Phí thoại Edge-TTS, Groq/Whisper STT, LLM tokens, Zalo ZNS messaging | 20.000.000 |
| **Phần cứng thử nghiệm Pilot** | 10 máy tính bảng Android màn hình 10-inch + Giá đỡ camera chuyên dụng cho Kiosk thử nghiệm | 45.000.000 |
| **Kỹ thuật & Vận hành** | 2 Kỹ sư phần mềm (Fullstack/AI) + 1 Điều phối viên y tế giám sát lâm sàng | 90.000.000 |
| **Dự phòng & Nghiên cứu người dùng** | Khảo sát người dùng cao tuổi, quà tặng tri ân bệnh nhân tham gia thử nghiệm | 20.000.000 |
| **TỔNG CỘNG DỰ TOÁN PILOT** | *(Thời gian triển khai: 3 tháng)* | **200.000.000 VNĐ** |

---

## 9. QUẢN TRỊ RỦI RO & PHƯƠNG ÁN GIẢM THIỂM

| Loại rủi ro | Mức độ | Khả năng xảy ra | Phương án phòng ngừa & Xử lý kỹ thuật |
|:---|:---:|:---:|:---|
| **1. Sai lệch thông tin do AI ảo giác (Hallucination)** | Rất cao | Thấp | **Bộ lọc an toàn độc lập (Safety Rule Engine):** AI bị tước quyền tự đưa ra phác đồ y khoa; mọi câu trả lời được kiểm duyệt bằng rule-base y tế trước khi hiển thị/đọc cho bệnh nhân. |
| **2. Người bệnh quên điện thoại hoặc cúp máy** | Trung bình | Cao | **Cơ chế Overdue Escalation:** Nếu người bệnh không phản hồi sau cuộc gọi/thông báo trong 15 phút, hệ thống tự động báo động qua Telegram/Zalo cho con cái hoặc điều dưỡng trực. |
| **3. Ảnh thuốc mờ hoặc điều kiện ánh sáng kém** | Trung bình | Trung bình | **Nguyên tắc No-Guess:** Khi độ tin cậy < 75%, hệ thống tuyệt đối không chấp nhận mà gắn cờ `LOW_CONFIDENCE`, yêu cầu chụp lại hoặc chuyển ảnh về app người chăm sóc để thẩm định mắt thường. |
| **4. Rủi ro rò rỉ dữ liệu y tế nhạy cảm** | Cao | Thấp | Mã hóa chuẩn AES-256 đối với thông tin danh tính; áp dụng RBAC phân quyền chặt chẽ; mã QR Visit Share sử dụng URL fragment. |
| **5. Gián đoạn kết nối mạng Internet** | Trung bình | Trung bình | Kiến trúc Kiosk lưu cache cục bộ các câu thoại quan trọng; cơ chế Durable Reminder Delivery tự động phát lại thông báo nhắc ngay khi thiết bị kết nối lại mạng. |
| **6. Cơ sở dữ liệu SQLite quy mô lớn** | Trung bình | Trung bình | Chuyển đổi sang PostgreSQL cùng kết nối Connection Pooler (PgBouncer) khi triển khai đa máy chủ. |

---

## 10. CHỈ SỐ ĐO LƯỜNG HIỆU QUẢ (KEY PERFORMANCE INDICATORS - KPIS)

Dự án sẽ được đánh giá hiệu quả dựa trên các chỉ số định lượng cụ thể:

1. **Tỷ lệ tuân thủ dùng thuốc (Adherence Rate):** Nâng cao tỷ lệ uống thuốc đúng giờ từ mức trung bình ~50% lên **≥ 88%** ở nhóm bệnh nhân sử dụng hệ thống.
2. **Độ nhạy phát hiện triệu chứng nguy hiểm (Red-Flag Sensitivity):** Đạt **100%** đối với các triệu chứng cấp cứu định sẵn (đau thắt ngực, khó thở dữ dội, vết mổ bục mép) được chuyển luồng cấp cứu trong < 3 phút.
3. **Độ trễ phản hồi giọng nói (Voice Latency):** Phản hồi hội thoại tiếng Việt trong thời gian **< 800ms**, tạo cảm giác đàm thoại tự nhiên cho người lớn tuổi.
4. **Mức độ an tâm của người chăm sóc (Caregiver Peace-of-Mind Score):** Đạt điểm hài lòng CSAT **≥ 4.5/5.0**.
5. **Tiết kiệm thời gian cho nhân viên y tế:** Giảm **70%** thời gian gọi điện thoại thủ công để rà soát tình trạng sau xuất viện của bệnh nhân.
6. **Tỷ lệ sự cố an toàn nghiêm trọng:** **0** sự cố do AI tự chẩn đoán/đổi liều.

---

## 11. TÀI NGUYÊN & NHÂN SỰ

| Vai trò | Số lượng | Nhiệm vụ chính |
|:---|:---:|:---|
| Kỹ sư Backend (Fullstack/AI) | 2 | Phát triển FastAPI, cơ sở dữ liệu, AI/LLM integration, bảo mật. |
| Kỹ sư Frontend | 1 | Phát triển React + Vite, giao diện Senior-friendly, Caregiver Portal. |
| Điều phối viên y tế | 1 | Giám sát lâm sàng, duyệt phác đồ chăm sóc, xử lý ca cấp tính. |
| Kiểm thử / QA | 1 (bán thời gian) | Chạy bộ kiểm thử tự động, kiểm thử thiết bị thật, báo cáo lỗi. |
| Quản lý dự án | 1 (bán thời gian) | Điều phối tiến độ, liên lạc đối tác, báo cáo kết quả. |

---

## 12. ĐỀ XUẤT HỢP TÁC & KẾT LUẬN

**MediGuard AI** không chỉ là một ứng dụng nhắc thuốc đơn thuần mà là một **hạ tầng hỗ trợ chăm sóc sức khỏe gia đình và kết nối y tế thông minh**, đặt sự an toàn của người bệnh làm trọng tâm cao nhất.

Dự án đã hoàn thành toàn bộ nền tảng công nghệ lõi, vượt qua các đợt kiểm thử khắt khe về độ ổn định và an ninh bảo mật (437 bài kiểm thử tự động, 100% pass). Việc triển khai giai đoạn Thử nghiệm Lâm sàng (Pilot) là bước đi bản lề tiếp theo để đưa giải pháp vào ứng dụng thực tiễn, tạo ra giá trị nhân văn sâu sắc cho cộng đồng người cao tuổi và nền y tế Việt Nam.

**Chúng tôi trân trọng kính đề xuất:**

1. **Phê duyệt triển khai Thử nghiệm Lâm sàng (Pilot)** tại cơ sở y tế đối tác trong thời gian 3 tháng.
2. **Phối hợp thành lập Hội đồng Đánh giá Y khoa** để tinh chỉnh thêm các phác đồ chăm sóc chuyên khoa.
3. **Bố trí nguồn kinh phí hỗ trợ ban đầu** theo kế hoạch ngân sách đã đề xuất (200.000.000 VNĐ).

---

### Phụ lục

* Phụ lục A: Tài liệu kỹ thuật chi tiết (API Swagger, Database Schema, Clinical Protocols)
* Phụ lục B: Báo cáo kiểm thử an toàn & bảo mật (AUDIT_REPORT.md, PROJECT_AUDIT_REPORT.md, FIX_PROGRESS.md)
* Phụ lục C: Hướng dẫn cài đặt & chạy nhanh (README.md)
* Phụ lục D: Hướng dẫn thiết lập Zalo OA (backend/docs/ZALO_OA_SETUP.md)

---

*Đề xuất này được soạn thảo bởi nhóm phát triển MediGuard AI, ngày 31/10/2026.*
