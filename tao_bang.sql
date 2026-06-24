-- ============================================================
-- Hệ thống đặt vé máy bay - IT3290 Nhóm 12
-- DATABASE SCHEMA: Flight Booking System (Updated)
-- ============================================================

CREATE DATABASE IF NOT EXISTS flight_booking CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE flight_booking;

-- ------------------------------------------------------------
-- VAI_TRO (Role)
-- ------------------------------------------------------------
CREATE TABLE VAI_TRO (
    MaVaiTro    VARCHAR(20)  NOT NULL,
    TenVaiTro   VARCHAR(100) NOT NULL,
    MoTa        TEXT,
    PRIMARY KEY (MaVaiTro)
);

-- ------------------------------------------------------------
-- TAI_KHOAN (Account)
-- ------------------------------------------------------------
CREATE TABLE TAI_KHOAN (
    MaTaiKhoan      VARCHAR(50)  NOT NULL,
    TenDangNhap      VARCHAR(100) NOT NULL UNIQUE,
    MatKhauHash      VARCHAR(255) NOT NULL,
    TrangThai        VARCHAR(30)  NOT NULL DEFAULT 'active',
    MaVaiTro        VARCHAR(20),
    PRIMARY KEY (MaTaiKhoan),
    CONSTRAINT fk_taikhoan_vaitro FOREIGN KEY (MaVaiTro) REFERENCES VAI_TRO(MaVaiTro)
);

-- ------------------------------------------------------------
-- HANH_KHACH (Passenger)
-- ------------------------------------------------------------
CREATE TABLE HANH_KHACH (
    MaHK        VARCHAR(20)  NOT NULL,
    HoTen       VARCHAR(150) NOT NULL,
    NgaySinh    DATE,
    QuocTich    VARCHAR(60),
    Email       VARCHAR(150),
    SDT         VARCHAR(20),
    MaTaiKhoan  VARCHAR(50) UNIQUE,
    PRIMARY KEY (MaHK),
    CONSTRAINT fk_hanhkhach_taikhoan FOREIGN KEY (MaTaiKhoan) REFERENCES TAI_KHOAN(MaTaiKhoan)
);

-- ------------------------------------------------------------
-- HANG_HANG_KHONG (Airline)
-- ------------------------------------------------------------
CREATE TABLE HANG_HANG_KHONG (
    MaHang      VARCHAR(20)  NOT NULL,
    TenHang     VARCHAR(150) NOT NULL,
    QuocGia     VARCHAR(60),
    SDT         VARCHAR(20),
    Email       VARCHAR(150),
    PRIMARY KEY (MaHang)
);

-- ------------------------------------------------------------
-- NHAN_VIEN_HK (Airline Staff)
-- ------------------------------------------------------------
CREATE TABLE NHAN_VIEN_HK (
    MaNV        VARCHAR(20)  NOT NULL,
    HoTen       VARCHAR(150) NOT NULL,
    Email       VARCHAR(150),
    SDT         VARCHAR(20),
    NgaySinh    DATE,
    MaVaiTro    VARCHAR(20),
    MaTaiKhoan  VARCHAR(50) UNIQUE,
    MaHang      VARCHAR(20),
    PRIMARY KEY (MaNV),
    CONSTRAINT fk_nhanvien_taikhoan FOREIGN KEY (MaTaiKhoan) REFERENCES TAI_KHOAN(MaTaiKhoan),
    CONSTRAINT fk_nhanvien_hhk FOREIGN KEY (MaHang) REFERENCES HANG_HANG_KHONG(MaHang),
    CONSTRAINT fk_nhanvien_vaitro FOREIGN KEY (MaVaiTro) REFERENCES VAI_TRO(MaVaiTro)
);

-- ------------------------------------------------------------
-- MAY_BAY (Aircraft)
-- ------------------------------------------------------------
CREATE TABLE MAY_BAY (
    SoHieu      VARCHAR(20)  NOT NULL,
    Model       VARCHAR(100),
    SucChua     INT,
    MaHang      VARCHAR(20)  NOT NULL,
    PRIMARY KEY (SoHieu),
    CONSTRAINT fk_maybay_hhk FOREIGN KEY (MaHang) REFERENCES HANG_HANG_KHONG(MaHang)
);

-- ------------------------------------------------------------
-- GHE_MAY_BAY (Aircraft Seat)
-- ------------------------------------------------------------
CREATE TABLE GHE_MAY_BAY (
    SoHieu      VARCHAR(20) NOT NULL,
    ViTriGhe    VARCHAR(10) NOT NULL,
    HangGhe     VARCHAR(30),
    PRIMARY KEY (SoHieu, ViTriGhe),
    CONSTRAINT fk_ghemaybay_maybay FOREIGN KEY (SoHieu) REFERENCES MAY_BAY(SoHieu)
);

