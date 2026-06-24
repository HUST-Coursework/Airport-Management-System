-- =====================================================================
--  flight_booking — Schema (khớp với DB thực tế)
--  Thiết kế mới so với bản cũ:
--   1. GHE_MAY_BAY      : sơ đồ ghế THẬT theo từng máy bay
--   2. GIA_CHUYEN_BAY   : giá lưu sẵn theo chuyến × hạng ghế
--   3. GIU_CHO_TAM      : giữ ghế tạm có thời hạn
--   4. GIAY_TO          : tách giấy tờ ra bảng riêng (1 khách: nhiều giấy tờ)
--   5. VE_MAY_BAY       : bỏ HangVe, trỏ tới 1 GHẾ cụ thể + 1 GIAY_TO
--   6. Auth lật chiều khoá: HANH_KHACH/NHAN_VIEN_HK trỏ tới TAI_KHOAN
--  Quy ước giá trị trạng thái / hạng ghế: TIẾNG VIỆT (xem DEFAULT).
--  LƯU Ý: script DỰNG LẠI DB. Backup trước khi chạy.
-- =====================================================================

DROP DATABASE IF EXISTS flight_booking;
CREATE DATABASE flight_booking CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE flight_booking;

-- 1. VAI_TRO ----------------------------------------------------------
CREATE TABLE VAI_TRO (
    MaVaiTro  VARCHAR(20)  NOT NULL,
    TenVaiTro VARCHAR(100) NOT NULL,
    MoTa      TEXT,
    PRIMARY KEY (MaVaiTro)
);

-- 2. TAI_KHOAN --------------------------------------------------------
CREATE TABLE TAI_KHOAN (
    MaTaiKhoan  VARCHAR(50)  NOT NULL,
    TenDangNhap VARCHAR(100) NOT NULL,
    MatKhauHash VARCHAR(255) NOT NULL,
    TrangThai   VARCHAR(30)  NOT NULL DEFAULT 'HoatDong',   -- HoatDong / TamKhoa / DaXoa
    MaVaiTro    VARCHAR(20)  DEFAULT NULL,
    PRIMARY KEY (MaTaiKhoan),
    UNIQUE KEY TenDangNhap (TenDangNhap),
    CONSTRAINT fk_taikhoan_vaitro FOREIGN KEY (MaVaiTro) REFERENCES VAI_TRO (MaVaiTro)
);

-- 3. HANG_HANG_KHONG --------------------------------------------------
CREATE TABLE HANG_HANG_KHONG (
    MaHang  VARCHAR(20)  NOT NULL,
    TenHang VARCHAR(150) NOT NULL,
    QuocGia VARCHAR(60)  DEFAULT NULL,
    SDT     VARCHAR(20)  DEFAULT NULL,
    Email   VARCHAR(150) DEFAULT NULL,
    PRIMARY KEY (MaHang)
);

-- 4. HANH_KHACH (trỏ tới 1 tài khoản; NULL với khách đi cùng) --------
CREATE TABLE HANH_KHACH (
    MaHK       VARCHAR(20)  NOT NULL,
    HoTen      VARCHAR(150) NOT NULL,
    NgaySinh   DATE         DEFAULT NULL,
    QuocTich   VARCHAR(60)  DEFAULT NULL,
    Email      VARCHAR(150) DEFAULT NULL,
    SDT        VARCHAR(20)  DEFAULT NULL,
    MaTaiKhoan VARCHAR(50)  DEFAULT NULL,
    PRIMARY KEY (MaHK),
    UNIQUE KEY MaTaiKhoan (MaTaiKhoan),
    CONSTRAINT fk_hanhkhach_taikhoan FOREIGN KEY (MaTaiKhoan) REFERENCES TAI_KHOAN (MaTaiKhoan)
);

