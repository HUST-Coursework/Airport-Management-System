-- ============================================================
-- CÁC TRUY VẤN NGHIỆP VỤ (BUSINESS QUERIES) CHO HỆ THỐNG
-- ============================================================

-- 1. Tìm kiếm chuyến bay theo Sân bay đi, Sân bay đến và Ngày đi
SELECT 
    cb.IDChuyenBay, 
    tb.San_Bay_Di, sb_di.TenSanBay AS TenSanBayDi,
    tb.San_Bay_Den, sb_den.TenSanBay AS TenSanBayDen,
    cb.GioDi, cb.GioDen, cb.TrangThai,
    mb.SoHieu AS SoHieuMayBay,
    hhk.TenHang
FROM CHUYEN_BAY cb
JOIN TUYEN_BAY tb ON cb.MaTuyen = tb.MaTuyen
JOIN SAN_BAY sb_di ON tb.San_Bay_Di = sb_di.MaSB
JOIN SAN_BAY sb_den ON tb.San_Bay_Den = sb_den.MaSB
JOIN MAY_BAY mb ON cb.SoHieu = mb.SoHieu
JOIN HANG_HANG_KHONG hhk ON mb.MaHang = hhk.MaHang
WHERE tb.San_Bay_Di = 'SGN' -- VD: Tân Sơn Nhất
  AND tb.San_Bay_Den = 'HAN' -- VD: Nội Bài
  -- Tối ưu: Dùng BETWEEN hoặc >= <= để tận dụng được Index trên cột GioDi thay vì dùng DATE(cb.GioDi)
  AND cb.GioDi >= '2026-07-01 00:00:00' 
  AND cb.GioDi <= '2026-07-01 23:59:59'
ORDER BY cb.GioDi ASC;

-- 2. Lấy danh sách hành khách và thông tin ghế ngồi trên một chuyến bay cụ thể
SELECT 
    hk.MaHK, hk.HoTen, hk.SDT,
    v.ViTriGhe, ghe.HangGhe,
    v.TrangThaiCheckin,
    gt.LoaiGiayTo, gt.SoGiayTo
FROM VE_MAY_BAY v
JOIN DON_DAT_VE don ON v.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
JOIN GHE_MAY_BAY ghe ON v.SoHieuMayBay = ghe.SoHieu AND v.ViTriGhe = ghe.ViTriGhe
LEFT JOIN GIAY_TO gt ON v.MaGiayTo = gt.MaGiayTo
WHERE v.IDChuyenBay = 'CB12345'
  AND v.TrangThaiVe = 'issued'
ORDER BY v.ViTriGhe ASC;

-- 3. Thống kê doanh thu bán vé theo từng chuyến bay
SELECT 
    cb.IDChuyenBay, 
    tb.San_Bay_Di, tb.San_Bay_Den,
    cb.GioDi,
    COUNT(v.MaVe) AS SoVeDaBan,
    SUM(v.GiaVe) AS TongDoanhThu
FROM CHUYEN_BAY cb
JOIN TUYEN_BAY tb ON cb.MaTuyen = tb.MaTuyen
LEFT JOIN VE_MAY_BAY v ON cb.IDChuyenBay = v.IDChuyenBay AND v.TrangThaiVe = 'issued'
GROUP BY cb.IDChuyenBay, tb.San_Bay_Di, tb.San_Bay_Den, cb.GioDi
ORDER BY TongDoanhThu DESC;

-- 4. Tra cứu lịch sử đặt vé của một hành khách bằng Email hoặc SDT
SELECT 
    don.MaDonDat, don.NgayDat, don.TrangThaiDon,
    v.MaVe, v.GiaVe, v.TrangThaiVe,
    cb.IDChuyenBay, cb.GioDi, cb.GioDen,
    tb.San_Bay_Di, tb.San_Bay_Den
