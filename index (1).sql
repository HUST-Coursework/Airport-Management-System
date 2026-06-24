-- ============================================================
-- CÁC CHỈ MỤC (INDEXES) ĐỀ XUẤT CHO HỆ THỐNG
-- Mục đích: Tối ưu hoá truy vấn đọc, đặc biệt trên các trường hay được tìm kiếm hoặc làm điều kiện JOIN.
-- ============================================================

-- 1. Bảng CHUYEN_BAY
-- Thường xuyên tìm kiếm chuyến bay theo ngày giờ đi, đến và tuyến bay
CREATE INDEX idx_chuyenbay_giodi ON CHUYEN_BAY(GioDi);
CREATE INDEX idx_chuyenbay_gioden ON CHUYEN_BAY(GioDen);
CREATE INDEX idx_chuyenbay_trangthai ON CHUYEN_BAY(TrangThai);
CREATE INDEX idx_chuyenbay_matuyen ON CHUYEN_BAY(MaTuyen);

-- 2. Bảng HANH_KHACH
-- Thường xuyên tra cứu hành khách theo Email, Số điện thoại hoặc Tên
CREATE INDEX idx_hanhkhach_email ON HANH_KHACH(Email);
CREATE INDEX idx_hanhkhach_sdt ON HANH_KHACH(SDT);
CREATE INDEX idx_hanhkhach_hoten ON HANH_KHACH(HoTen);

-- 3. Bảng VE_MAY_BAY
-- Rất hay join với DON_DAT_VE, CHUYEN_BAY và tra cứu theo mã đơn đặt, ID chuyến bay
CREATE INDEX idx_vemaybay_madondat ON VE_MAY_BAY(MaDonDat);
CREATE INDEX idx_vemaybay_idchuyenbay ON VE_MAY_BAY(IDChuyenBay);
CREATE INDEX idx_vemaybay_trangthaive ON VE_MAY_BAY(TrangThaiVe);

-- 4. Bảng DON_DAT_VE
-- Tìm kiếm các đơn đặt của một hành khách hoặc tài khoản cụ thể, và theo ngày đặt
CREATE INDEX idx_dondatve_mahk ON DON_DAT_VE(MaHK);
CREATE INDEX idx_dondatve_mataikhoan ON DON_DAT_VE(MaTaiKhoan);
CREATE INDEX idx_dondatve_ngaydat ON DON_DAT_VE(NgayDat);


-- 6. Bảng THANH_TOAN
-- Tra cứu thanh toán theo đơn đặt vé
CREATE INDEX idx_thanhtoan_madondat ON THANH_TOAN(MaDonDat);
CREATE INDEX idx_thanhtoan_thoigiantt ON THANH_TOAN(ThoiGianTT);

-- 7. Bảng GIAY_TO
-- Phục vụ tra cứu nhanh hành khách khi làm thủ tục check-in qua Số CCCD/Passport
CREATE INDEX idx_giayto_sogiayto ON GIAY_TO(SoGiayTo);

-- ============================================================
-- CÁC CHỈ MỤC BỔ SUNG (NÂNG CAO) ĐỂ TỐI ƯU CÁC TRUY VẤN VẬN HÀNH (OPERATION QUERIES)
-- Được thêm vào sau khi rà soát 23 câu truy vấn nghiệp vụ
-- ============================================================

-- 8. Composite Indexes (Chỉ mục phức hợp) trên VE_MAY_BAY
-- Cực kỳ quan trọng để quét danh sách hành khách theo từng chuyến bay và trạng thái cụ thể
CREATE INDEX idx_ve_chuyenbay_trangthaive ON VE_MAY_BAY(IDChuyenBay, TrangThaiVe);
CREATE INDEX idx_ve_chuyenbay_checkin ON VE_MAY_BAY(IDChuyenBay, TrangThaiCheckin);

-- Index phức hợp này để phục vụ các truy vấn kiểm tra ghế trống (Query 7, Query 20)
CREATE INDEX idx_ve_chuyenbay_ghe ON VE_MAY_BAY(IDChuyenBay, SoHieuMayBay, ViTriGhe);

-- 9. Tối ưu bảng HANH_LY
-- Phục vụ việc offload hành lý, tính tổng trọng lượng và truy xuất theo mã vé (Query 6, 11, 15, 21)
CREATE INDEX idx_hanhly_mave ON HANH_LY(MaVe);
CREATE INDEX idx_hanhly_trangthaikiemsat ON HANH_LY(TrangThaiKiemSoat);

-- 10. Tối ưu bảng GIAY_TO
-- Phục vụ truy vấn kiểm tra hạn passport (Query 18)
CREATE INDEX idx_giayto_loai_ngayhethan ON GIAY_TO(LoaiGiayTo, NgayHetHan);

-- 11. Tối ưu bảng TUYEN_BAY
-- Dữ liệu lên tới gần 90k bản ghi, cần index phức hợp để tăng tốc độ tìm kiếm
CREATE INDEX idx_tuyenbay_diden ON TUYEN_BAY(San_Bay_Di, San_Bay_Den);

-- 12. Tối ưu bảng THANH_TOAN
-- Lọc danh sách thanh toán theo trạng thái (Query 8)
CREATE INDEX idx_thanhtoan_trangthai ON THANH_TOAN(TrangThaiTT);