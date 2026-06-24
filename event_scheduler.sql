-- ============================================================
-- CÁC SỰ KIỆN TỰ ĐỘNG (MYSQL EVENT SCHEDULER)
-- Bật Event Scheduler trước khi sử dụng: SET GLOBAL event_scheduler = ON;
-- ============================================================

-- ------------------------------------------------------------
-- 1. Tự động dọn dẹp giỏ hàng (Hủy giữ chỗ quá 15 phút)
-- Ý nghĩa: Quét mỗi 1 phút. Nếu bản ghi trong GIU_CHO_TAM có 
-- Thoi_gian_giu_cho nhỏ hơn thời điểm hiện tại thì xóa đi để nhả ghế cho người khác.
-- (Lưu ý: Khi insert vào GIU_CHO_TAM, backend phải truyền Thoi_gian_giu_cho = NOW() + INTERVAL 15 MINUTE)
-- ------------------------------------------------------------
DELIMITER $$
CREATE EVENT evt_clean_expired_reservations
ON SCHEDULE EVERY 1 MINUTE
DO
BEGIN
    -- Xóa các ghế bị giữ quá thời hạn (15 phút)
    DELETE FROM GIU_CHO_TAM
    WHERE Thoi_gian_giu_cho <= NOW();
    
    -- Option: Hủy luôn các Đơn đặt vé đang pending mà quá 15 phút chưa thanh toán
    UPDATE DON_DAT_VE
    SET TrangThaiDon = 'cancelled'
    WHERE TrangThaiDon = 'pending' 
      AND NgayDat <= NOW() - INTERVAL 15 MINUTE;
END$$

-- ------------------------------------------------------------
-- 2. Tự động cập nhật Trạng thái Chuyến bay theo thời gian thực
-- Ý nghĩa: Quét mỗi 5 phút. Tự động đổi trạng thái chuyến bay.
-- ------------------------------------------------------------
CREATE EVENT evt_auto_update_flight_status
ON SCHEDULE EVERY 5 MINUTE
DO
BEGIN
    -- 1. Chuyển thành 'boarding' (Đang lên máy bay) trước giờ cất cánh 40 phút
    UPDATE CHUYEN_BAY
    SET TrangThai = 'boarding'
    WHERE TrangThai = 'scheduled'
      AND GioDi <= NOW() + INTERVAL 40 MINUTE
      AND GioDi > NOW();

    -- 2. Chuyển thành 'departed' (Đã cất cánh) khi qua Giờ Đi
    UPDATE CHUYEN_BAY
    SET TrangThai = 'departed'
    WHERE TrangThai IN ('scheduled', 'boarding')
      AND GioDi <= NOW()
      AND GioDen > NOW();

    -- 3. Chuyển thành 'arrived' (Đã hạ cánh) khi qua Giờ Đến
    UPDATE CHUYEN_BAY
    SET TrangThai = 'arrived'
    WHERE TrangThai = 'departed'
      AND GioDen <= NOW();
END$$
DELIMITER ;
