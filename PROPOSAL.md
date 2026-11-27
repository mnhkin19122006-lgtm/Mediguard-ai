# ĐỀ XUẤT DỰ ÁN (PROJECT PROPOSAL)

# **MEDIGUARD AI**
### **Hệ Sinh Thái Trợ Lý AI Quản Lý Dùng Thuốc & Giám Sát Sức Khỏe Tại Nhà Cho Người Cao Tuổi & Bệnh Nhân Hậu Phẫu**

---

| Thông Tin Dự Án | Chi Tiết |
| :--- | :--- |
| **Tên dự án** | **MediGuard AI (Care & Tele-Adherence)** |
| **Lĩnh vực** | Y tế số (Digital Health), Trí tuệ nhân tạo (Healthcare AI), IoT & Tele-health |
| **Giai đoạn hiện tại** | Đã hoàn thiện kiến trúc lõi (Core Engine & Production Hardening), sẵn sàng triển khai Thử nghiệm Lâm sàng (Pilot Phase) |
| **Phiên bản tài liệu** | 2.0 (Toàn diện) |
| **Ngày lập** | Tháng 10/2026 |

---

## TÓM TẮT ĐIỀU HÀNH (EXECUTIVE SUMMARY)

**MediGuard AI** là giải pháp công nghệ y tế tiên phong kết hợp **Trí tuệ nhân tạo giọng nói (Vietnamese Voice AI)**, **Thị giác máy tính (Computer Vision)** và **Quy trình phân loại lâm sàng (Clinical Triage System)** nhằm giải quyết bài toán nhức nhối: *quên thuốc, uống nhầm thuốc và thiếu sót trong theo dõi sau xuất viện của người cao tuổi và bệnh nhân phẫu thuật tại Việt Nam*.

Hệ sinh thái kết nối chặt chẽ ba bên thông qua mô hình tam giác:
1. **Người bệnh / Người cao tuổi:** Tiếp cận công nghệ qua giao diện Kiosk/Tablet thân thiện, hỗ trợ giọng nói tiếng Việt tự nhiên và camera kiểm tra thuốc "chạm-ít" (zero-touch).
2. **Gia đình / Người chăm sóc (Caregiver):** Giám sát trạng thái uống thuốc theo thời gian thực qua Cổng Web/Zalo Mini App, phê duyệt lịch thuốc và nhận cảnh báo khẩn cấp tức thời (Zalo ZNS/Telegram).
3. **Cơ sở y tế / Bác sĩ:** Quản lý hàng trăm bệnh nhân ngoại trú bằng Tổng đài AI gọi hỏi thăm tự động theo phác đồ y khoa chuẩn hóa (Clinical Protocols), tự động phát hiện dấu hiệu cảnh báo sớm (Red-Flag Symptoms) và điều phối can thiệp kịp thời.

---

## 1. BỐI CẢNH & TÍNH CẤP THIẾT CỦA DỰ ÁN

### 1.1. Thách thức thực tiễn
* **Tốc độ già hóa dân số nhanh:** Việt Nam là một trong những quốc gia có tốc độ già hóa dân số nhanh nhất thế giới. Dự kiến đến năm 2035, tỷ lệ người từ 60 tuổi trở lên sẽ chiếm trên 20% dân số.
* **Gánh nặng bệnh mạn tính và đa trị liệu (Polypharmacy):** Trung bình một người cao tuổi tại Việt Nam mắc 3–4 bệnh mạn tính (tăng huyết áp, đái tháo đường, tim mạch, thoái hóa khớp...), phải dùng từ 4–8 loại thuốc/ngày vào các khung giờ khác nhau.
* **Tỷ lệ không tuân thủ dùng thuốc báo động:** Nghiên cứu cho thấy có tới **45% - 60%** bệnh nhân mạn tính và người cao tuổi quên liều, tự ý bỏ cữ, hoặc uống nhầm thuốc, dẫn đến tái nhập viện đột ngột, đột quỵ và suy tạng.
* **Rào cản công nghệ đối với người cao tuổi:** Đa số các ứng dụng nhắc thuốc hiện nay trên thị trường đòi hỏi thao tác nhập liệu phức tạp, chữ nhỏ, giao diện khó dùng và không hỗ trợ giọng nói tiếng Việt chuyên sâu.
* **Quá tải bệnh viện và khoảng trống theo dõi hậu phẫu:** Sau phẫu thuật hoặc xuất viện, các bác sĩ thiếu công cụ theo dõi diễn biến hồi phục tại nhà của người bệnh trong "thời điểm vàng" 7 ngày đầu, dẫn đến việc không phát hiện sớm biến chứng nhiễm trùng, chảy máu, tắc ruột.

