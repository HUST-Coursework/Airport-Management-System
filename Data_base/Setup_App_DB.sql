-- =====================================================================
-- Setup_App_DB.sql — Chuẩn bị Database QuanLyBay cho Booking App
--
-- Gồm 2 phần:
--   1. Tạo lại bảng HANH_KHACH & VE_MAY_BAY theo schema mới
--      (Create_Booking_Tables.sql). Hai bảng cũ đang rỗng nên drop an toàn.
--   2. Seed thêm chuyến bay cho 14 ngày tới: dữ liệu gốc (CB_data.csv)
--      chỉ có chuyến bay ngày 2015-01-01 nên app không bao giờ tìm thấy
--      chuyến trong tương lai. Script nhân bản lịch bay 2015-01-01 sang
--      14 ngày kế tiếp (giữ nguyên giờ bay & thời lượng).
--      Dữ liệu gốc 2015 KHÔNG bị sửa; muốn hoàn tác chỉ cần:
--      DELETE FROM CHUYEN_BAY WHERE Gio_di >= CURDATE();
-- =====================================================================

USE QuanLyBay;

-- ---------------------------------------------------------------------
-- PHẦN 1: Tạo lại bảng booking theo schema mới
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS HANH_LY;      -- bảng cũ rỗng (0 dòng), FK tới VE_MAY_BAY
DROP TABLE IF EXISTS VE_MAY_BAY;   -- bảng cũ rỗng (0 dòng)
DROP TABLE IF EXISTS HANH_KHACH;   -- bảng cũ rỗng (0 dòng)

-- 8. Hành khách
CREATE TABLE HANH_KHACH (
    ID_Hanh_Khach INT AUTO_INCREMENT PRIMARY KEY,
    Ho_ten NVARCHAR(100) NOT NULL,
    So_giay_to VARCHAR(50) NOT NULL UNIQUE, -- CCCD hoặc Passport
    Ngay_sinh DATE,
    Quoc_tich NVARCHAR(50),
    So_dien_thoai VARCHAR(20)
);

-- 9. Vé máy bay
CREATE TABLE VE_MAY_BAY (
    Ma_ve VARCHAR(20) PRIMARY KEY, -- Mã đặt chỗ PNR (VD: A8X2B9)
    ID_Hanh_Khach INT NOT NULL,
    ID_Chuyen_Bay INT NOT NULL,
    Gia_ve DECIMAL(10, 2) NOT NULL,
    Hang_ghe NVARCHAR(50) NOT NULL,
    Ngay_dat DATETIME DEFAULT CURRENT_TIMESTAMP,
    Trang_thai NVARCHAR(50) DEFAULT N'Đã thanh toán',
    FOREIGN KEY (ID_Hanh_Khach) REFERENCES HANH_KHACH(ID_Hanh_Khach),
    FOREIGN KEY (ID_Chuyen_Bay) REFERENCES CHUYEN_BAY(ID_Chuyen_Bay)
);

-- 10. Hành lý (tạo lại vì FK trỏ tới VE_MAY_BAY vừa được tạo lại)
CREATE TABLE HANH_LY (
    Ma_hanh_ly VARCHAR(20) PRIMARY KEY,
    Trong_luong FLOAT NOT NULL CHECK (Trong_luong > 0),
    Trang_thai_kiem_soat NVARCHAR(50),
    Ma_ve VARCHAR(20) NOT NULL,
    FOREIGN KEY (Ma_ve) REFERENCES VE_MAY_BAY(Ma_ve) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- PHẦN 2: Seed chuyến bay 14 ngày tới (chỉ chạy khi chưa có chuyến tương lai)
-- ---------------------------------------------------------------------
INSERT INTO CHUYEN_BAY (So_hieu_chuyen_bay, Gio_di, Gio_den, Trang_thai,
                        So_hieu_may_bay, Ma_SB_di, Ma_SB_den)
SELECT cb.So_hieu_chuyen_bay,
       cb.Gio_di  + INTERVAL (DATEDIFF(CURDATE(), '2015-01-01') + n.d) DAY,
       cb.Gio_den + INTERVAL (DATEDIFF(CURDATE(), '2015-01-01') + n.d) DAY,
       N'Đúng giờ',
       cb.So_hieu_may_bay, cb.Ma_SB_di, cb.Ma_SB_den
FROM CHUYEN_BAY cb
JOIN (SELECT 1 d UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4
      UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7
      UNION ALL SELECT 8 UNION ALL SELECT 9 UNION ALL SELECT 10
      UNION ALL SELECT 11 UNION ALL SELECT 12 UNION ALL SELECT 13
      UNION ALL SELECT 14) n
WHERE DATE(cb.Gio_di) = '2015-01-01'
  AND NOT EXISTS (SELECT 1 FROM (SELECT 1 FROM CHUYEN_BAY WHERE Gio_di >= CURDATE() LIMIT 1) f);

-- Kiểm tra kết quả
SELECT DATE(Gio_di) AS Ngay, COUNT(*) AS So_chuyen
FROM CHUYEN_BAY GROUP BY DATE(Gio_di) ORDER BY Ngay LIMIT 5;
