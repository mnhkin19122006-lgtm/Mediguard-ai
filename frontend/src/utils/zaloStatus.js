export function zaloMessageStatus(status) {
  return {
    SENT: 'Zalo đã chấp nhận gửi; chưa xác nhận đã nhận',
    PENDING: 'Đang xử lý yêu cầu gửi',
    NOT_SENT: 'Chưa gửi',
    FAILED: 'Gửi thất bại',
    UNKNOWN: 'Chưa xác định kết quả gửi; kiểm tra trước khi gửi lại',
    UNVERIFIED: 'Chưa xác minh kết quả gửi trước đây',
    DEMO: 'Dữ liệu minh họa',
  }[status] || 'Chưa xác minh trạng thái gửi';
}

export function zaloConfigStatus(config) {
  return config?.status === 'configured'
    ? 'Đã cấu hình • Chưa xác minh kết nối'
    : config?.status === 'not_configured'
      ? 'Chưa cấu hình kết nối Zalo'
      : 'Chưa lấy được trạng thái Zalo';
}