### 1.2. Cơ hội thị trường
* Chuyển đổi số y tế theo định hướng của Bộ Y tế và Đề án 06 đang thúc đẩy mạnh mẽ mô hình chăm sóc sức khỏe ban đầu tại nhà.
* Nhu cầu sẵn sàng chi trả của thế hệ con cái (Gen Y/Gen Z) để bảo đảm sự an toàn, sức khỏe của cha mẹ khi họ sống riêng hoặc đi làm xa.

---

## 2. NGUYÊN TẮC AN TOÀN Y TẾ CỐT LÕI (CORE SAFETY PRINCIPLES)

Khác với các ứng dụng công nghệ thông thường, MediGuard AI được xây dựng dựa trên các nguyên tắc an toàn y khoa khắt khe:

> [!IMPORTANT]
> **1. AI tuyệt đối không thay thế Bác sĩ / Dược sĩ:**  
> Hệ thống không tự ý chẩn đoán bệnh, không tự đổi liều, và **tuyệt đối không bao giờ khuyên người bệnh "uống bù gấp đôi" khi quên liều**. Khi phát hiện triệu chứng nguy hiểm hoặc thắc mắc vượt ngưỡng, hệ thống kích hoạt quy trình điều hướng khẩn cấp (Emergency Triage).

> [!NOTE]
> **2. Nhật ký sự kiện bất biến (Append-Only Event Sourcing):**  
> Không dùng cờ `is_taken: bool` đơn giản. Mọi hành vi tuân thủ thuốc được bóc tách và đối chiếu minh bạch:
> * `user_responded`: Người bệnh báo đã uống (qua giọng nói hoặc nút bấm).
> * `device_recorded`: Camera hoặc khay thuốc thị giác xác nhận ngăn thuốc đã được lấy đi.
> * `caregiver_confirmed`: Người nhà kiểm tra và ký duyệt.
> Dữ liệu được bảo vệ bằng Database Trigger, ngăn chặn 100% việc sửa/xóa nhật ký lịch sử.

> [!TIP]
> **3. Ràng buộc thẩm định lịch thuốc (`verified_by`):**  
> Người cao tuổi không thể tự ý thêm/bớt/sửa lịch dùng thuốc trên thiết bị Kiosk. Mọi thay đổi về đơn thuốc bắt buộc phải có tài khoản Người chăm sóc (Caregiver) hoặc Điều phối viên Y tế xác minh.

> [!WARNING]
> **4. Thị giác máy tính 3 trạng thái an toàn (No-Guess Computer Vision):**  
> Hệ thống phân loại ảnh thuốc thành: (1) *Phù hợp*; (2) *Không khớp*; (3) *Chưa đủ độ tin cậy (Low confidence)*. Khi gặp ảnh mờ, góc chụp khuất hoặc thiếu sáng, AI tuyệt đối không suy đoán mà sẽ lập tức chuyển ảnh sang điện thoại người thân để xác nhận trực quan.

---

## 3. GIẢI PHÁP & CÁC PHÂN HỆ CHỨC NĂNG CHÍNH

MediGuard AI được cấu thành bởi 4 phân hệ chính hoạt động đồng bộ:

