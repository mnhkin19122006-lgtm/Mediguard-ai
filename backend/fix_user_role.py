import sqlite3
from app.config import STORAGE_DIR # Giả sử DB nằm trong folder storage hoặc root

def fix_roles():
    # Tìm đường dẫn DB. Thường là backend/app/database.db hoặc tương tự
    # Tôi sẽ thử tìm file .db trong thư mục backend
    import os
    db_path = None
    for root, dirs, files in os.walk("."):
        for file in files:
            if file.endswith(".db"):
                db_path = os.path.join(root, file)
                break
    
    if not db_path:
        print("❌ Không tìm thấy file database (.db). Vui lòng kiểm tra lại đường dẫn.")
        return

    print(f"📂 Đang kết nối tới DB: {db_path}")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # 1. Lấy danh sách tất cả user để bạn dễ chọn
        cursor.execute("SELECT id, username, role FROM users")
        users = cursor.fetchall()
        print("\n--- Danh sách User hiện tại ---")
        for u in users:
            print(f"ID: {u[0]} | Username: {u[1]} | Role: {u[2]}")
        print("------------------------------\n")

        target_user = input("Nhập Username bạn muốn chuyển sang CAREGIVER: ").strip()
        
        # 2. Cập nhật Role
        cursor.execute("UPDATE users SET role = 'CAREGIVER' WHERE username = ?", (target_user,))
        if cursor.rowcount == 0:
            print(f"❌ Không tìm thấy user '{target_user}'")
            return
        
        # 3. Lấy ID của user vừa sửa và tất cả ELDER
        cursor.execute("SELECT id FROM users WHERE username = ?", (target_user,))
        cg_id = cursor.fetchone()[0]
        
        cursor.execute("SELECT id FROM users WHERE role = 'ELDER'")
        elders = [row[0] for row in cursor.fetchall()]
        
        # 4. Liên kết tất cả Elder vào Caregiver này để có quyền xác nhận
        for e_id in elders:
            cursor.execute(
                "INSERT OR IGNORE INTO caregiver_elder_link (caregiver_id, elder_id) VALUES (?, ?)",
                (cg_id, e_id)
            )
        
        conn.commit()
        print(f"✅ Đã chuyển {target_user} sang CAREGIVER và liên kết với {len(elders)} người cao tuổi.")
        print("🚀 Bây giờ hãy ĐĂNG XUẤT và ĐĂNG NHẬP lại trên App để cập nhật Token mới!")

    except Exception as e:
        print(f"❌ Lỗi: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    fix_roles()
