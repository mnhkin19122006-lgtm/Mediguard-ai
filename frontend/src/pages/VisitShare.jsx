import React, { useEffect, useRef, useState } from 'react';
import { createVisitShare, getVisitShare, getVisitShareQR, listVisitShares, revokeVisitShare } from '../services/api';
import { buildVisitShareLink } from '../utils/visitShareLink';

const inputClass = 'w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500';

function visitLink(token) {
  return buildVisitShareLink(token, import.meta.env?.VITE_PUBLIC_APP_URL, window.location.origin);
}

export function VisitShareCreator({ elderId }) {
  const currentElder = useRef(elderId);
  currentElder.current = elderId;
  const [form, setForm] = useState({ reason: '', symptom_details: '', medical_history: '', allergies: '', notes: '' });
  const [share, setShare] = useState(null);
  const [qr, setQr] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [previous, setPrevious] = useState([]);
  const url = share ? visitLink(share.token) : '';
  const localAddress = url.startsWith('http://localhost/') || url.startsWith('http://127.0.0.1/');

  useEffect(() => {
    currentElder.current = elderId;
    return () => { currentElder.current = null; };
  }, [elderId]);
  useEffect(() => () => { if (qr) URL.revokeObjectURL(qr); }, [qr]);
  useEffect(() => {
    let active = true;
    setShare(null); setQr(''); setError(''); setPrevious([]); setBusy(false);
    setForm({ reason: '', symptom_details: '', medical_history: '', allergies: '', notes: '' });
    if (elderId) listVisitShares(elderId).then(items => setPrevious(current => {
      if (!active) return current;
      const known = new Set(current.map(item => item.id));
      return [...current, ...items.filter(item => !known.has(item.id))];
    })).catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [elderId]);

  const retryQR = async () => {
    if (!share) return;
    setBusy(true); setError('');
    try {
      const imageUrl = await getVisitShareQR(share.token, visitLink(share.token));
      if (currentElder.current === elderId) setQr(imageUrl);
      else URL.revokeObjectURL(imageUrl);
    } catch (err) { if (currentElder.current === elderId) setError(err.message); }
    finally { if (currentElder.current === elderId) setBusy(false); }
  };

  const submit = async (event) => {
    event.preventDefault();
    setError(''); setBusy(true); setShare(null); setQr('');
    try {
      visitLink('check');
      const created = await createVisitShare({ elder_id: elderId, ...form });
      if (currentElder.current !== elderId) return;
      const link = visitLink(created.token);
      setShare(created);
      setPrevious(items => [{ ...created, reason: form.reason, active: true }, ...items]);
      const imageUrl = await getVisitShareQR(created.token, link);
      if (currentElder.current === elderId) setQr(imageUrl);
      else URL.revokeObjectURL(imageUrl);
    } catch (err) { if (currentElder.current === elderId) setError(err instanceof TypeError ? 'Địa chỉ chia sẻ hồ sơ không hợp lệ.' : err.message); }
    finally { if (currentElder.current === elderId) setBusy(false); }
  };

  const revokePrevious = async (id) => {
    setBusy(true); setError('');
    try {
      await revokeVisitShare(id);
      if (currentElder.current !== elderId) return;
      setPrevious(items => items.map(item => item.id === id ? { ...item, active: false } : item));
      if (share?.id === id) { setShare(null); setQr(''); }
    } catch (err) { if (currentElder.current === elderId) setError(err.message); }
    finally { if (currentElder.current === elderId) setBusy(false); }
  };

  return <section className="mx-auto max-w-2xl rounded-2xl bg-white p-5 shadow-sm dark:bg-slate-900 dark:text-white sm:p-8">
    <h1 className="text-2xl font-bold">Hồ sơ đi khám qua QR</h1>
    <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">Nhập tình trạng hiện tại. Bác sĩ quét mã để xem bản tóm tắt triệu chứng và thuốc đang dùng.</p>
    <p className="mt-2 text-sm text-amber-700 dark:text-amber-300">Hồ sơ là bản chụp lúc tạo mã. Nếu triệu chứng hoặc thuốc thay đổi, hãy tạo mã mới.</p>
    {!elderId ? <p className="mt-6 rounded-xl bg-amber-50 p-4 text-amber-800">Vui lòng chọn hồ sơ người bệnh trước.</p> : <>
      <form onSubmit={submit} className="mt-6 space-y-4">
        {[
          ['reason', 'Lý do đi khám *', 'Ví dụ: Đau ngực từ sáng nay'],
          ['symptom_details', 'Triệu chứng và thời điểm bắt đầu', 'Mô tả triệu chứng, mức độ, thời gian xuất hiện'],
          ['medical_history', 'Bệnh nền / tiền sử', 'Các bệnh đã được chẩn đoán'],
          ['allergies', 'Dị ứng đã biết', 'Nếu chưa rõ, ghi “Chưa rõ”'],
          ['notes', 'Thông tin thêm cho bác sĩ', 'Kết quả đo tại nhà hoặc điều cần lưu ý']
        ].map(([key, label, placeholder]) => <label key={key} className="block text-sm font-medium">{label}
          <textarea className={`${inputClass} mt-1`} rows={key === 'reason' ? 2 : 3} required={key === 'reason'} maxLength={key === 'reason' ? 500 : key === 'allergies' ? 1000 : 3000} placeholder={placeholder} value={form[key]} onChange={e => setForm({ ...form, [key]: e.target.value })} />
        </label>)}
        <button type="submit" disabled={busy} className="rounded-xl bg-teal-700 px-5 py-3 font-semibold text-white disabled:opacity-50">{busy ? 'Đang tạo...' : 'Tạo mã QR đi khám'}</button>
      </form>
      {error && <p role="alert" className="mt-4 text-red-700">{error}</p>}
      {share && <div className="mt-6 rounded-2xl border border-teal-300 p-5 text-center">
        <h2 className="text-lg font-bold">Mã QR cho lần khám này</h2>
        {qr && <img src={qr} alt="Mã QR mở hồ sơ đi khám" className="mx-auto my-4 h-56 w-56 bg-white p-2" />}
        {!qr && <button type="button" onClick={retryQR} disabled={busy} className="my-4 rounded-xl border border-teal-700 px-4 py-2 text-teal-700 disabled:opacity-50">{busy ? 'Đang tạo lại...' : 'Thử tạo lại mã QR'}</button>}
        <p className="text-sm">Hết hạn: {new Date(share.expires_at).toLocaleString('vi-VN')}</p>
        <p className="mt-1 text-xs text-slate-500">Ai có mã này đều có thể xem hồ sơ đến khi hết hạn hoặc bị thu hồi.</p>
        {localAddress && <p className="mt-2 text-sm font-medium text-amber-700">Đây là địa chỉ thử nghiệm trên máy này. Để bác sĩ mở trên điện thoại khác, hãy dùng địa chỉ HTTPS công khai.</p>}
        <a href={url} target="_blank" rel="noopener noreferrer" className="mt-3 block break-all text-sm text-teal-700 underline">Mở liên kết hồ sơ</a>
        <button type="button" onClick={() => revokePrevious(share.id)} disabled={busy} className="mt-4 rounded-xl border border-red-500 px-4 py-2 text-red-700 disabled:opacity-50">Thu hồi mã QR</button>
      </div>}
      {previous.length > 0 && <section className="mt-7"><h2 className="font-bold">Các mã đã tạo</h2><ul className="mt-2 space-y-2">{previous.map(item => <li key={item.id} className="flex items-center justify-between gap-3 rounded-xl border p-3 text-sm"><span className="min-w-0 break-words">{item.reason} · {item.active ? 'Còn hiệu lực' : 'Đã hết hạn/thu hồi'}</span>{item.active && <button type="button" disabled={busy} onClick={() => revokePrevious(item.id)} className="shrink-0 text-red-700 underline disabled:opacity-50">Thu hồi</button>}</li>)}</ul></section>}
    </>}
  </section>;
}

export function PublicVisitShare({ token }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    setData(null); setError('');
    getVisitShare(token).then(value => { if (active) setData(value); }).catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [token]);

  return <main className="min-h-screen bg-slate-50 p-4 text-slate-900 sm:p-8">
    <article className="mx-auto max-w-3xl rounded-2xl bg-white p-5 shadow-sm sm:p-8">
      <h1 className="text-2xl font-bold">Hồ sơ đi khám</h1>
      {error ? <p role="alert" className="mt-6 text-red-700">{error}</p> : !data ? <p className="mt-6">Đang tải hồ sơ...</p> : <>
        <p className="mt-2 text-sm text-slate-500">Tạo lúc {new Date(data.created_at).toLocaleString('vi-VN')} · Hết hạn {new Date(data.expires_at).toLocaleString('vi-VN')}</p>
        <p className="mt-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">Thông tin được chụp tại thời điểm tạo mã và không tự cập nhật. Vui lòng xác minh trực tiếp với người bệnh.</p>
        <p className="mt-5 text-xl font-semibold">{data.patient_name}</p>
        <p className="mt-2 rounded-xl bg-teal-50 p-4"><strong>Lý do đi khám:</strong> {data.reason}</p>
        {[
          ['Triệu chứng hiện tại', data.symptom_details], ['Bệnh nền / tiền sử', data.medical_history],
          ['Dị ứng đã biết', data.allergies], ['Thông tin thêm', data.notes]
        ].map(([label, value]) => <section key={label} className="mt-5"><h2 className="font-bold">{label}</h2><p className="mt-1 whitespace-pre-wrap">{value || 'Chưa cung cấp'}</p></section>)}
        <section className="mt-6"><h2 className="text-lg font-bold">20 triệu chứng ghi nhận gần nhất</h2>
          {data.symptoms.length ? <ul className="mt-2 space-y-2">{data.symptoms.map((item, index) => <li key={index} className="rounded-xl border p-3"><strong>{item.name}</strong> · {item.severity || 'Chưa rõ'} · {item.date} {item.time}<p className="whitespace-pre-wrap">{item.description}</p></li>)}</ul> : <p>Chưa có triệu chứng được ghi nhận.</p>}</section>
        <section className="mt-6"><h2 className="text-lg font-bold">Thuốc đang dùng</h2>
          {data.medications.length ? <ul className="mt-2 space-y-2">{data.medications.map((item, index) => <li key={index} className="rounded-xl border p-3"><strong>{item.name}</strong> · {item.dosage} · {item.time_period}<p>{item.instruction}</p></li>)}</ul> : <p>Chưa có thuốc đang dùng được ghi nhận.</p>}</section>
        <p className="mt-7 text-xs text-slate-500">Thông tin do người bệnh hoặc người chăm sóc cung cấp; bác sĩ cần xác minh khi khám.</p>
      </>}
    </article>
  </main>;
}