```mermaid
flowchart TB
    subgraph ElderUser ["1. PHÂN HỆ BỆNH NHÂN / NGƯỜI CAO TUỔI (KIOSK & MOBILE)"]
        K1["Giao diện Senior-Friendly (Chữ lớn, Tương phản cao)"]
        K2["Trợ lý Voice AI tiếng Việt (Edge-TTS Hoài My, Groq Whisper)"]
        K3["Computer Vision kiểm tra khay thuốc & vỉ thuốc"]
        K4["Nút báo động SOS & Ghi nhận triệu chứng tức thời"]
    end

    subgraph CaregiverPortal ["2. PHÂN HỆ GIA ĐÌNH & NGƯỜI CHĂM SÓC"]
        C1["Dashboard giám sát tuân thủ theo thời gian thực"]
        C2["Quản lý & Xác minh cữ thuốc (Verified_by)"]
        C3["Nhận thông báo đa kênh (Zalo ZNS / Telegram Bot)"]
        C4["Tạo mã QR Visit Share cho bác sĩ khi tái khám"]
    end

    subgraph ClinicalTriage ["3. PHÂN HỆ ĐIỀU PHỐI LÂM SÀNG & TỔNG ĐÀI HẬU PHẪU"]
        M1["Tổng đài AI Voicebot tự động gọi theo lịch phác đồ"]
        M2["Bảng điều phối Triage Board (Ticket đỏ / vàng / xanh)"]
        M3["Bộ chuẩn hóa từ vựng triệu chứng địa phương (Lexicon)"]
        M4["SLA Monitor giám sát tốc độ xử lý ca cấp tính"]
    end

    subgraph CoreEngine ["4. HẠ TẦNG LÕI & AN TOÀN DỮ LIỆU"]
        E1["FastAPI Engine + RBAC Auth"]
        E2["APScheduler Rolling Horizon + WebSocket Real-time"]
        E3["Append-Only Interaction Log (Event Sourcing)"]
        E4["OpenCV Image Verification & LLM Clinical Extractor"]
    end

    ElderUser <-->|WebSocket & REST API| CoreEngine
    CaregiverPortal <-->|REST API & WebSockets| CoreEngine
    ClinicalTriage <-->|Telephony Webhooks & REST| CoreEngine
```

---

### 3.1. Phân hệ Kiosk / Ứng dụng Người cao tuổi (Senior App)
* **Giao diện thân thiện tối đa:** Nút bấm to (SeniorButton), độ tương phản cao đạt chuẩn trợ năng WCAG AAA, phông chữ lớn, biểu tượng trực quan, loại bỏ các menu lồng ghép phức tạp.
* **Hội thoại giọng nói tự nhiên (Voice-First):** Sử dụng giọng đọc nhân tạo truyền cảm bản địa (`vi-VN-HoaiMyNeural` và `vi-VN-NamMinhNeural`), kết hợp bộ nhớ đệm âm thanh (Audio Pre-caching) giúp máy tính phản hồi tức thì với độ trễ < 0.5s.
* **Nhận diện thuốc thông minh:** Sử dụng Camera giá đỡ (Stand Camera) hoặc Camera điện thoại để chụp ảnh khay thuốc phân liều. Thuật toán phân tích hình thái học (Hu Moments) và biểu đồ màu sắc (HSV Color Histograms) đối chiếu ảnh khay thuốc thực tế với ảnh mẫu do con cái đã chia sẵn.
* **Khóa an toàn Kiosk (PIN Protection):** Ngăn ngừa người bệnh bấm nhầm vào cài đặt hệ thống; chỉ người chăm sóc có mã PIN bảo mật mới có thể mở khóa cấu hình.

