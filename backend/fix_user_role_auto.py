import sqlite3
import os

def fix_roles_auto():
    db_path = None
    for root, dirs, files in os.walk("."):
        for file in files:
            if file.endswith(".db"):
                db_path = os.path.join(root, file)
                break
    
    if not db_path:
        print("❌ Không tìm thấy file database (.db)")
        return

    print(f"📂 Đang xử lý DB: {db_path}")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # 1. Tìm các user có dấu hiệu là người quản lý/chăm sóc
        keywords = ['admin', 'caregiver', 'quanly', 'quantri', 'anh_nam']
        cursor.execute("SELECT id, username, role FROM users")
        users = cursor.fetchall()
        
        updated_count = 0
        for u_id, u_name, u_role in users:
            if any(kw in u_name.lower() for kw in keywords) or u_role != 'CAREGIVER':
                # Nếu là ADMIN thì giữ nguyên, nếu là ELDER mà có tên quản lý thì chuyển sang CAREGIVER
                if u_role == 'ADMIN':
                    continue
                
                cursor.execute("UPDATE users SET role = 'CAREGIVER' WHERE id = ?", (u_id,))
                updated_count += 1
        
        # 2. Đảm bảo tất cả CAREGIVER đều được liên kết với tất cả ELDER để test cho mượt
        cursor.execute("SELECT id FROM users WHERE role = 'CAREGIVER'")
        cg_ids = [row[0] for row in cursor.fetchall()]
        
        cursor.execute("SELECT id FROM users WHERE role = 'ELDER'")
        elder_ids = [row[0] for row in cursor.fetchall()]
        
        links_added = 0
        for cg_id in cg_ids:
            for e_id in elder_ids:
                cursor.execute(
                    "INSERT OR IGNORE INTO caregiver_elder_link (caregiver_id, elder_id) VALUES (?, ?)",
                    (cg_id, e_id)
                )
                links_added += 1
        
        conn.commit()
        print(f"✅ Đã cập nhật {updated_count} users thành CAREGIVER.")
        print(f"✅ Đã tạo/cập nhật {links_added} liên kết quản lý.")
        print("\n⚠️ QUAN TRỌNG: Bạn PHẢI ĐĂNG XUẤT và ĐĂNG NHẬP lại trên App để token được cập nhật vai trò mới!")

    except Exception as e:
        print(f"❌ Lỗi: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    fix_roles_auto()