-- 5. NHAN_VIEN_HK -----------------------------------------------------
CREATE TABLE NHAN_VIEN_HK (
    MaNV       VARCHAR(20)  NOT NULL,
    HoTen      VARCHAR(150) NOT NULL,
    Email      VARCHAR(150) DEFAULT NULL,
    SDT        VARCHAR(20)  DEFAULT NULL,
    NgaySinh   DATE         DEFAULT NULL,
    MaVaiTro   VARCHAR(20)  DEFAULT NULL,
    MaTaiKhoan VARCHAR(50)  DEFAULT NULL,
    MaHang     VARCHAR(20)  DEFAULT NULL,
    PRIMARY KEY (MaNV),
    UNIQUE KEY MaTaiKhoan (MaTaiKhoan),
    CONSTRAINT fk_nhanvien_vaitro   FOREIGN KEY (MaVaiTro)   REFERENCES VAI_TRO (MaVaiTro),
    CONSTRAINT fk_nhanvien_taikhoan FOREIGN KEY (MaTaiKhoan) REFERENCES TAI_KHOAN (MaTaiKhoan),
    CONSTRAINT fk_nhanvien_hhk      FOREIGN KEY (MaHang)     REFERENCES HANG_HANG_KHONG (MaHang)
);

-- 6. SAN_BAY (thêm MuiGio) -------------------------------------------
CREATE TABLE SAN_BAY (
    MaSB      VARCHAR(10)  NOT NULL,
    TenSanBay VARCHAR(150) NOT NULL,
    ThanhPho  VARCHAR(100) DEFAULT NULL,
    QuocGia   VARCHAR(60)  DEFAULT NULL,
    MuiGio    DECIMAL(4, 2) NOT NULL DEFAULT 0.00,   -- chênh lệch UTC, vd 7.00
    KinhDo    DECIMAL(10, 6) DEFAULT NULL,
    ViDo      DECIMAL(10, 6) DEFAULT NULL,
    PRIMARY KEY (MaSB)
);

-- 7. TUYEN_BAY (cột: San_Bay_Di / San_Bay_Den) ----------------------
CREATE TABLE TUYEN_BAY (
    MaTuyen         VARCHAR(20) NOT NULL,
    San_Bay_Di      VARCHAR(10) NOT NULL,
    San_Bay_Den     VARCHAR(10) NOT NULL,
    KhoangCach      DECIMAL(10, 2) DEFAULT NULL,
    ThoiGianBayPhut INT DEFAULT NULL,
    PRIMARY KEY (MaTuyen),
    CONSTRAINT fk_tuyenbay_sbdi  FOREIGN KEY (San_Bay_Di)  REFERENCES SAN_BAY (MaSB),
    CONSTRAINT fk_tuyenbay_sbden FOREIGN KEY (San_Bay_Den) REFERENCES SAN_BAY (MaSB)
);

-- 8. MAY_BAY ---------------------------------------------------------
CREATE TABLE MAY_BAY (
    SoHieu  VARCHAR(20)  NOT NULL,
    Model   VARCHAR(100) DEFAULT NULL,
    SucChua INT          DEFAULT NULL,
    MaHang  VARCHAR(20)  NOT NULL,
    PRIMARY KEY (SoHieu),
    CONSTRAINT fk_maybay_hhk FOREIGN KEY (MaHang) REFERENCES HANG_HANG_KHONG (MaHang)
);

-- 9. GHE_MAY_BAY (sơ đồ ghế thật, khoá kép) -------------------------
CREATE TABLE GHE_MAY_BAY (
    SoHieu   VARCHAR(20) NOT NULL,
    ViTriGhe VARCHAR(10) NOT NULL,
    HangGhe  VARCHAR(30) DEFAULT NULL,        -- PhoThong / ThuongGia / HangNhat
    PRIMARY KEY (SoHieu, ViTriGhe),
    CONSTRAINT fk_ghemaybay_maybay FOREIGN KEY (SoHieu) REFERENCES MAY_BAY (SoHieu)
);

