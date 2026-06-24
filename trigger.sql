-- ============================================================
-- CÁC TRIGGER ĐỀ XUẤT CHO HỆ THỐNG ĐẶT VÉ MÁY BAY
-- ============================================================

DELIMITER $$

-- ------------------------------------------------------------
-- 1. Cập nhật trạng thái Đơn đặt vé khi Thanh toán thành công
-- Ý nghĩa: Khi một bản ghi thanh toán được chuyển sang 'completed',
-- hệ thống tự động đổi trạng thái của DON_DAT_VE tương ứng thành 'confirmed'.
-- ------------------------------------------------------------
CREATE TRIGGER trg_after_payment_update
AFTER UPDATE ON THANH_TOAN
FOR EACH ROW
BEGIN
    IF NEW.TrangThaiTT = 'completed' AND OLD.TrangThaiTT != 'completed' THEN
        UPDATE DON_DAT_VE 
        SET TrangThaiDon = 'confirmed'
        WHERE MaDonDat = NEW.MaDonDat;
    END IF;
END$$

-- ------------------------------------------------------------
-- 2. Tự động hủy Vé khi Đơn đặt vé bị hủy
-- Ý nghĩa: Nếu khách hàng hoặc nhân viên hủy đơn đặt vé (chuyển sang 'cancelled'),
-- tất cả các vé máy bay thuộc đơn đó cũng phải bị hủy theo.
-- ------------------------------------------------------------
CREATE TRIGGER trg_after_cancel_order
AFTER UPDATE ON DON_DAT_VE
FOR EACH ROW
BEGIN
    IF NEW.TrangThaiDon = 'cancelled' AND OLD.TrangThaiDon != 'cancelled' THEN
        UPDATE VE_MAY_BAY
        SET TrangThaiVe = 'cancelled'
        WHERE MaDonDat = NEW.MaDonDat;
    END IF;
END$$

-- ------------------------------------------------------------
-- 3. Kiểm tra tính hợp lệ của thời gian Chuyến bay
-- Ý nghĩa: Giờ hạ cánh (GioDen) bắt buộc phải lớn hơn Giờ khởi hành (GioDi).
-- Ngăn chặn nhập sai dữ liệu chuyến bay.
-- ------------------------------------------------------------
CREATE TRIGGER trg_before_insert_chuyen_bay
BEFORE INSERT ON CHUYEN_BAY
FOR EACH ROW
BEGIN
    IF NEW.GioDen <= NEW.GioDi THEN
        SIGNAL SQLSTATE '45000' 
        SET MESSAGE_TEXT = 'Lỗi: Giờ đến (GioDen) phải diễn ra sau Giờ đi (GioDi)';
    END IF;
END$$

CREATE TRIGGER trg_before_update_chuyen_bay
BEFORE UPDATE ON CHUYEN_BAY
FOR EACH ROW
BEGIN
    IF NEW.GioDen <= NEW.GioDi THEN
        SIGNAL SQLSTATE '45000' 
        SET MESSAGE_TEXT = 'Lỗi: Giờ đến (GioDen) phải diễn ra sau Giờ đi (GioDi)';
    END IF;
END$$

