/**
 * Tiện ích chuẩn hóa danh xưng và tên gọi người cao tuổi từ hồ sơ người cần theo dõi (Elder Profile).
 * 
 * Hỗ trợ các định dạng tên thực tế:
 * - "Bác Nguyễn Văn Ba (72 tuổi)" -> honorific: "Bác", callingName: "Ba", salutation: "Bác Ba", fullName: "Bác Nguyễn Văn Ba"
 * - "Bà Trần Thị Mai" -> honorific: "Bà", callingName: "Mai", salutation: "Bà Mai", fullName: "Bà Trần Thị Mai"
 * - "Ông Nguyễn Văn Tư" -> honorific: "Ông", callingName: "Tư", salutation: "Ông Tư", fullName: "Ông Nguyễn Văn Tư"
 * - "Cụ Lê Thị Bảy" -> honorific: "Cụ", callingName: "Bảy", salutation: "Cụ Bảy", fullName: "Cụ Lê Thị Bảy"
 * - "Nguyễn Chí Hiếu" -> honorific: "Bác", callingName: "Hiếu", salutation: "Bác Hiếu", fullName: "Bác Nguyễn Chí Hiếu"
 * - "Nguyễn Văn A" -> honorific: "Bác", callingName: "A", salutation: "Bác A", fullName: "Bác Nguyễn Văn A"
 */

export function formatElderSalutation(profile) {
  const rawName = (profile?.full_name || '').trim();
  if (!rawName) {
    return {
      honorific: 'Bác',
      callingName: 'Bác',
      salutation: 'Bác',
      fullName: 'Bác'
    };
  }

  // 1. Loại bỏ các phần chú thích trong ngoặc đơn như "(72 tuổi)", "(bố)", "(mẹ)"
  const cleanedName = rawName.replace(/\s*\([^)]*\)/g, '').trim();

  // 2. Kiểm tra danh xưng tôn kính tiếng Việt ở đầu họ tên
  const honorificMatch = cleanedName.match(/^(Bác|Cụ|Ông|Bà|Chú|Cô)\b/i);
  const honorific = honorificMatch ? honorificMatch[1] : 'Bác';

  // 3. Tách phần tên sau danh xưng (nếu có)
  const nameWithoutHonorific = honorificMatch
    ? cleanedName.replace(/^(Bác|Cụ|Ông|Bà|Chú|Cô)\s+/i, '').trim()
    : cleanedName;

  // 4. Lấy từ cuối cùng làm tên gọi chính
  const nameParts = nameWithoutHonorific.split(/\s+/).filter(Boolean);
  const callingName = nameParts.length > 0 ? nameParts[nameParts.length - 1] : '';

  const salutation = callingName ? `${honorific} ${callingName}` : honorific;
  const fullName = honorificMatch ? cleanedName : `${honorific} ${cleanedName}`;

  return {
    honorific,
    callingName,
    salutation, // e.g. "Bác Ba", "Bà Mai", "Bác Hiếu"
    fullName    // e.g. "Bác Nguyễn Văn Ba", "Bà Trần Thị Mai"
  };
}