-- ------------------------------------------------------------
-- SAN_BAY (Airport)
-- ------------------------------------------------------------
CREATE TABLE SAN_BAY (
    MaSB        VARCHAR(10)  NOT NULL,
    TenSanBay   VARCHAR(150) NOT NULL,
    ThanhPho    VARCHAR(100),
    QuocGia     VARCHAR(60),
    MuiGio      DECIMAL(4,2) NOT NULL DEFAULT 0.00,
    KinhDo      DECIMAL(10,6),
    ViDo        DECIMAL(10,6),
    PRIMARY KEY (MaSB)
);

-- ------------------------------------------------------------
-- TUYEN_BAY (Route)
-- ------------------------------------------------------------
CREATE TABLE TUYEN_BAY (
    MaTuyen         VARCHAR(20)  NOT NULL,
    San_Bay_Di      VARCHAR(10)  NOT NULL,
    San_Bay_Den     VARCHAR(10)  NOT NULL,
    KhoangCach      DECIMAL(10,2),
    ThoiGianBayPhut INT,
    PRIMARY KEY (MaTuyen),
    CONSTRAINT fk_tuyenbay_sbdi  FOREIGN KEY (San_Bay_Di)  REFERENCES SAN_BAY(MaSB),
    CONSTRAINT fk_tuyenbay_sbden FOREIGN KEY (San_Bay_Den) REFERENCES SAN_BAY(MaSB)
);

-- ------------------------------------------------------------
-- CHUYEN_BAY (Flight)
-- ------------------------------------------------------------
CREATE TABLE CHUYEN_BAY (
    IDChuyenBay VARCHAR(30)  NOT NULL,
    GioDi       DATETIME     NOT NULL,
    GioDen      DATETIME     NOT NULL,
    TrangThai   VARCHAR(30)  NOT NULL DEFAULT 'scheduled',
    CongKhoiHanh VARCHAR(20),
    SoHieuCB    VARCHAR(20),
    MaTuyen     VARCHAR(20)  NOT NULL,
    SoHieu      VARCHAR(20)  NOT NULL,
    PRIMARY KEY (IDChuyenBay),
    CONSTRAINT uq_chuyenbay_sohieu UNIQUE (IDChuyenBay, SoHieu),
    CONSTRAINT fk_chuyenbay_tuyen  FOREIGN KEY (MaTuyen) REFERENCES TUYEN_BAY(MaTuyen),
    CONSTRAINT fk_chuyenbay_maybay FOREIGN KEY (SoHieu)  REFERENCES MAY_BAY(SoHieu)
);

-- ------------------------------------------------------------
-- GIA_CHUYEN_BAY (Flight Pricing Configuration)
-- ------------------------------------------------------------
CREATE TABLE GIA_CHUYEN_BAY (
    IDChuyenBay   VARCHAR(30)   NOT NULL,
    HangGhe       VARCHAR(30)   NOT NULL,
    GiaGoc        DECIMAL(15,2) NOT NULL,
    PRIMARY KEY (IDChuyenBay, HangGhe),
    CONSTRAINT fk_giachuyenbay_cb FOREIGN KEY (IDChuyenBay) REFERENCES CHUYEN_BAY(IDChuyenBay)
);

-- ------------------------------------------------------------
-- PHAN_CONG (Staff Assignment)
-- ------------------------------------------------------------
CREATE TABLE PHAN_CONG (
    IDChuyenBay VARCHAR(30) NOT NULL,
    MaNV        VARCHAR(20) NOT NULL,
    VaiTro      VARCHAR(50),
    PRIMARY KEY (IDChuyenBay, MaNV),
    CONSTRAINT fk_phancong_cb FOREIGN KEY (IDChuyenBay) REFERENCES CHUYEN_BAY(IDChuyenBay),
    CONSTRAINT fk_phancong_nv FOREIGN KEY (MaNV)        REFERENCES NHAN_VIEN_HK(MaNV)
);

-- ------------------------------------------------------------
-- DON_DAT_VE (Booking Order)
-- ------------------------------------------------------------
CREATE TABLE DON_DAT_VE (
    MaDonDat        VARCHAR(30)  NOT NULL,
    NgayDat         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    TrangThaiDon    VARCHAR(30)  NOT NULL DEFAULT 'pending',
    MaHK            VARCHAR(20)  NOT NULL,
    MaTaiKhoan      VARCHAR(50),
    PRIMARY KEY (MaDonDat),
    CONSTRAINT fk_dondatve_hk FOREIGN KEY (MaHK)       REFERENCES HANH_KHACH(MaHK),
    CONSTRAINT fk_dondatve_tk FOREIGN KEY (MaTaiKhoan) REFERENCES TAI_KHOAN(MaTaiKhoan)
);