-- ------------------------------------------------------------
-- 4. Ngăn chặn bán trùng ghế nhưng cho phép người giữ chỗ mua vé
-- Ý nghĩa: Nếu ghế đã bán thì báo lỗi.
-- Nếu ghế đang bị giữ chỗ, chỉ cho phép đúng hành khách đang giữ chỗ đó được mua (xuất vé).
-- ------------------------------------------------------------
CREATE TRIGGER trg_before_insert_ve_may_bay
BEFORE INSERT ON VE_MAY_BAY
FOR EACH ROW
BEGIN
    DECLARE is_booked INT DEFAULT 0;
    DECLARE holder_MaHK VARCHAR(20) DEFAULT NULL;
    DECLARE buyer_MaHK VARCHAR(20) DEFAULT NULL;
    
    -- Biến để lấy giá vé tự động
    DECLARE v_HangGhe VARCHAR(30);
    DECLARE v_GiaGoc DECIMAL(15,2);

    -- 1. Kiểm tra ghế đã xuất vé cho ai chưa
    SELECT COUNT(*) INTO is_booked
    FROM VE_MAY_BAY
    WHERE IDChuyenBay = NEW.IDChuyenBay 
      AND SoHieuMayBay = NEW.SoHieuMayBay
      AND ViTriGhe = NEW.ViTriGhe
      AND TrangThaiVe != 'cancelled';

    IF is_booked > 0 THEN
        SIGNAL SQLSTATE '45000' 
        SET MESSAGE_TEXT = 'Lỗi: Ghế này đã được xuất vé cho một hành khách khác!';
    END IF;

    -- 2. Kiểm tra ghế có đang bị ai đó giữ chỗ không
    SELECT MaHK INTO holder_MaHK
    FROM GIU_CHO_TAM
    WHERE IDChuyenBay = NEW.IDChuyenBay 
      AND SoHieu = NEW.SoHieuMayBay
      AND ViTriGhe = NEW.ViTriGhe
      AND Thoi_gian_giu_cho > NOW()
    LIMIT 1;

    -- Lấy mã hành khách của Đơn đặt vé đang được insert
    SELECT MaHK INTO buyer_MaHK
    FROM DON_DAT_VE 
    WHERE MaDonDat = NEW.MaDonDat;

    -- Nếu có người đang giữ chỗ, và người giữ chỗ không phải là người đang mua vé -> Chặn
    IF holder_MaHK IS NOT NULL AND (buyer_MaHK IS NULL OR holder_MaHK != buyer_MaHK) THEN
        SIGNAL SQLSTATE '45000' 
        SET MESSAGE_TEXT = 'Lỗi: Ghế này đang được một hành khách khác giữ chỗ!';
    END IF;
    
    -- 3. Tự động liên kết và gán Giá vé (GiaVe) từ Giá gốc (GiaGoc) của Chuyến bay theo Hạng ghế
    -- Lấy hạng ghế của chiếc ghế khách đang đặt
    SELECT HangGhe INTO v_HangGhe
    FROM GHE_MAY_BAY
    WHERE SoHieu = NEW.SoHieuMayBay AND ViTriGhe = NEW.ViTriGhe;
    
    -- Lấy giá gốc tương ứng với chuyến bay và hạng ghế đó
    SELECT GiaGoc INTO v_GiaGoc
    FROM GIA_CHUYEN_BAY
    WHERE IDChuyenBay = NEW.IDChuyenBay AND HangGhe = v_HangGhe;
    
    -- Kiểm tra nếu hãng hàng không chưa cấu hình giá cho hạng ghế này trên chuyến bay
    IF v_GiaGoc IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Lỗi: Không tìm thấy cấu hình giá (GiaGoc) cho hạng ghế này trong chuyến bay!';
    ELSE
        -- Gán giá vé bằng giá gốc (có thể cộng thêm thuế/phí nếu cần mở rộng sau này)
        SET NEW.GiaVe = v_GiaGoc;
    END IF;
END$$

-- ------------------------------------------------------------
-- 5. Xóa giữ chỗ tạm thời sau khi xuất vé thành công
-- Ý nghĩa: Ghế từ giỏ hàng đã được thanh toán và biến thành vé thực tế.
-- ------------------------------------------------------------
CREATE TRIGGER trg_after_insert_ve_may_bay
AFTER INSERT ON VE_MAY_BAY
FOR EACH ROW
BEGIN
    DELETE FROM GIU_CHO_TAM
    WHERE IDChuyenBay = NEW.IDChuyenBay 
      AND SoHieu = NEW.SoHieuMayBay
      AND ViTriGhe = NEW.ViTriGhe;
END$$

-- ------------------------------------------------------------
-- 6. Hủy vé hàng loạt khi Chuyến bay bị hủy (cancelled)
-- Ý nghĩa: Nếu hãng hàng không đổi Trạng thái chuyến bay thành 'cancelled',
-- tất cả các vé của chuyến đó chuyển thành 'cancelled_by_airline' để refund.
-- ------------------------------------------------------------
CREATE TRIGGER trg_after_update_chuyen_bay_status
AFTER UPDATE ON CHUYEN_BAY
FOR EACH ROW
BEGIN
    IF NEW.TrangThai = 'cancelled' AND OLD.TrangThai != 'cancelled' THEN
        UPDATE VE_MAY_BAY
        SET TrangThaiVe = 'cancelled_by_airline'
        WHERE IDChuyenBay = NEW.IDChuyenBay AND TrangThaiVe != 'cancelled';
    END IF;