### 3.2. Phân hệ Người chăm sóc & Gia đình (Caregiver Portal & Zalo App)
* **Giám sát từ xa liên tục:** Con cái xem được tiến độ uống thuốc của cha mẹ theo từng mốc giờ (Sáng - Trưa - Chiều - Tối) cùng tỷ lệ tuân thủ (Adherence Rate %).
* **Cảnh báo vi phạm cữ thuốc (Overdue Escalation):** Nếu sau 15 phút từ lúc phát chuông nhắc mà người bệnh chưa xác nhận, hệ thống tự động bắn tin nhắn cảnh báo có gắn cờ đỏ đến Zalo/Telegram của người nhà.
* **Hồ sơ chia sẻ khi đi khám (Visit Share QR):** Tạo trang web tóm tắt lịch sử dùng thuốc và các triệu chứng đã ghi nhận trong 30 ngày qua dưới dạng mã QR bảo mật. Bác sĩ quét mã QR là có thể nắm bắt ngay tiền sử bệnh án mà không cần đăng nhập.
* **Tích hợp Zalo Tiện lợi:** Nhận tin nhắn thông báo chăm sóc sức khỏe chính thống qua Zalo OA/ZNS và tra cứu trực tiếp qua Zalo Mini App.

### 3.3. Phân hệ Điều phối Lâm sàng & Tổng đài AI Hậu phẫu (Clinical Triage)
* **Voicebot hỏi thăm tự động theo phác đồ y khoa:** Được cài đặt sẵn kịch bản chăm sóc theo ngày cho các ca phẫu thuật phổ biến:
  - Phẫu thuật Ngoại tổng quát (General Surgery 7 ngày).
  - Phẫu thuật Sản khoa / Mổ lấy thai (C-Section 7 ngày).
  - Phẫu thuật Nha khoa cấy ghép Implant (Dental 3 ngày).
* **Từ điển triệu chứng địa phương (Vietnamese Medical Lexicon):** Mô hình AI hiểu được cách diễn đạt dân dã của bệnh nhân ba miền (ví dụ: *"hâm hấp sốt"*, *"nóng hầm hập"*, *"rỉ nước vàng"*, *"đỏ lựng chân chỉ"*, *"đau nhói buốt"*...) và tự động chuẩn hóa về mã triệu chứng lâm sàng.
* **Bảng phân luồng ca bệnh (Triage Board):** Phân loại tự động các cuộc gọi thành 3 cấp độ:
  - **Khẩn cấp (High/Red):** Bệnh nhân báo triệu chứng cảnh báo (sốt cao, vết mổ bục chỉ, khó thở, đau ngực dữ dội). Kích hoạt chuông báo SLA điều dưỡng phải gọi lại trong vòng 15 phút.
  - **Cần theo dõi (Medium/Yellow):** Bệnh nhân không nghe máy nhiều lần, hoặc có triệu chứng nhẹ kéo dài.
  - **Ổn định (Low/Green):** Diễn biến bình thường theo đúng lộ trình hồi phục.

---

## 4. KIẾN TRÚC KỸ THUẬT & CÔNG NGHỆ ÁP DỤNG

### 4.1. Công nghệ sử dụng (Technology Stack)

| Tầng kiến trúc | Công nghệ lựa chọn | Lý do lựa chọn & Lợi thế kỹ thuật |
| :--- | :--- | :--- |
| **Frontend** | React 18, Vite, Tailwind CSS, TypeScript, Lucide Icons | Tốc độ tải trang siêu nhanh, cấu trúc module rõ ràng, Type-safe cho bảng Triage lâm sàng. Hỗ trợ PWA & đóng gói ứng dụng di động qua Capacitor. |
| **Backend API** | Python 3.11, FastAPI, Pydantic v2 | Hiệu năng xử lý bất đồng bộ (asyncio) vượt trội, tự động sinh chuẩn OpenAPI/Swagger docs, độ tin cậy cao trong y tế. |
| **Database & ORM** | PostgreSQL / SQLite (WAL Mode), SQLAlchemy, Alembic | Kiểm soát chặt chẽ quan hệ dữ liệu, cơ chế khóa ngoại toàn vẹn, hỗ trợ migrations tự động và chỉ mục tổng hợp (Composite Indexes). |
| **Voice & Speech** | Microsoft Edge-TTS, Groq Whisper (STT) | Giọng đọc tiếng Việt tự nhiên nhất hiện nay, tốc độ chuyển đổi giọng nói thành văn bản siêu tốc (< 1s) với chi phí tối ưu. |
| **Computer Vision** | OpenCV (Python), NumPy | Thuật toán đối chiếu hình thái & không gian màu HSV nhẹ, chạy trực tiếp trên máy chủ không phụ thuộc GPU đắt đỏ, đảm bảo tính tức thời. |
| **AI / Large Language Model** | Groq (`openai/gpt-oss-20b`) / OpenAI / Cohere failover | Khả năng suy luận ngữ cảnh y tế nhanh, trích xuất thực thể có cấu trúc JSON chính xác, hỗ trợ cơ chế chuyển đổi dự phòng (Graceful Degradation). |
| **Real-time & Telephony** | WebSockets (In-process Manager), APScheduler, Webhooks | Đẩy thông tin nhắc nhở tức thì xuống thiết bị Kiosk, cơ chế Reconnect Replay bảo đảm không thất lạc thông báo. |
| **Bảo mật & Phân quyền** | JWT, Passlib (Bcrypt), RBAC Policy, Security Middleware | Phân tách quyền nghiêm ngặt giữa Bệnh nhân (Elder), Người nhà (Caregiver), Nhân viên y tế (Clinician) và Quản trị viên (Admin). |

