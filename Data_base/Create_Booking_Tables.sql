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
    
    -- Khóa ngoại liên kết
    FOREIGN KEY (ID_Hanh_Khach) REFERENCES HANH_KHACH(ID_Hanh_Khach),
    FOREIGN KEY (ID_Chuyen_Bay) REFERENCES CHUYEN_BAY(ID_Chuyen_Bay)
);