END$$

-- ------------------------------------------------------------
-- 7. Ngăn chặn Check-in hoặc Ký gửi hành lý khi chuyến bay đã cất cánh hoặc bị hủy
-- Ý nghĩa: Đảm bảo quy trình vận hành. Không cho phép nhân viên thao tác check-in
-- nếu chuyến bay không còn ở trạng thái cho phép.
-- ------------------------------------------------------------
CREATE TRIGGER trg_before_update_checkin
BEFORE UPDATE ON VE_MAY_BAY
FOR EACH ROW
BEGIN
    DECLARE v_FlightStatus VARCHAR(30);
    
    IF NEW.TrangThaiCheckin != OLD.TrangThaiCheckin THEN
        SELECT TrangThai INTO v_FlightStatus 
        FROM CHUYEN_BAY 
        WHERE IDChuyenBay = NEW.IDChuyenBay;
        
        IF v_FlightStatus IN ('departed', 'arrived', 'cancelled') THEN
            SIGNAL SQLSTATE '45000' 
            SET MESSAGE_TEXT = 'Lỗi: Không thể thay đổi trạng thái check-in vì chuyến bay đã khởi hành hoặc bị hủy!';
        END IF;
    END IF;
END$$

-- ------------------------------------------------------------
-- 8. Ngăn chặn phân công trùng lặp Nhân viên (Crew Overlapping)
-- Ý nghĩa: Một nhân viên (Phi công/Tiếp viên) không thể được phân công 
-- vào 2 chuyến bay có thời gian trùng nhau.
-- ------------------------------------------------------------
CREATE TRIGGER trg_before_assign_crew
BEFORE INSERT ON PHAN_CONG
FOR EACH ROW
BEGIN
    DECLARE is_overlapping INT DEFAULT 0;
    DECLARE new_giodi DATETIME;
    DECLARE new_gioden DATETIME;

    -- Lấy giờ đi và giờ đến của chuyến bay sắp phân công
    SELECT GioDi, GioDen INTO new_giodi, new_gioden
    FROM CHUYEN_BAY
    WHERE IDChuyenBay = NEW.IDChuyenBay;

    -- Kiểm tra xem nhân viên này có đang được phân công ở chuyến bay nào trùng lịch không
    -- (Trùng lịch: Chuyến bay cũ có giờ đi nhỏ hơn giờ đến mới VÀ giờ đến lớn hơn giờ đi mới)
    SELECT COUNT(*) INTO is_overlapping
    FROM PHAN_CONG pc
    JOIN CHUYEN_BAY cb ON pc.IDChuyenBay = cb.IDChuyenBay
    WHERE pc.MaNV = NEW.MaNV
      AND cb.GioDi < new_gioden 
      AND cb.GioDen > new_giodi;

    IF is_overlapping > 0 THEN
        SIGNAL SQLSTATE '45000' 
        SET MESSAGE_TEXT = 'Lỗi: Nhân viên này đã được phân công vào một chuyến bay khác trong khoảng thời gian này!';
    END IF;
END$$

-- ------------------------------------------------------------
-- 9. Ngăn chặn phân công nhân viên chéo Hãng hàng không (Cross-Airline Assignment)
-- Ý nghĩa: Nhân viên (đặc biệt là Kỹ thuật, Phi công, Tiếp viên) của hãng nào
-- thì chỉ được phép phân công làm nhiệm vụ trên chuyến bay (máy bay) của hãng đó.
-- ------------------------------------------------------------
CREATE TRIGGER trg_before_assign_crew_airline
BEFORE INSERT ON PHAN_CONG
FOR EACH ROW
BEGIN
    DECLARE nv_mahang VARCHAR(20);
    DECLARE mb_mahang VARCHAR(20);

    -- Lấy mã hãng hàng không của nhân viên
    SELECT MaHang INTO nv_mahang
    FROM NHAN_VIEN_HK
    WHERE MaNV = NEW.MaNV;

    -- Lấy mã hãng hàng không của máy bay thực hiện chuyến bay
    SELECT mb.MaHang INTO mb_mahang
    FROM CHUYEN_BAY cb
    JOIN MAY_BAY mb ON cb.SoHieu = mb.SoHieu
    WHERE cb.IDChuyenBay = NEW.IDChuyenBay;

    -- Kiểm tra đối chiếu hãng hàng không
    IF nv_mahang IS NOT NULL AND mb_mahang IS NOT NULL AND nv_mahang != mb_mahang THEN
        SIGNAL SQLSTATE '45000' 
        SET MESSAGE_TEXT = 'Lỗi: Không thể phân công! Nhân viên (Kỹ thuật/Phi hành đoàn) không thuộc hãng hàng không khai thác chuyến bay này.';
    END IF;