---

## 5. KẾ HOẠCH TRIỂN KHAI & LỘ TRÌNH PHÁT TRIỂN (ROADMAP)

Dự án được phân chia thành 4 giai đoạn chiến lược trong vòng 12 tháng:

```mermaid
flowchart LR
    M1["GIAI ĐOẠN 1 (Đã hoàn thành)<br>Nghiên cứu & Hoàn thiện Core Engine<br><i>Audit 100 ca kiểm thử an toàn</i>"]
    M2["GIAI ĐOẠN 2 (Tháng 1 - 3)<br>Thử nghiệm Lâm sàng (Pilot)<br><i>50 - 100 bệnh nhân & 2 khoa phòng</i>"]
    M3["GIAI ĐOẠN 3 (Tháng 4 - 6)<br>Tích hợp Viễn thông & Mobile Native<br><i>Voice call nhà mạng, App Store/CH Play</i>"]
    M4["GIAI ĐOẠN 4 (Tháng 7 - 12)<br>Thương mại hóa & Chứng nhận Y tế<br><i>Mở rộng B2B Bệnh viện & B2C Gia đình</i>"]

    M1 --> M2 --> M3 --> M4
```

### Chi tiết từng giai đoạn:

#### Giai đoạn 1: Nghiên cứu, Phát triển & Hoàn thiện Lõi An toàn (ĐÃ HOÀN THÀNH)
* Xây dựng trọn vẹn kiến trúc Backend (FastAPI) và Frontend (React + Vite).
* Hoàn thiện phân hệ Kiosk, phân hệ Người chăm sóc, và Bảng Triage lâm sàng.
* Thực hiện rà soát an ninh và vượt qua **hơn 437 bài kiểm thử đơn vị & tích hợp**, giải quyết triệt để các bài toán khó về chống giả mạo quyền, nhật ký bất biến và chỉ mục cơ sở dữ liệu tốc độ cao.

#### Giai đoạn 2: Thử nghiệm Pilot Thực địa (Tháng 1 – Tháng 3)
* **Quy mô:** Triển khai thử nghiệm tại 1–2 cơ sở y tế (Khoa Lão khoa hoặc Ngoại tổng quát) và 50 hộ gia đình có người cao tuổi sống tại đô thị.
* **Nội dung:**
  - Bố trí máy tính bảng Kiosk tại nhà người bệnh hoặc cài đặt ứng dụng web trên điện thoại có kết nối 4G/5G.
  - Kiểm thử khả năng nhận dạng thuốc thực tế trong điều kiện ánh sáng gia đình Việt Nam.
  - Thu thập phản hồi về độ nhạy của Voicebot và tinh chỉnh từ điển phương ngữ tiếng Việt.
* **Mục tiêu đạt được:** Tỷ lệ tuân thủ dùng thuốc đạt > 85%, tỷ lệ hài lòng của gia đình đạt > 90%.