FROM HANH_KHACH hk
JOIN DON_DAT_VE don ON hk.MaHK = don.MaHK
JOIN VE_MAY_BAY v ON don.MaDonDat = v.MaDonDat
JOIN CHUYEN_BAY cb ON v.IDChuyenBay = cb.IDChuyenBay
JOIN TUYEN_BAY tb ON cb.MaTuyen = tb.MaTuyen
WHERE hk.Email = 'nguyenvana@example.com' 
   OR hk.SDT = '0987654321'
ORDER BY don.NgayDat DESC;

-- 5. Xem danh sách các chuyến bay bị trễ (delayed) hoặc hủy (cancelled) trong tháng
SELECT 
    IDChuyenBay, MaTuyen, GioDi, GioDen, TrangThai
FROM CHUYEN_BAY
WHERE TrangThai IN ('delayed', 'cancelled')
  -- Tối ưu: Lọc từ đầu tháng hiện tại đến đầu tháng sau để dùng được Index
  AND GioDi >= DATE_FORMAT(CURRENT_DATE(), '%Y-%m-01')
  AND GioDi < DATE_FORMAT(CURRENT_DATE() + INTERVAL 1 MONTH, '%Y-%m-01');

-- 6. Tính tổng khối lượng hành lý ký gửi trên một chuyến bay
SELECT 
    cb.IDChuyenBay,
    COUNT(hl.MaHanhLy) AS SoKienHanhLy,
    SUM(hl.TrongLuong) AS TongTrongLuong
FROM CHUYEN_BAY cb
JOIN VE_MAY_BAY v ON cb.IDChuyenBay = v.IDChuyenBay
JOIN HANH_LY hl ON v.MaVe = hl.MaVe
WHERE cb.IDChuyenBay = 'CB12345'
GROUP BY cb.IDChuyenBay;

-- 7. Kiểm tra những ghế còn trống trên một chuyến bay (Chưa được mua và chưa bị giữ chỗ)
SELECT 
    g.SoHieu, g.ViTriGhe, g.HangGhe
FROM CHUYEN_BAY cb
JOIN MAY_BAY mb ON cb.SoHieu = mb.SoHieu
JOIN GHE_MAY_BAY g ON mb.SoHieu = g.SoHieu
WHERE cb.IDChuyenBay = 'CB12345'
  -- Loại trừ ghế đã xuất vé
  AND NOT EXISTS (
      SELECT 1 FROM VE_MAY_BAY v 
      WHERE v.IDChuyenBay = cb.IDChuyenBay 
        AND v.SoHieuMayBay = g.SoHieu 
        AND v.ViTriGhe = g.ViTriGhe 
        AND v.TrangThaiVe IN ('issued', 'checked_in')
  )
  -- Loại trừ ghế đang giữ chỗ tạm
  AND NOT EXISTS (
      SELECT 1 FROM GIU_CHO_TAM gt 
      WHERE gt.IDChuyenBay = cb.IDChuyenBay 
        AND gt.SoHieu = g.SoHieu 
        AND gt.ViTriGhe = g.ViTriGhe
        AND gt.Thoi_gian_giu_cho > NOW()
  );

-- 8. Thống kê phương thức thanh toán phổ biến
SELECT 
    PhuongThucTT, 
    COUNT(MaTT) AS SoGiaoDich, 
    SUM(So_Tien) AS TongTien
FROM THANH_TOAN
WHERE TrangThaiTT = 'completed'
GROUP BY PhuongThucTT
ORDER BY SoGiaoDich DESC;

-- 9. Tìm kiếm thông tin hành khách và vé máy bay để Check-in thông qua Số CCCD hoặc Passport
SELECT 
    hk.MaHK, hk.HoTen, hk.NgaySinh, hk.QuocTich,
    gt.LoaiGiayTo, gt.SoGiayTo,
    v.MaVe, v.TrangThaiVe, v.TrangThaiCheckin,
    cb.IDChuyenBay, cb.GioDi,
    tb.San_Bay_Di, tb.San_Bay_Den,
    v.SoHieuMayBay, v.ViTriGhe
