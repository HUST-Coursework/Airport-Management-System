-- =====================================================================
-- Create_Admin_Account.sql — Bảng tài khoản Quản trị viên (Admin App)
--
-- Backend (FastAPI) tự tạo bảng này qua SQLAlchemy khi khởi động và seed
-- sẵn tài khoản mặc định  admin / admin123  nếu bảng còn rỗng.
-- File này chỉ để tham khảo schema / chạy tay nếu cần.
--
-- Mật khẩu KHÔNG lưu dạng thô — chỉ lưu chuỗi băm PBKDF2-HMAC-SHA256:
--   pbkdf2_sha256$<iterations>$<salt>$<hash>
-- Muốn thêm tài khoản, hãy băm mật khẩu bằng backend:
--   python -c "import auth; print(auth.hash_password('matkhau'))"
-- rồi INSERT chuỗi băm thu được.
-- =====================================================================

USE QuanLyBay;

CREATE TABLE IF NOT EXISTS QUAN_TRI_VIEN (
    Ten_dang_nhap VARCHAR(50)  PRIMARY KEY,
    Mat_khau_hash VARCHAR(255) NOT NULL,
    Ho_ten        NVARCHAR(100),
    Vai_tro       NVARCHAR(50) DEFAULT N'Quản trị viên',
    Ngay_tao      DATETIME     DEFAULT CURRENT_TIMESTAMP
);

-- Tài khoản mặc định (mật khẩu: admin123) — chỉ chèn nếu chưa tồn tại.
INSERT INTO QUAN_TRI_VIEN (Ten_dang_nhap, Mat_khau_hash, Ho_ten, Vai_tro)
SELECT 'admin',
       'pbkdf2_sha256$100000$0123456789abcdef0123456789abcdef$REPLACE_BANG_HASH_THUC_TE',
       N'Quản trị viên hệ thống', N'Super Admin'
WHERE NOT EXISTS (SELECT 1 FROM QUAN_TRI_VIEN WHERE Ten_dang_nhap = 'admin');