#### Giai đoạn 3: Tích hợp Viễn thông Quốc gia & Đóng gói Ứng dụng Di động (Tháng 4 – Tháng 6)
* **Tích hợp Voice SIP Trunking:** Liên kết với hạ tầng viễn thông (Stringee / Viettel / VNPT) để Voicebot có thể trực tiếp thực hiện cuộc gọi viễn thông (PSTN Call) đến điện thoại "cục gạch" của người cao tuổi mà không bắt buộc phải có Internet.
* **Đóng gói Native Mobile App:** Xuất bản ứng dụng chính thức lên Google Play Store và Apple App Store (sử dụng Capacitor).
* **Kết nối Thiết bị Ngoại vi (IoT):** Nghiên cứu tích hợp Bluetooth (BLE) với máy đo huyết áp Omron và máy đo đường huyết để tự động cập nhật chỉ số sinh tồn (Vitals).

#### Giai đoạn 4: Quy chuẩn Hóa, Chứng nhận Pháp lý & Mở rộng (Tháng 7 – Tháng 12)
* Hoàn thiện hồ sơ tuân thủ theo **Nghị định 13/2023/NĐ-CP** về Bảo vệ dữ liệu cá nhân y tế và định hướng tiêu chuẩn bảo mật y tế HIPAA/HL7 FHIR.
* Mở rộng hợp tác thương mại với các hệ thống bệnh viện đa khoa, chuỗi phòng khám và viện dưỡng lão (mô hình B2B).
* Phát hành gói dịch vụ cá nhân cao cấp cho người chăm sóc gia đình (mô hình B2C Subscription).

---

## 6. MÔ HÌNH KINH DOANH & PHÂN TÍCH TÀI CHÍNH (BUSINESS MODEL)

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

### Dự toán ngân sách triển khai giai đoạn Pilot (Ước tính)

| Hạng mục chi phí | Nội dung chi tiết | Dự toán (VNĐ) |
| :--- | :--- | :---: |
| **Hạ tầng Cloud & Server** | VPS máy chủ Cloud (PostgreSQL, FastAPI, Docker), Băng thông & Cloudflare Tunnel an toàn | 25.000.000 |
| **Chi phí API & AI Inference** | Phí thoại Edge-TTS, Groq/Whisper STT, LLM tokens, Zalo ZNS messaging | 20.000.000 |
| **Phần cứng thử nghiệm Pilot** | 10 máy tính bảng Android màn hình 10-inch + Giá đỡ camera chuyên dụng cho Kiosk thử nghiệm | 45.000.000 |
| **Kỹ thuật & Vận hành** | 2 Kỹ sư phần mềm (Fullstack/AI) + 1 Điều phối viên y tế giám sát lâm sàng | 90.000.000 |
| **Dự phòng & Nghiên cứu người dùng** | Khảo sát người dùng cao tuổi, quà tặng tri ân bệnh nhân tham gia thử nghiệm | 20.000.000 |
| **TỔNG CỘNG DỰ TOÁN PILOT** | *(Thời gian triển khai: 3 tháng)* | **200.000.000 VNĐ** |

---

## 7. QUẢN TRỊ RỦI RO & PHƯƠNG ÁN GIẢM THIỂU