FROM HANH_KHACH hk
JOIN GIAY_TO gt ON hk.MaHK = gt.MaHK
JOIN VE_MAY_BAY v ON gt.MaGiayTo = v.MaGiayTo
JOIN CHUYEN_BAY cb ON v.IDChuyenBay = cb.IDChuyenBay
JOIN TUYEN_BAY tb ON cb.MaTuyen = tb.MaTuyen
WHERE gt.SoGiayTo = '012345678912' -- Điền số CCCD/Passport vào đây
  -- Tối ưu: Lọc trong ngày hôm nay thay vì dùng DATE(cb.GioDi)
  AND cb.GioDi >= CURRENT_DATE() 
  AND cb.GioDi < CURRENT_DATE() + INTERVAL 1 DAY 
  AND v.TrangThaiVe = 'issued';

-- ============================================================
-- CÁC TRUY VẤN DÀNH CHO VẬN HÀNH CHUYẾN BAY (FLIGHT OPERATIONS)
-- ============================================================

-- 10. Danh sách Manifest (Danh sách hành khách bay thực tế) để giao cho Tổ bay
-- Liệt kê tất cả hành khách đã Check-in và có ghế ngồi
SELECT 
    v.ViTriGhe, ghe.HangGhe,
    hk.HoTen, hk.NgaySinh, hk.QuocTich,
    gt.SoGiayTo, gt.LoaiGiayTo,
    v.TrangThaiCheckin
FROM VE_MAY_BAY v
JOIN DON_DAT_VE don ON v.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
JOIN GHE_MAY_BAY ghe ON v.SoHieuMayBay = ghe.SoHieu AND v.ViTriGhe = ghe.ViTriGhe
LEFT JOIN GIAY_TO gt ON v.MaGiayTo = gt.MaGiayTo
WHERE v.IDChuyenBay = 'CB12345'
  AND v.TrangThaiVe = 'issued'
  AND v.TrangThaiCheckin IN ('checked_in', 'boarded')
ORDER BY v.ViTriGhe ASC;

-- 11. Báo cáo tải trọng hành lý của chuyến bay (Flight Payload Report)
-- Dùng để tính toán nhiên liệu trước khi cất cánh
SELECT 
    cb.IDChuyenBay,
    mb.SoHieu, mb.Model,
    COUNT(v.MaVe) AS TongSoKhach,
    COUNT(hl.MaHanhLy) AS TongSoKienHanhLy,
    COALESCE(SUM(hl.TrongLuong), 0) AS TongTaiTrongHanhLy_KG
FROM CHUYEN_BAY cb
JOIN MAY_BAY mb ON cb.SoHieu = mb.SoHieu
JOIN VE_MAY_BAY v ON cb.IDChuyenBay = v.IDChuyenBay AND v.TrangThaiCheckin IN ('checked_in', 'boarded')
LEFT JOIN HANH_LY hl ON v.MaVe = hl.MaVe
WHERE cb.IDChuyenBay = 'CB12345'
GROUP BY cb.IDChuyenBay, mb.SoHieu, mb.Model;

-- 12. Danh sách Phi hành đoàn (Crew Roster) thực hiện chuyến bay
SELECT 
    pc.VaiTro, nv.MaNV, nv.HoTen, vt.TenVaiTro AS LoaiNhanVien, nv.SDT
FROM PHAN_CONG pc
JOIN NHAN_VIEN_HK nv ON pc.MaNV = nv.MaNV
LEFT JOIN VAI_TRO vt ON nv.MaVaiTro = vt.MaVaiTro
WHERE pc.IDChuyenBay = 'CB12345'
ORDER BY 
    CASE pc.VaiTro 
        WHEN 'Captain' THEN 1 
        WHEN 'First Officer' THEN 2 
        WHEN 'Cabin Manager' THEN 3 
        ELSE 4 
    END;

-- 13. Danh sách khách vắng mặt (No-Show List)
-- Dùng để gọi loa thông báo trước khi đóng cửa tàu bay
SELECT 
    v.ViTriGhe, hk.HoTen, hk.SDT, v.MaVe
