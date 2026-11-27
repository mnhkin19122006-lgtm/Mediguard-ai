import { useRef, useState } from 'react';
import { reportSymptom } from '../../services/api';

const STATE_TEXT = {
  PENDING: 'Đã lưu yêu cầu. Cảnh báo đang chờ gửi.',
  SENDING: 'Đang gửi cảnh báo. Chưa xác nhận người chăm sóc đã nhận.',
  PROVIDER_ACCEPTED: 'Nhà cung cấp đã nhận yêu cầu cảnh báo. Chưa xác nhận người chăm sóc đã đọc.',
  FAILED: 'Gửi cảnh báo thất bại. Hãy gọi 115 hoặc người thân trực tiếp.',
  UNKNOWN: 'Chưa rõ kết quả gửi cảnh báo. Hãy gọi 115 hoặc người thân trực tiếp.',
  CAREGIVER_ACKNOWLEDGED: 'Người chăm sóc đã xác nhận xử lý.'
};

export default function ElderEmergencyTab({ currentUser, elderId }) {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState('');
  const requestId = useRef(null);
  const targetId = elderId || (currentUser?.role === 'ELDER' ? (currentUser.user_id || currentUser.id) : null);

  const requestHelp = async () => {
    if (busy || !targetId) return;
    if (!requestId.current) requestId.current = globalThis.crypto?.randomUUID?.() || `emergency-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    setBusy(true);
    setError('');
    setStatus('SENDING');
    try {
      const result = await reportSymptom(targetId, 'Yêu cầu cấp cứu khẩn cấp', 'Khẩn cấp', 'Người dùng yêu cầu hỗ trợ khẩn cấp.', 'Gửi từ màn hình khẩn cấp.', 'quick', requestId.current);
      setStatus(result.notification_status || 'UNKNOWN');
    } catch {
      // Keep this request ID for a safe retry; the backend deduplicates it.
      setStatus('UNKNOWN');
      setError('Không xác nhận được phản hồi từ máy chủ. Hãy gọi 115 hoặc người thân trực tiếp.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto flex w-full max-w-2xl flex-col gap-4 p-4 pb-8" aria-labelledby="emergency-title">
      <header className="rounded-2xl border-2 border-error bg-surface-container-low p-5">
        <h1 id="emergency-title" className="text-2xl font-black text-error">Trợ giúp khẩn cấp</h1>
        <p className="mt-2">Nếu đang nguy hiểm hoặc khó thở, hãy gọi cấp cứu ngay.</p>
      </header>

      <a href="tel:115" className="flex min-h-20 items-center justify-center rounded-2xl bg-error px-5 py-4 text-center text-xl font-black text-white focus-visible:outline focus-visible:outline-4">
        GỌI CẤP CỨU 115
      </a>
      <p className="text-sm">Nút gọi mở ứng dụng điện thoại. MediGuard không biết cuộc gọi đã được thực hiện hay có người trả lời.</p>

      <section className="flex flex-col gap-3 rounded-2xl border bg-surface-container-lowest p-5">
        <h2 className="text-lg font-bold">Báo người chăm sóc qua MediGuard</h2>
        <p>Yêu cầu sẽ được ghi nhận và gửi theo trạng thái hệ thống. Không tự động chia sẻ vị trí hoặc hồ sơ y tế.</p>
        <button type="button" onClick={requestHelp} disabled={busy || !targetId} aria-busy={busy} className="min-h-16 rounded-xl bg-primary px-4 py-3 text-lg font-bold text-on-primary disabled:cursor-not-allowed disabled:opacity-60">
          {busy ? 'Đang gửi yêu cầu…' : 'Gửi yêu cầu trợ giúp'}
        </button>
        {!targetId && <p role="alert">Không xác định được hồ sơ. Hãy gọi 115 trực tiếp.</p>}
        {status && <p role="status" aria-live="polite">{STATE_TEXT[status] || STATE_TEXT.UNKNOWN}</p>}
        {error && <p role="alert">{error}</p>}
      </section>

      <section className="rounded-2xl border bg-surface-container-low p-5">
        <h2 className="font-bold">Liên hệ người thân</h2>
        {currentUser?.phone_number ? (
          <a className="mt-2 inline-flex min-h-14 items-center rounded-xl border px-4 font-bold" href={`tel:${currentUser.phone_number}`}>Gọi số điện thoại trong hồ sơ: {currentUser.phone_number}</a>
        ) : <p className="mt-2">Chưa có số điện thoại liên hệ trong hồ sơ. Hãy gọi 115 trực tiếp nếu khẩn cấp.</p>}
      </section>
      <p className="text-sm">Chưa có danh sách liên hệ khẩn cấp đã xác minh. Không có vị trí hoặc bệnh án nào được gửi khi gọi điện.</p>
    </main>
  );
}