-- ------------------------------------------------------------
-- GIAY_TO (Travel Document)
-- ------------------------------------------------------------
CREATE TABLE GIAY_TO (
    MaGiayTo        VARCHAR(30)  NOT NULL,
    LoaiGiayTo      VARCHAR(50)  NOT NULL,
    SoGiayTo        VARCHAR(50)  NOT NULL,
    QuocGiaCap      VARCHAR(60),
    NgayHetHan      DATE,
    MaHK            VARCHAR(20)  NOT NULL,
    PRIMARY KEY (MaGiayTo),
    CONSTRAINT fk_giayto_hk FOREIGN KEY (MaHK) REFERENCES HANH_KHACH(MaHK)
);

-- ------------------------------------------------------------
-- VE_MAY_BAY (Flight Ticket) - Tái cấu trúc tối ưu theo GIA_CHUYEN_BAY
-- ------------------------------------------------------------
CREATE TABLE VE_MAY_BAY (
    MaVe                VARCHAR(30)  NOT NULL,
    GiaVe                DECIMAL(15,2) NOT NULL, 
    TrangThaiVe          VARCHAR(30)  NOT NULL DEFAULT 'issued', 
    TrangThaiCheckin    VARCHAR(30)  DEFAULT 'not_checked_in', 
    MaDonDat            VARCHAR(30)  NOT NULL,
    IDChuyenBay         VARCHAR(30)  NOT NULL,
    SoHieuMayBay        VARCHAR(20)  NOT NULL, 
    ViTriGhe            VARCHAR(10)  NOT NULL, 
    MaGiayTo            VARCHAR(30),           
    PRIMARY KEY (MaVe),
    CONSTRAINT fk_ve_dondatve   FOREIGN KEY (MaDonDat)   REFERENCES DON_DAT_VE(MaDonDat),
    CONSTRAINT fk_ve_chuyenbay_sohieu FOREIGN KEY (IDChuyenBay, SoHieuMayBay) REFERENCES CHUYEN_BAY(IDChuyenBay, SoHieu),
    CONSTRAINT fk_ve_ghe        FOREIGN KEY (SoHieuMayBay, ViTriGhe) REFERENCES GHE_MAY_BAY(SoHieu, ViTriGhe),
    CONSTRAINT fk_ve_giayto     FOREIGN KEY (MaGiayTo) REFERENCES GIAY_TO(MaGiayTo)
);

-- ------------------------------------------------------------
-- HANH_LY (Baggage)
-- ------------------------------------------------------------
CREATE TABLE HANH_LY (
    MaHanhLy            VARCHAR(30)  NOT NULL,
    PhiHanhLy           DECIMAL(12,2),
    TrongLuong          DECIMAL(8,2),
    TrangThaiKiemSoat   VARCHAR(30),
    MaVe                VARCHAR(30)  NOT NULL,
    PRIMARY KEY (MaHanhLy),
    CONSTRAINT fk_hanhly_ve FOREIGN KEY (MaVe) REFERENCES VE_MAY_BAY(MaVe)
);

-- ------------------------------------------------------------
-- THANH_TOAN (Payment)
-- ------------------------------------------------------------
CREATE TABLE THANH_TOAN (
    MaTT            VARCHAR(30)  NOT NULL,
    So_Tien         DECIMAL(15,2) NOT NULL,
    TrangThaiTT     VARCHAR(30)  NOT NULL DEFAULT 'pending',
    PhuongThucTT    VARCHAR(50),
    ThoiGianTT      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    MaDonDat        VARCHAR(30)  NOT NULL,
    PRIMARY KEY (MaTT),
    CONSTRAINT fk_thanhtoan_don FOREIGN KEY (MaDonDat) REFERENCES DON_DAT_VE(MaDonDat)
);

-- ------------------------------------------------------------
-- GIU_CHO_TAM (Temporary Seat Reservation)
-- ------------------------------------------------------------
CREATE TABLE GIU_CHO_TAM (
    IDChuyenBay       VARCHAR(30) NOT NULL,
    SoHieu            VARCHAR(20) NOT NULL,
    ViTriGhe          VARCHAR(10) NOT NULL,
    MaHK              VARCHAR(20) NOT NULL,
    Thoi_gian_giu_cho DATETIME NOT NULL,
    PRIMARY KEY (IDChuyenBay, SoHieu, ViTriGhe, MaHK),
    CONSTRAINT fk_giuchotam_cb_sohieu FOREIGN KEY (IDChuyenBay, SoHieu) REFERENCES CHUYEN_BAY(IDChuyenBay, SoHieu),
    CONSTRAINT fk_giuchotam_ghe FOREIGN KEY (SoHieu, ViTriGhe) REFERENCES GHE_MAY_BAY(SoHieu, ViTriGhe),
    CONSTRAINT fk_giuchotam_hk  FOREIGN KEY (MaHK) REFERENCES HANH_KHACH(MaHK)
);