| Loại rủi ro | Mức độ | Khả năng xảy ra | Phương án phòng ngừa & Xử lý kỹ thuật |
| :--- | :---: | :---: | :--- |
| **1. Sai lệch thông tin do AI ảo giác (Hallucination)** | **Rất cao** | Thấp | **Bộ lọc an toàn độc lập (Safety Rule Engine):** AI bị tước quyền tự đưa ra phác đồ y khoa; mọi câu trả lời được kiểm duyệt bằng rule-base y tế trước khi hiển thị/đọc cho bệnh nhân. |
| **2. Người bệnh quên điện thoại hoặc cúp máy** | **Trung bình** | Cao | **Cơ chế Overdue Escalation:** Nếu người bệnh không phản hồi sau cuộc gọi/thông báo trong 15 phút, hệ thống tự động báo động qua Telegram/Zalo cho con cái hoặc điều dưỡng trực. |
| **3. Ảnh thuốc mờ hoặc điều kiện ánh sáng kém** | **Trung bình** | Trung bình | **Nguyên tắc No-Guess:** Khi độ tin cậy < 75%, hệ thống tuyệt đối không chấp nhận mà gắn cờ `LOW_CONFIDENCE`, yêu cầu chụp lại hoặc chuyển ảnh về app người chăm sóc để thẩm định mắt thường. |
| **4. Rủi ro rò rỉ dữ liệu y tế nhạy cảm** | **Cao** | Thấp | Mã hóa chuẩn AES-256 đối với thông tin danh tính; áp dụng RBAC phân quyền chặt chẽ; mã QR Visit Share sử dụng URL fragment (không để lộ access token trong log máy chủ). |
| **5. Gián đoạn kết nối mạng Internet** | **Trung bình** | Trung bình | Kiến trúc Kiosk lưu cache cục bộ các câu thoại quan trọng; cơ chế *Durable Reminder Delivery* tự động phát lại (replay) thông báo nhắc ngay khi thiết bị kết nối lại mạng. |

---

## 8. CHỈ SỐ ĐO LƯỜNG HIỆU QUẢ (KEY PERFORMANCE INDICATORS - KPIS)

Dự án sẽ được đánh giá hiệu quả dựa trên các chỉ số định lượng cụ thể:

1. **Tỷ lệ tuân thủ dùng thuốc (Adherence Rate):** Nâng cao tỷ lệ uống thuốc đúng giờ từ mức trung bình ~50% lên **≥ 88%** ở nhóm bệnh nhân sử dụng hệ thống.
2. **Độ nhạy phát hiện triệu chứng nguy hiểm (Red-Flag Sensitivity):** Đạt **100%** đối với các triệu chứng cấp cứu định sẵn (đau thắt ngực, khó thở dữ dội, vết mổ bục mép) được chuyển luồng cấp cứu trong < 3 phút.
3. **Độ trễ phản hồi giọng nói (Voice Latency):** Phản hồi hội thoại tiếng Việt trong thời gian **< 800ms**, tạo cảm giác đàm thoại tự nhiên cho người lớn tuổi.
4. **Mức độ an tâm của người chăm sóc (Caregiver Peace-of-Mind Score):** Đạt điểm hài lòng CSAT **≥ 4.5/5.0**.
5. **Tiết kiệm thời gian cho nhân viên y tế:** Giảm **70%** thời gian gọi điện thoại thủ công để rà soát tình trạng sau xuất viện của bệnh nhân.

---

## 9. ĐỀ XUẤT HỢP TÁC & KẾT LUẬN

**MediGuard AI** không chỉ là một ứng dụng nhắc thuốc đơn thuần mà là một **hạ tầng hỗ trợ chăm sóc sức khỏe gia đình và kết nối y tế thông minh**, đặt sự an toàn của người bệnh làm trọng tâm cao nhất.

Dự án đã hoàn thành toàn bộ nền tảng công nghệ lõi, vượt qua các đợt kiểm thử khắt khe về độ ổn định và an ninh bảo mật. Việc triển khai giai đoạn Thử nghiệm Lâm sàng (Pilot) là bước đi bản lề tiếp theo để đưa giải pháp vào ứng dụng thực tiễn, tạo ra giá trị nhân văn sâu sắc cho cộng đồng người cao tuổi và nền y tế Việt Nam.

Chúng tôi trân trọng kính đề xuất:
1. **Phê duyệt triển khai Thử nghiệm Lâm sàng (Pilot)** tại cơ sở y tế đối tác trong thời gian 3 tháng.
2. **Phối hợp thành lập Hội đồng Đánh giá Y khoa** để tinh chỉnh thêm các phác đồ chăm sóc chuyên khoa.
3. **Bố trí nguồn kinh phí hỗ trợ ban đầu** theo kế hoạch ngân sách đã đề xuất.