-- 10. CHUYEN_BAY (UNIQUE (IDChuyenBay,SoHieu) cho FK kép) -----------
CREATE TABLE CHUYEN_BAY (
    IDChuyenBay  VARCHAR(30) NOT NULL,
    GioDi        DATETIME NOT NULL,
    GioDen       DATETIME NOT NULL,
    TrangThai    VARCHAR(30) NOT NULL DEFAULT 'KeHoach',   -- KeHoach/DangBay/DaHaCanh/BiHuy
    CongKhoiHanh VARCHAR(20) DEFAULT NULL,
    SoHieuCB     VARCHAR(20) DEFAULT NULL,
    MaTuyen      VARCHAR(20) NOT NULL,
    SoHieu       VARCHAR(20) NOT NULL,
    PRIMARY KEY (IDChuyenBay),
    UNIQUE KEY uq_chuyenbay_sohieu (IDChuyenBay, SoHieu),
    CONSTRAINT fk_chuyenbay_tuyen  FOREIGN KEY (MaTuyen) REFERENCES TUYEN_BAY (MaTuyen),
    CONSTRAINT fk_chuyenbay_maybay FOREIGN KEY (SoHieu)  REFERENCES MAY_BAY (SoHieu)
);

-- 11. GIA_CHUYEN_BAY (giá theo chuyến × hạng, khoá kép) ------------
CREATE TABLE GIA_CHUYEN_BAY (
    IDChuyenBay VARCHAR(30) NOT NULL,
    HangGhe     VARCHAR(30) NOT NULL,         -- PhoThong / ThuongGia / HangNhat
    GiaGoc      DECIMAL(15, 2) NOT NULL,
    PRIMARY KEY (IDChuyenBay, HangGhe),
    CONSTRAINT fk_giachuyenbay_cb FOREIGN KEY (IDChuyenBay) REFERENCES CHUYEN_BAY (IDChuyenBay)
);

-- 12. PHAN_CONG (khoá kép) ----------------------------------------
CREATE TABLE PHAN_CONG (
    IDChuyenBay VARCHAR(30) NOT NULL,
    MaNV        VARCHAR(20) NOT NULL,
    VaiTro      VARCHAR(50) DEFAULT NULL,
    PRIMARY KEY (IDChuyenBay, MaNV),
    CONSTRAINT fk_phancong_cb FOREIGN KEY (IDChuyenBay) REFERENCES CHUYEN_BAY (IDChuyenBay),
    CONSTRAINT fk_phancong_nv FOREIGN KEY (MaNV)        REFERENCES NHAN_VIEN_HK (MaNV)
);

-- 13. DON_DAT_VE (thêm MaTaiKhoan = người đặt) --------------------
CREATE TABLE DON_DAT_VE (
    MaDonDat     VARCHAR(30) NOT NULL,
    NgayDat      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    TrangThaiDon VARCHAR(30) NOT NULL DEFAULT 'ChoThanhToan', -- ChoThanhToan/DaThanhToan/DaHuy
    MaHK         VARCHAR(20) NOT NULL,
    MaTaiKhoan   VARCHAR(50) DEFAULT NULL,
    PRIMARY KEY (MaDonDat),
    CONSTRAINT fk_dondatve_hk FOREIGN KEY (MaHK)       REFERENCES HANH_KHACH (MaHK),
    CONSTRAINT fk_dondatve_tk FOREIGN KEY (MaTaiKhoan) REFERENCES TAI_KHOAN (MaTaiKhoan)
);

-- 14. GIAY_TO (tách khỏi HANH_KHACH) ------------------------------
CREATE TABLE GIAY_TO (
    MaGiayTo   VARCHAR(30) NOT NULL,
    LoaiGiayTo VARCHAR(50) NOT NULL,          -- CMND, CCCD, Passport...
    SoGiayTo   VARCHAR(50) NOT NULL,
    QuocGiaCap VARCHAR(60) DEFAULT NULL,
    NgayHetHan DATE        DEFAULT NULL,
    MaHK       VARCHAR(20) NOT NULL,
    PRIMARY KEY (MaGiayTo),
    CONSTRAINT fk_giayto_hk FOREIGN KEY (MaHK) REFERENCES HANH_KHACH (MaHK)
);