FROM VE_MAY_BAY v
JOIN DON_DAT_VE don ON v.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
WHERE v.IDChuyenBay = 'CB12345'
  AND v.TrangThaiVe = 'issued'
  AND v.TrangThaiCheckin = 'not_checked_in';

-- 14. Báo cáo danh sách hành khách là Trẻ em (CHD) và Em bé (INF) trên chuyến bay
-- Tiếp viên cần danh sách này để chuẩn bị dây an toàn trẻ em (infant seatbelt) và suất ăn đặc biệt
SELECT 
    v.ViTriGhe, hk.HoTen, hk.NgaySinh,
    TIMESTAMPDIFF(YEAR, hk.NgaySinh, cb.GioDi) AS Tuoi,
    CASE 
        WHEN TIMESTAMPDIFF(YEAR, hk.NgaySinh, cb.GioDi) < 2 THEN 'Infant (INF)'
        WHEN TIMESTAMPDIFF(YEAR, hk.NgaySinh, cb.GioDi) <= 12 THEN 'Child (CHD)'
        ELSE 'Adult'
    END AS PhanLoai
FROM VE_MAY_BAY v
JOIN DON_DAT_VE don ON v.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
JOIN CHUYEN_BAY cb ON v.IDChuyenBay = cb.IDChuyenBay
WHERE v.IDChuyenBay = 'CB12345'
  AND v.TrangThaiVe = 'issued'
  AND TIMESTAMPDIFF(YEAR, hk.NgaySinh, cb.GioDi) <= 12
ORDER BY v.ViTriGhe;

-- 15. Báo cáo an ninh: Danh sách hành lý cần Offload (Rút khỏi hầm hàng)
-- Các trường hợp hành khách đã Check-in, gửi hành lý nhưng không lên máy bay (No-Show at Gate)
SELECT 
    v.ViTriGhe, hk.HoTen, 
    hl.MaHanhLy, hl.TrongLuong, hl.TrangThaiKiemSoat
FROM VE_MAY_BAY v
JOIN DON_DAT_VE don ON v.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
JOIN HANH_LY hl ON v.MaVe = hl.MaVe
WHERE v.IDChuyenBay = 'CB12345'
  AND v.TrangThaiCheckin = 'checked_in' -- Đã check-in (nhưng chưa boarded)
  AND (SELECT TrangThai FROM CHUYEN_BAY WHERE IDChuyenBay = 'CB12345') IN ('boarding_closed', 'ready') -- Giả định chuyến bay chuẩn bị đóng
ORDER BY v.ViTriGhe;

-- 16. Danh sách hành khách nối chuyến (Transit Passengers) tại sân bay đến
-- Dành cho nhân viên mặt đất tại sân bay đến để hỗ trợ khách di chuyển sang cổng bay tiếp theo
SELECT 
    v1.ViTriGhe AS GheChuyen1, hk.HoTen, 
    cb1.IDChuyenBay AS ChuyenDen, tb1.San_Bay_Den AS SanBayTransit, cb1.GioDen,
    cb2.IDChuyenBay AS ChuyenTiepTheo, cb2.GioDi, cb2.CongKhoiHanh
FROM VE_MAY_BAY v1
JOIN CHUYEN_BAY cb1 ON v1.IDChuyenBay = cb1.IDChuyenBay
JOIN TUYEN_BAY tb1 ON cb1.MaTuyen = tb1.MaTuyen
JOIN DON_DAT_VE don ON v1.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
JOIN DON_DAT_VE don2 ON hk.MaHK = don2.MaHK
JOIN VE_MAY_BAY v2 ON don2.MaDonDat = v2.MaDonDat
JOIN CHUYEN_BAY cb2 ON v2.IDChuyenBay = cb2.IDChuyenBay
JOIN TUYEN_BAY tb2 ON cb2.MaTuyen = tb2.MaTuyen
WHERE v1.IDChuyenBay = 'CB12345'
  AND v1.TrangThaiVe = 'issued'
  AND v2.TrangThaiVe = 'issued'
  AND cb2.GioDi > cb1.GioDen
  AND tb1.San_Bay_Den = tb2.San_Bay_Di
  AND TIMESTAMPDIFF(HOUR, cb1.GioDen, cb2.GioDi) <= 24;

