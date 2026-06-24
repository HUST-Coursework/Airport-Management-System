-- ============================================================
-- STORED PROCEDURE: XỬ LÝ NGHIỆP VỤ CHECK-IN
-- ============================================================

DELIMITER $$

-- ------------------------------------------------------------
-- Thủ tục Check-in hành khách tại quầy (hoặc Online)
-- Bao gồm: Kiểm tra thời gian, đổi trạng thái vé và ký gửi hành lý
-- ------------------------------------------------------------
CREATE PROCEDURE sp_CheckIn(
    IN p_MaVe VARCHAR(30),
    IN p_MaHanhLy VARCHAR(30), -- Để NULL nếu không có hành lý ký gửi
    IN p_TrongLuong DECIMAL(8,2)
)
BEGIN
    DECLARE v_IDChuyenBay VARCHAR(30);
    DECLARE v_GioDi DATETIME;
    DECLARE v_TrangThaiVe VARCHAR(30);
    DECLARE v_TrangThaiCheckin VARCHAR(30);
    DECLARE v_TrangThaiChuyenBay VARCHAR(30);
    
    -- Xử lý lỗi (Rollback nếu có bất kỳ lỗi nào)
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- 1. Lấy thông tin vé và chuyến bay
    SELECT v.IDChuyenBay, v.TrangThaiVe, v.TrangThaiCheckin, cb.GioDi, cb.TrangThai
    INTO v_IDChuyenBay, v_TrangThaiVe, v_TrangThaiCheckin, v_GioDi, v_TrangThaiChuyenBay
    FROM VE_MAY_BAY v
    JOIN CHUYEN_BAY cb ON v.IDChuyenBay = cb.IDChuyenBay
    WHERE v.MaVe = p_MaVe;

    -- 2. Kiểm tra tính hợp lệ của Vé
    IF v_IDChuyenBay IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Lỗi: Không tìm thấy vé máy bay!';
    END IF;

    IF v_TrangThaiVe != 'issued' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Lỗi: Vé chưa được xuất hoặc đã bị hủy!';
    END IF;

    IF v_TrangThaiCheckin = 'checked_in' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Lỗi: Hành khách này đã check-in rồi!';
    END IF;

    -- 3. Kiểm tra khung giờ Check-in (Ví dụ: Chỉ cho phép check-in từ 24h đến 40 phút trước giờ bay)
    IF NOW() < v_GioDi - INTERVAL 24 HOUR THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Lỗi: Chưa đến giờ mở quầy Check-in (Mở trước 24 tiếng)!';
    END IF;

    IF NOW() > v_GioDi - INTERVAL 40 MINUTE THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Lỗi: Đã đóng quầy Check-in (Đóng trước 40 phút)!';
    END IF;

    -- 4. Thực hiện Check-in (Cập nhật trạng thái)
    UPDATE VE_MAY_BAY
    SET TrangThaiCheckin = 'checked_in'
    WHERE MaVe = p_MaVe;

    -- 5. Ký gửi hành lý (Nếu có)
    IF p_MaHanhLy IS NOT NULL AND p_TrongLuong > 0 THEN
        INSERT INTO HANH_LY (MaHanhLy, TrongLuong, TrangThaiKiemSoat, MaVe)
        VALUES (p_MaHanhLy, p_TrongLuong, 'checked', p_MaVe);
    END IF;

    COMMIT;
END$$

DELIMITER ;