-- 15. VE_MAY_BAY (bỏ HangVe; trỏ tới 1 ghế cụ thể + 1 giấy tờ) ----
CREATE TABLE VE_MAY_BAY (
    MaVe             VARCHAR(30) NOT NULL,
    GiaVe            DECIMAL(15, 2) NOT NULL,
    TrangThaiVe      VARCHAR(30) NOT NULL DEFAULT 'ChuaSuDung', -- ChuaSuDung/DaSuDung/HoanVe
    TrangThaiCheckin VARCHAR(30) DEFAULT 'ChuaCheckin',         -- ChuaCheckin/DaCheckin
    MaDonDat         VARCHAR(30) NOT NULL,
    IDChuyenBay      VARCHAR(30) NOT NULL,
    SoHieuMayBay     VARCHAR(20) NOT NULL,
    ViTriGhe         VARCHAR(10) NOT NULL,
    MaGiayTo         VARCHAR(30) DEFAULT NULL,
    PRIMARY KEY (MaVe),
    -- (Chưa có UNIQUE chống overbooking — sẽ thêm sau)
    CONSTRAINT fk_ve_dondatve       FOREIGN KEY (MaDonDat) REFERENCES DON_DAT_VE (MaDonDat),
    CONSTRAINT fk_ve_chuyenbay_sohieu FOREIGN KEY (IDChuyenBay, SoHieuMayBay) REFERENCES CHUYEN_BAY (IDChuyenBay, SoHieu),
    CONSTRAINT fk_ve_ghe            FOREIGN KEY (SoHieuMayBay, ViTriGhe) REFERENCES GHE_MAY_BAY (SoHieu, ViTriGhe),
    CONSTRAINT fk_ve_giayto         FOREIGN KEY (MaGiayTo) REFERENCES GIAY_TO (MaGiayTo)
);

-- 16. GIU_CHO_TAM (giữ ghế tạm) -----------------------------------
CREATE TABLE GIU_CHO_TAM (
    IDChuyenBay       VARCHAR(30) NOT NULL,
    SoHieu            VARCHAR(20) NOT NULL,
    ViTriGhe          VARCHAR(10) NOT NULL,
    MaHK              VARCHAR(20) NOT NULL,
    Thoi_gian_giu_cho DATETIME NOT NULL,      -- hết hạn giữ chỗ
    PRIMARY KEY (IDChuyenBay, SoHieu, ViTriGhe, MaHK),
    CONSTRAINT fk_giuchotam_cb_sohieu FOREIGN KEY (IDChuyenBay, SoHieu) REFERENCES CHUYEN_BAY (IDChuyenBay, SoHieu),
    CONSTRAINT fk_giuchotam_ghe       FOREIGN KEY (SoHieu, ViTriGhe) REFERENCES GHE_MAY_BAY (SoHieu, ViTriGhe),
    CONSTRAINT fk_giuchotam_hk        FOREIGN KEY (MaHK) REFERENCES HANH_KHACH (MaHK)
);

-- 17. THANH_TOAN --------------------------------------------------
CREATE TABLE THANH_TOAN (
    MaTT         VARCHAR(30) NOT NULL,
    So_Tien      DECIMAL(15, 2) NOT NULL,
    TrangThaiTT  VARCHAR(30) NOT NULL DEFAULT 'DangXuLy',   -- ThanhCong/ThatBai/DangXuLy
    PhuongThucTT VARCHAR(50) DEFAULT NULL,                  -- TheTinDung/ChuyenKhoan/ViDienTu/TienMat
    ThoiGianTT   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    MaDonDat     VARCHAR(30) NOT NULL,
    PRIMARY KEY (MaTT),
    CONSTRAINT fk_thanhtoan_don FOREIGN KEY (MaDonDat) REFERENCES DON_DAT_VE (MaDonDat)
);

-- 18. HANH_LY -----------------------------------------------------
CREATE TABLE HANH_LY (
    MaHanhLy          VARCHAR(30) NOT NULL,
    PhiHanhLy         DECIMAL(12, 2) DEFAULT NULL,
    TrongLuong        DECIMAL(8, 2)  DEFAULT NULL,
    TrangThaiKiemSoat VARCHAR(30) DEFAULT NULL,
    MaVe              VARCHAR(30) NOT NULL,
    PRIMARY KEY (MaHanhLy),
    CONSTRAINT fk_hanhly_ve FOREIGN KEY (MaVe) REFERENCES VE_MAY_BAY (MaVe)
);