-- 17. Thống kê tải trọng khách theo từng phân hạng ghế (Cabin Class Load)
-- Phục vụ việc chuẩn bị số lượng suất ăn, báo chí, dịch vụ trên không cho Tổ bay
SELECT 
    g.HangGhe,
    COUNT(v.MaVe) AS SoKhachThucTe,
    (SELECT COUNT(*) FROM GHE_MAY_BAY WHERE SoHieu = cb.SoHieu AND HangGhe = g.HangGhe) AS TongSoGhe,
    ROUND(COUNT(v.MaVe) * 100.0 / (SELECT COUNT(*) FROM GHE_MAY_BAY WHERE SoHieu = cb.SoHieu AND HangGhe = g.HangGhe), 2) AS TyLeLapDay_PhanTram
FROM CHUYEN_BAY cb
JOIN VE_MAY_BAY v ON cb.IDChuyenBay = v.IDChuyenBay
JOIN GHE_MAY_BAY g ON v.SoHieuMayBay = g.SoHieu AND v.ViTriGhe = g.ViTriGhe
WHERE cb.IDChuyenBay = 'CB12345'
  AND v.TrangThaiCheckin IN ('checked_in', 'boarded')
GROUP BY g.HangGhe, cb.SoHieu;

-- 18. Cảnh báo giấy tờ: Danh sách hành khách có Hộ chiếu (Passport) sắp hết hạn
-- Hỗ trợ nhân viên mặt đất kiểm tra điều kiện nhập cảnh của quốc gia đến (thường yêu cầu Passport còn hạn > 6 tháng)
SELECT 
    hk.HoTen, gt.LoaiGiayTo, gt.SoGiayTo, gt.QuocGiaCap, gt.NgayHetHan,
    DATEDIFF(gt.NgayHetHan, cb.GioDi) AS SoNgayConHan
FROM VE_MAY_BAY v
JOIN DON_DAT_VE don ON v.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
JOIN GIAY_TO gt ON v.MaGiayTo = gt.MaGiayTo
JOIN CHUYEN_BAY cb ON v.IDChuyenBay = cb.IDChuyenBay
WHERE v.IDChuyenBay = 'CB12345'
  AND gt.LoaiGiayTo = 'Passport'
  AND DATEDIFF(gt.NgayHetHan, cb.GioDi) < 180 -- Dưới 6 tháng (khoảng 180 ngày)
ORDER BY SoNgayConHan ASC;

-- 19. Danh sách hành khách vắng mặt tại cửa khởi hành (Missing at Gate / Paging List)
-- Nhân viên thủ tục dùng danh sách này để phát thanh gọi tên hành khách khẩn cấp trước khi đóng cửa tàu bay
SELECT 
    v.ViTriGhe, hk.HoTen, hk.SDT, cb.CongKhoiHanh
FROM VE_MAY_BAY v
JOIN DON_DAT_VE don ON v.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
JOIN CHUYEN_BAY cb ON v.IDChuyenBay = cb.IDChuyenBay
WHERE v.IDChuyenBay = 'CB12345'
  AND v.TrangThaiVe = 'issued'
  AND v.TrangThaiCheckin = 'checked_in'; -- Đã check-in nhưng chưa boarded

-- 20. Danh sách các ghế còn trống sau khi kết thúc quá trình Check-in
-- Dùng để nhân viên Gate thực hiện Seat Upgrade cho khách VIP hoặc phân bổ lại chỗ ngồi (Reseating) cho cân bằng trọng tâm máy bay
SELECT 
    g.ViTriGhe, g.HangGhe
