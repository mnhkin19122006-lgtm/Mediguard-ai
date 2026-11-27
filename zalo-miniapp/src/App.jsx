import React, { useEffect, useMemo, useState } from 'react';
import { configuredApiBase, createApiClient } from './api.js';

const statusText = {
  SENT: 'Zalo đã chấp nhận gửi; chưa xác nhận đã nhận',
  FAILED: 'Gửi thất bại',
  NOT_SENT: 'Chưa gửi',
  UNKNOWN: 'Chưa xác định kết quả gửi',
  UNVERIFIED: 'Tin cũ chưa xác minh kết quả gửi',
  PENDING: 'Đang xử lý',
};

export default function App() {
  const [session, setSession] = useState(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [elders, setElders] = useState([]);
  const [elderId, setElderId] = useState('');
  const [schedules, setSchedules] = useState([]);
  const [messages, setMessages] = useState([]);
  const [scheduleError, setScheduleError] = useState('');
  const [messageError, setMessageError] = useState('');
  const [config, setConfig] = useState(null);
  const [tab, setTab] = useState('schedules');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const api = useMemo(() => {
    try { return createApiClient(configuredApiBase); }
    catch { return null; }
  }, []);

  const signOut = () => {
    setSession(null);
    setPassword('');
    setElders([]);
    setElderId('');
    setSchedules([]);
    setMessages([]);
    setScheduleError('');
    setMessageError('');
  };

  const signIn = async (event) => {
    event.preventDefault();
    if (!api) return;
    setBusy(true);
    setError('');
    try {
      const result = await api.login(username.trim(), password);
      if (!['CAREGIVER', 'ADMIN'].includes(result.role)) {
        setError('Cần tài khoản người chăm sóc hoặc quản trị viên.');
        return;
      }
      setPassword('');
      setSession({ token: result.access_token, name: result.full_name });
    } catch (err) {
      setError(err.message || 'Không thể đăng nhập.');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!session || !api) return;
    let cancelled = false;
    setBusy(true);
    setError('');
    Promise.all([api.elders(session.token), api.zaloConfig()])
      .then(([list, zalo]) => {
        if (cancelled) return;
        setElders(list);
        setConfig(zalo);
        setElderId(list.length === 1 ? String(list[0].id) : '');
      })
      .catch((err) => {
        if (cancelled) return;
        if (err.status === 401) signOut();
        setError(err.message || 'Không thể tải hồ sơ.');
      })
      .finally(() => { if (!cancelled) setBusy(false); });
    return () => { cancelled = true; };
  }, [session, api]);

  const refresh = async () => {
    if (!session || !elderId || !api) return;
    setBusy(true);
    setError('');
    try {
      const [scheduleResult, messageResult] = await Promise.allSettled([
        api.schedules(session.token, elderId),
        api.messages(session.token, elderId),
      ]);
      if ([scheduleResult, messageResult].some((result) => result.status === 'rejected' && result.reason?.status === 401)) {
        signOut();
        return;
      }
      setSchedules(scheduleResult.status === 'fulfilled' ? scheduleResult.value : []);
      setMessages(messageResult.status === 'fulfilled' ? messageResult.value : []);
      setScheduleError(scheduleResult.status === 'rejected' ? scheduleResult.reason.message : '');
      setMessageError(messageResult.status === 'rejected' ? messageResult.reason.message : '');
    } catch (err) {
      if (err.status === 401) signOut();
      setError(err.message || 'Không thể tải dữ liệu.');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    setSchedules([]);
    setMessages([]);
    setScheduleError('');
    setMessageError('');
    if (session && elderId) refresh();
  }, [session, elderId]);

  return <main className="app">
    <header className="header">
      <div><small>MEDIGUARD AI · ZALO MINI APP</small><h1>Chăm sóc người thân</h1></div>
      {session && <button className="quiet" onClick={signOut}>Đăng xuất</button>}
    </header>

    {!api && <section className="card error">Chưa cấu hình URL API HTTPS cho Mini App. Xem README của dự án.</section>}
    {error && <section className="card error" role="alert">{error}</section>}

    {!session ? <section className="card">
      <h2>Đăng nhập người chăm sóc</h2>
      <p>Dùng tài khoản MediGuard đã được liên kết với hồ sơ người cao tuổi. Phiên đăng nhập chỉ lưu trong bộ nhớ Mini App.</p>
      <form onSubmit={signIn} className="form">
        <label>Tên đăng nhập<input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required /></label>
        <label>Mật khẩu<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
        <button disabled={busy || !api}>{busy ? 'Đang đăng nhập...' : 'Đăng nhập'}</button>
      </form>
    </section> : <>
      <section className="card">
        <div className="row"><strong>Xin chào, {session.name}</strong><button className="quiet" onClick={refresh} disabled={busy || !elderId}>Làm mới</button></div>
        <label>Hồ sơ người cao tuổi
          <select value={elderId} onChange={(e) => setElderId(e.target.value)}>
            <option value="">Chọn hồ sơ</option>
            {elders.map((elder) => <option key={elder.id} value={elder.id}>{elder.full_name}</option>)}
          </select>
        </label>
        {elders.length === 0 && !busy && <p>Chưa có hồ sơ người cao tuổi được liên kết.</p>}
        <p className="muted">Zalo OA: {config?.status === 'configured' ? 'Đã cấu hình, chưa xác minh kết nối' : 'Chưa cấu hình gửi tin'}</p>
      </section>
      <nav className="tabs" aria-label="Nội dung">
        <button className={tab === 'schedules' ? 'active' : ''} onClick={() => setTab('schedules')}>Lịch thuốc</button>
        <button className={tab === 'messages' ? 'active' : ''} onClick={() => setTab('messages')}>Tin Zalo OA</button>
      </nav>
      {tab === 'schedules' ? <section className="card">
        <h2>Lịch nhắc thuốc</h2>
        {!elderId ? <p>Chọn hồ sơ để xem lịch.</p> : busy ? <p>Đang tải...</p> : scheduleError ? <p className="error-text">{scheduleError}</p> : schedules.length === 0 ? <p>Chưa có lịch nhắc.</p> :
          schedules.map((item) => <article key={item.id} className="item">
            <strong>{item.time_period} · {item.target_time}</strong>
            <p>{item.notes || 'Không có lời dặn thêm'}</p>
            <small>{item.status?.user_responded ? 'Đã có xác nhận uống thuốc' : 'Chưa có xác nhận uống thuốc'}</small>
          </article>)}
      </section> : <section className="card">
        <h2>Báo cáo Zalo OA</h2>
        <p className="muted">Trạng thái SENT chỉ là Zalo chấp nhận gửi, không xác nhận người nhận đã đọc.</p>
        {!elderId ? <p>Chọn hồ sơ để xem tin.</p> : busy ? <p>Đang tải...</p> : messageError ? <p className="error-text">{messageError}</p> : messages.length === 0 ? <p>Chưa có báo cáo.</p> :
          messages.map((item) => <article key={item.id} className="item">
            <strong>{item.time_period || 'Báo cáo'} · {item.timestamp || ''}</strong>
            <p>{statusText[item.status] || 'Chưa xác minh trạng thái gửi'}</p>
            {item.error_detail && <small>{item.error_detail}</small>}
          </article>)}
      </section>}
    </>}
  </main>;
}