END$$

-- ------------------------------------------------------------
-- 10. Kiểm soát tính nhất quán giữa Vai trò (Role) và Loại tài khoản (Passenger / Staff)
-- Ý nghĩa: Đảm bảo một Tài khoản (TAI_KHOAN) không thể vừa là Nhân viên vừa là Hành khách.
-- Đồng thời kiểm tra Vai trò (MaVaiTro) phải khớp với thực thể tương ứng.
-- ------------------------------------------------------------
CREATE TRIGGER trg_before_insert_hanh_khach
BEFORE INSERT ON HANH_KHACH
FOR EACH ROW
BEGIN
    DECLARE v_Count INT DEFAULT 0;
    DECLARE v_MaVaiTro VARCHAR(20);

    IF NEW.MaTaiKhoan IS NOT NULL THEN
        -- 1. Đảm bảo tài khoản này chưa từng được cấp cho Nhân viên
        SELECT COUNT(*) INTO v_Count FROM NHAN_VIEN_HK WHERE MaTaiKhoan = NEW.MaTaiKhoan;
        IF v_Count > 0 THEN
            SIGNAL SQLSTATE '45000' 
            SET MESSAGE_TEXT = 'Lỗi: Tài khoản này đã được cấp cho một Nhân viên, không thể đăng ký cho Hành khách!';
        END IF;

        -- 2. Đảm bảo vai trò trong bảng TAI_KHOAN phải khớp
        SELECT MaVaiTro INTO v_MaVaiTro FROM TAI_KHOAN WHERE MaTaiKhoan = NEW.MaTaiKhoan;
        IF v_MaVaiTro != 'PASSENGER' AND v_MaVaiTro != 'KH' THEN
            SIGNAL SQLSTATE '45000' 
            SET MESSAGE_TEXT = 'Lỗi: Vai trò của tài khoản này không hợp lệ. Hành khách phải có vai trò PASSENGER!';
        END IF;
    END IF;
END$$

CREATE TRIGGER trg_before_insert_nhan_vien
BEFORE INSERT ON NHAN_VIEN_HK
FOR EACH ROW
BEGIN
    DECLARE v_Count INT DEFAULT 0;
    DECLARE v_MaVaiTro VARCHAR(20);

    IF NEW.MaTaiKhoan IS NOT NULL THEN
        -- 1. Đảm bảo tài khoản này chưa từng được đăng ký bởi Hành khách
        SELECT COUNT(*) INTO v_Count FROM HANH_KHACH WHERE MaTaiKhoan = NEW.MaTaiKhoan;
        IF v_Count > 0 THEN
            SIGNAL SQLSTATE '45000' 
            SET MESSAGE_TEXT = 'Lỗi: Tài khoản này là của Hành khách, không thể cấp cho Nhân viên hàng không!';
        END IF;

        -- 2. Đảm bảo vai trò không bị nhầm lẫn
        SELECT MaVaiTro INTO v_MaVaiTro FROM TAI_KHOAN WHERE MaTaiKhoan = NEW.MaTaiKhoan;
        IF v_MaVaiTro = 'PASSENGER' OR v_MaVaiTro = 'KH' THEN
            SIGNAL SQLSTATE '45000' 
            SET MESSAGE_TEXT = 'Lỗi: Nhân viên không thể sử dụng tài khoản có vai trò PASSENGER!';
        END IF;
        
        -- 3. Đồng bộ và kiểm tra Mã vai trò (MaVaiTro) giữa bảng NHAN_VIEN_HK và TAI_KHOAN
        IF NEW.MaVaiTro IS NULL THEN
            SET NEW.MaVaiTro = v_MaVaiTro;
        ELSEIF NEW.MaVaiTro != v_MaVaiTro THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Lỗi: Mã vai trò của Nhân viên không khớp với Mã vai trò được cấu hình trên Tài khoản!';
        END IF;
    END IF;
END$$

DELIMITER ;