FROM CHUYEN_BAY cb
JOIN MAY_BAY mb ON cb.SoHieu = mb.SoHieu
JOIN GHE_MAY_BAY g ON mb.SoHieu = g.SoHieu
WHERE cb.IDChuyenBay = 'CB12345'
  AND NOT EXISTS (
      SELECT 1 FROM VE_MAY_BAY v 
      WHERE v.IDChuyenBay = cb.IDChuyenBay 
        AND v.SoHieuMayBay = g.SoHieu 
        AND v.ViTriGhe = g.ViTriGhe 
        AND v.TrangThaiCheckin IN ('checked_in', 'boarded')
  )
ORDER BY g.HangGhe, g.ViTriGhe;

-- 21. Báo cáo thu phí hành lý quá cước tại sân bay
-- Nhân viên vận hành kiểm soát doanh thu phát sinh từ hành lý nặng vượt quy định tại quầy check-in
SELECT 
    v.ViTriGhe, hk.HoTen,
    hl.MaHanhLy, hl.TrongLuong, hl.PhiHanhLy, hl.TrangThaiKiemSoat
FROM VE_MAY_BAY v
JOIN DON_DAT_VE don ON v.MaDonDat = don.MaDonDat
JOIN HANH_KHACH hk ON don.MaHK = hk.MaHK
JOIN HANH_LY hl ON v.MaVe = hl.MaVe
WHERE v.IDChuyenBay = 'CB12345'
  AND hl.TrongLuong > 23.00 -- Giả định mốc quá cước tiêu chuẩn là 23kg
  AND hl.PhiHanhLy > 0
ORDER BY hl.TrongLuong DESC;

-- 22. Tra cứu lịch trình và trạng thái các chuyến bay đến (Arrival Flights) tại một sân bay
-- Dùng cho trung tâm điều hành bay (OCC) để điều phối vị trí đỗ máy bay (Bay/Gate Assignment)
SELECT 
    cb.IDChuyenBay, mb.SoHieu, mb.Model,
    tb.San_Bay_Di, cb.GioDen, cb.TrangThai
FROM CHUYEN_BAY cb
JOIN MAY_BAY mb ON cb.SoHieu = mb.SoHieu
JOIN TUYEN_BAY tb ON cb.MaTuyen = tb.MaTuyen
WHERE tb.San_Bay_Den = 'SGN'
  -- Tối ưu: Lọc chuyến bay đến trong ngày hôm nay
  AND cb.GioDen >= CURRENT_DATE() 
  AND cb.GioDen < CURRENT_DATE() + INTERVAL 1 DAY
ORDER BY cb.GioDen ASC;

-- 23. Bản tóm tắt thông tin chuyến bay (Flight Briefing / Dispatch Release)
-- Đây là bảng tóm tắt cực kỳ quan trọng in ra cho Cơ trưởng (Captain) và Tiếp viên trưởng (Cabin Manager) trước giờ bay
SELECT 
    cb.IDChuyenBay, 
    tb.San_Bay_Di, tb.San_Bay_Den,
    cb.GioDi, cb.CongKhoiHanh,
    mb.SoHieu AS Tàu_Bay, mb.Model AS Loai_Tau_Bay,
    (SELECT COUNT(v.MaVe) FROM VE_MAY_BAY v WHERE v.IDChuyenBay = cb.IDChuyenBay AND v.TrangThaiCheckin IN ('checked_in', 'boarded')) AS Tong_Khach,
    (SELECT COUNT(hl.MaHanhLy) FROM VE_MAY_BAY v JOIN HANH_LY hl ON v.MaVe = hl.MaVe WHERE v.IDChuyenBay = cb.IDChuyenBay) AS Tong_Kien_Hanh_Ly,
    (SELECT COALESCE(SUM(hl.TrongLuong), 0) FROM VE_MAY_BAY v JOIN HANH_LY hl ON v.MaVe = hl.MaVe WHERE v.IDChuyenBay = cb.IDChuyenBay) AS Tong_Trong_Luong_Hanh_Ly
FROM CHUYEN_BAY cb
JOIN TUYEN_BAY tb ON cb.MaTuyen = tb.MaTuyen
JOIN MAY_BAY mb ON cb.SoHieu = mb.SoHieu
WHERE cb.IDChuyenBay = 'CB12345';
