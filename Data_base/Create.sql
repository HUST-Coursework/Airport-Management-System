CREATE DATABASE QuanLyBay;
USE QuanLyBay;
-- 1. Hãng hàng không
CREATE TABLE Hang_HK (
    Ma_hang VARCHAR(20) PRIMARY KEY,
    Ten_hang NVARCHAR(100) NOT NULL UNIQUE
);

-- 2. Sân bay
CREATE TABLE San_Bay (
    Ma_SB VARCHAR(20) PRIMARY KEY,
    Ten_SB NVARCHAR(100) NOT NULL,
    Quoc_gia NVARCHAR(50) NOT NULL,
    Thanh_pho NVARCHAR(50) NOT NULL
);

alter table San_Bay add column Kinh_do DECIMAL(9,5);
alter table San_Bay add column Vi_do DECIMAL(9,5);
 
-- 3. Dịch vụ mặt đất   Phải generate
CREATE TABLE DV_Mat_Dat (
    Ma_DV VARCHAR(20) PRIMARY KEY,
    Loai_xe NVARCHAR(50),
    Don_vi_cung_cap NVARCHAR(100) NOT NULL
);
 
-- 4. Máy bay
CREATE TABLE May_Bay (
    So_hieu VARCHAR(20) PRIMARY KEY,
    Model NVARCHAR(50) NOT NULL,
    Suc_chua INT NOT NULL CHECK (Suc_chua > 0),
    Ngay_bao_tri DATE,
    Trang_thai_may_bay NVARCHAR(50) DEFAULT N'Sẵn sàng',
    Dung_tich_nhien_lieu FLOAT CHECK (Dung_tich_nhien_lieu > 0),
    Ma_hang VARCHAR(20) NOT NULL,
    FOREIGN KEY (Ma_hang) REFERENCES Hang_HK(Ma_hang)
);
 
-- 5. Chuyến bay
CREATE TABLE CHUYEN_BAY (
    Ma_chuyen_bay VARCHAR(20) PRIMARY KEY,
    Gio_di DATETIME NOT NULL,
    Gio_den DATETIME NOT NULL,
    Trang_thai NVARCHAR(50),
    So_hieu_may_bay VARCHAR(20) NOT NULL,
    Ma_SB_di VARCHAR(20) NOT NULL,
    Ma_SB_den VARCHAR(20) NOT NULL,
    -- Giờ đến phải sau giờ đi
    CONSTRAINT CHK_ThoiGian CHECK (Gio_den > Gio_di),
    -- Sân bay đến không được trùng sân bay đi
    CONSTRAINT CHK_SanBay CHECK (Ma_SB_di <> Ma_SB_den),
    FOREIGN KEY (So_hieu_may_bay) REFERENCES May_Bay(So_hieu),
    FOREIGN KEY (Ma_SB_di) REFERENCES San_Bay(Ma_SB),
    FOREIGN KEY (Ma_SB_den) REFERENCES San_Bay(Ma_SB)
);

ALTER TABLE CHUYEN_BAY DROP CONSTRAINT CHK_ThoiGian;

ALTER TABLE CHUYEN_BAY DROP PRIMARY KEY;

ALTER TABLE CHUYEN_BAY ADD COLUMN ID_Chuyen_Bay INT AUTO_INCREMENT PRIMARY KEY FIRST;

ALTER TABLE CHUYEN_BAY RENAME COLUMN Ma_chuyen_bay to So_hieu_chuyen_bay;

drop table CHUYEN_BAY;
-- 6. Hành lý
CREATE TABLE Hanh_ly (
    Ma_hanh_ly VARCHAR(20) PRIMARY KEY,
    Trong_luong FLOAT NOT NULL CHECK (Trong_luong >= 0), -- Trọng lượng không được âm
    Trang_thai_kiem_soat NVARCHAR(50),
    Ma_chuyen_bay VARCHAR(20) NOT NULL,
    FOREIGN KEY (Ma_chuyen_bay) REFERENCES CHUYEN_BAY(Ma_chuyen_bay) ON DELETE CASCADE
);

drop table Hanh_ly;
-- 7. Bảng quan hệ Sử dụng (Dịch vụ cho chuyến bay)
CREATE TABLE Su_dung (
    Ma_chuyen_bay VARCHAR(20),
    Ma_DV VARCHAR(20),
    So_luong INT DEFAULT 1 CHECK (So_luong > 0), -- Số lượng dịch vụ phải ít nhất là 1
    Thong_so_chi_tiet NVARCHAR(255),
    PRIMARY KEY (Ma_chuyen_bay, Ma_DV),
    FOREIGN KEY (Ma_chuyen_bay) REFERENCES CHUYEN_BAY(Ma_chuyen_bay) ON DELETE CASCADE,
    FOREIGN KEY (Ma_DV) REFERENCES DV_Mat_Dat(Ma_DV)
);
drop table Su_dung;