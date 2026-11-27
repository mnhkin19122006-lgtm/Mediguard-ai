import React from 'react';

const legacyKey = 'mediguard_vitals_demo';
function getLegacyRecord() {
  try {
    const value = JSON.parse(localStorage.getItem(legacyKey) || 'null');
    return value && typeof value === 'object' ? value : null;
  } catch {
    return null;
  }
}

export default function ElderHealthVitalsTab() {
  const legacy = getLegacyRecord();
  return (
    <main className="flex w-full flex-col gap-4 px-4 pb-8 pt-4" aria-labelledby="vitals-title">
      <header className="rounded-2xl border border-outline-variant/30 bg-surface-container-low p-5 shadow-sm">
        <div className="flex items-center gap-3">
          <span aria-hidden="true" className="material-symbols-outlined text-[30px] text-primary">favorite</span>
          <div>
            <h1 id="vitals-title" className="text-xl font-bold text-on-surface">Chỉ số sức khỏe của Bác</h1>
            <p className="mt-1 text-sm text-on-surface-variant">Thiết bị đo chưa kết nối</p>
          </div>
        </div>
      </header>

      <section className="rounded-2xl border border-amber-400 bg-amber-50 p-5 text-amber-950" role="status">
        <h2 className="font-bold">Chưa có số đo đã xác minh</h2>
        <p className="mt-2">Ứng dụng chưa hỗ trợ kết nối máy đo hoặc lưu hồ sơ số đo. Không có chỉ số nào được tạo tự động.</p>
      </section>

      <div className="grid gap-3 sm:grid-cols-3" aria-label="Các loại số đo">
        {[
          ['Huyết áp', 'vital_signs', 'mmHg'],
          ['Đường huyết', 'water_drop', 'mmol/L'],
          ['Nhịp tim', 'cardiology', 'nhịp/phút']
        ].map(([label, icon, unit]) => (
          <section key={label} className="min-h-32 rounded-2xl border border-outline-variant/30 bg-surface-container-lowest p-4 shadow-sm">
            <div className="flex items-center gap-2 font-bold"><span aria-hidden="true" className="material-symbols-outlined text-primary">{icon}</span>{label}</div>
            <p className="mt-4 text-sm text-on-surface-variant">Chưa có số đo</p>
            <p className="text-xs text-outline">{unit}</p>
          </section>
        ))}
      </div>

      <button type="button" disabled aria-disabled="true" className="flex min-h-16 items-center gap-3 rounded-2xl border border-outline-variant/30 bg-surface-container-high px-4 py-3 text-left font-bold text-on-surface opacity-80">
        <span aria-hidden="true" className="material-symbols-outlined text-[28px]">sensors_off</span>
        <span>Đo Bluetooth — chưa khả dụng</span>
      </button>

      {legacy && (
        <aside className="rounded-xl border border-outline-variant/30 p-4 text-sm" aria-label="Dữ liệu cũ chưa xác minh">
          <h2 className="font-bold">Có dữ liệu cũ chưa xác minh</h2>
          <p className="mt-1">Một số dữ liệu cũ còn trên thiết bị. Nguồn và độ chính xác không xác định nên không hiển thị như số đo y tế. Dữ liệu này chưa bị xóa.</p>
        </aside>
      )}
      <p className="text-sm text-on-surface-variant">Màn hình này không đánh giá chỉ số là bình thường hoặc an toàn và không thay thế hướng dẫn của nhân viên y tế.</p>
    </main>
  );
}
