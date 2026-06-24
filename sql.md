# Các truy vấn SQL trong ứng dụng — VNAir Booking

Tổng hợp **các truy vấn mà ứng dụng dùng khi chạy** (đặc tả trong các khối
`ĐIỀN TRUY VẤN (N)` của [Booking_app/backend/main.py](Booking_app/backend/main.py)).

> **Không bao gồm** các câu lệnh khởi tạo schema (`CREATE DATABASE` / `CREATE TABLE` trong
> `Data_base/Create.sql`, `metadata.create_all`, và `ALTER TABLE` thêm cột ở Truy vấn 1–2).

Quy ước: tham số bind viết dạng `:ten_tham_so`. Tên bảng/cột theo
[models.py](Booking_app/backend/models.py):
`Hang_HK`, `San_Bay`, `May_Bay`, `CHUYEN_BAY`, `HANH_KHACH`, `QUAN_TRI_VIEN`,
`KHACH_HANG`, `VE_MAY_BAY`.

---

## A. Khởi động / bootstrap

### (3) Đếm quản trị viên để tạo admin mặc định — `seed_default_admin`
```sql
SELECT COUNT(*) FROM QUAN_TRI_VIEN;
-- nếu = 0 → INSERT admin mặc định (admin / admin123)
```

---

## B. Dữ liệu dùng chung

### (6) Danh sách sân bay — `GET /api/airports`
```sql
SELECT Ma_SB, Ten_SB, Thanh_pho
FROM San_Bay
ORDER BY Thanh_pho;
```

### (26) Danh sách hãng hàng không (dropdown admin) — `GET /api/admin/airlines`
```sql
SELECT *
FROM Hang_HK
ORDER BY Ten_hang;
```

---

## C. Xác thực & tài khoản khách hàng

### (4) Lấy khách hàng theo email (xác thực token) — `require_customer`
```sql
SELECT * FROM KHACH_HANG
WHERE Email = :email
LIMIT 1;
```

### (15) Kiểm tra email đã đăng ký chưa — `POST /api/customer/register`
```sql
SELECT * FROM KHACH_HANG
WHERE Email = :email
LIMIT 1;
```

### (16) Thêm khách hàng mới — `POST /api/customer/register`
```sql
INSERT INTO KHACH_HANG (Email, Mat_khau_hash, Ho_ten, So_dien_thoai)
VALUES (:email, :mat_khau_hash, :ho_ten, :so_dien_thoai);
```

### (17) Lấy khách hàng theo email (đăng nhập) — `POST /api/customer/login`
```sql
SELECT * FROM KHACH_HANG
WHERE Email = :email
LIMIT 1;
```

---

## D. Tìm chuyến bay & giá vé (đặt vé)

### (7) Query cơ sở tìm chuyến — `_flights_base_query`
```sql
SELECT cb.ID_Chuyen_Bay, cb.So_hieu_chuyen_bay, cb.Gio_di, cb.Gio_den,
       cb.Ma_SB_di, cb.Ma_SB_den, hk.Ten_hang, hk.Ma_hang, mb.Model
FROM CHUYEN_BAY cb
JOIN May_Bay mb ON cb.So_hieu_may_bay = mb.So_hieu
JOIN Hang_HK hk ON mb.Ma_hang = hk.Ma_hang
WHERE cb.Ma_SB_di = :departure_airport
  AND cb.Ma_SB_den = :arrival_airport;
```

### (8) Tìm chuyến theo ngày — `GET /api/flights/search`
```sql
-- (7) + lọc theo ngày đi:
... AND DATE(cb.Gio_di) = :departure_date
ORDER BY cb.Gio_di;
```

### (9) Lịch bay theo tuần — `GET /api/flights/schedule`
```sql
-- (7) + lọc trong khoảng [week_start, week_start + 7 ngày):
... AND cb.Gio_di >= :week_start
    AND cb.Gio_di <  :week_end
ORDER BY cb.Gio_di;
```

### (10) Thông tin 1 chuyến + sức chứa máy bay — `GET /api/flights/{id}/fares`
```sql
SELECT cb.*, mb.Model, mb.Suc_chua, hk.Ten_hang, hk.Ma_hang
FROM CHUYEN_BAY cb
JOIN May_Bay mb ON cb.So_hieu_may_bay = mb.So_hieu
JOIN Hang_HK hk ON mb.Ma_hang = hk.Ma_hang
WHERE cb.ID_Chuyen_Bay = :flight_id
LIMIT 1;
```

### (11) Đếm vé đã bán theo hạng ghế (tính ghế còn lại) — `GET /api/flights/{id}/fares`
```sql
SELECT Hang_ghe, COUNT(*)
FROM VE_MAY_BAY
WHERE ID_Chuyen_Bay = :flight_id
GROUP BY Hang_ghe;
```

---

## E. Đặt vé — `POST /api/book` (một transaction)

### (12) Lấy chuyến bay theo khoá chính — `load_flight`
```sql
SELECT * FROM CHUYEN_BAY
WHERE ID_Chuyen_Bay = :flight_id;
```

### (5) Kiểm tra trùng mã đặt chỗ PNR — `generate_pnr`
```sql
SELECT * FROM VE_MAY_BAY
WHERE Ma_ve = :pnr;
```

### (13) Tìm hành khách theo số giấy tờ
```sql
SELECT * FROM HANH_KHACH
WHERE So_giay_to = :so_giay_to;
-- nếu chưa có → INSERT HANH_KHACH (Ho_ten, So_giay_to, Ngay_sinh, Quoc_tich, So_dien_thoai)
```

### (14) Thêm vé máy bay
```sql
INSERT INTO VE_MAY_BAY
       (Ma_ve, ID_Hanh_Khach, ID_Chuyen_Bay, ID_Khach_Hang, Gia_ve, Hang_ghe)
VALUES (:pnr, :id_hk, :id_cb, :id_kh, :gia_ve, :hang_ghe);
```

---

## F. Vé của khách hàng

### (18) Danh sách vé của khách đang đăng nhập — `GET /api/customer/me/tickets`
```sql
SELECT ve.*, hk.*, cb.*, hhk.Ten_hang
FROM VE_MAY_BAY ve
JOIN HANH_KHACH hk ON ve.ID_Hanh_Khach = hk.ID_Hanh_Khach
JOIN CHUYEN_BAY  cb ON ve.ID_Chuyen_Bay = cb.ID_Chuyen_Bay
JOIN May_Bay     mb ON cb.So_hieu_may_bay = mb.So_hieu
JOIN Hang_HK    hhk ON mb.Ma_hang = hhk.Ma_hang
WHERE ve.ID_Khach_Hang = :id_khach_hang
ORDER BY ve.Ngay_dat DESC;
```

### (19) Lấy vé theo mã — `PATCH .../tickets/{ma_ve}/cancel`
```sql
SELECT * FROM VE_MAY_BAY
WHERE Ma_ve = :ma_ve;
```

### (20) Lấy chuyến bay của vé (kiểm tra đã khởi hành chưa)
```sql
SELECT * FROM CHUYEN_BAY
WHERE ID_Chuyen_Bay = :id_chuyen_bay;
```

### (21) Huỷ vé
```sql
UPDATE VE_MAY_BAY
SET Trang_thai = 'Đã hủy'
WHERE Ma_ve = :ma_ve;
```

### (22) Lấy hành khách của vé (dựng dữ liệu trả về)
```sql
SELECT * FROM HANH_KHACH
WHERE ID_Hanh_Khach = :id_hanh_khach;
```

### (23) Lấy máy bay của chuyến
```sql
SELECT * FROM May_Bay
WHERE So_hieu = :so_hieu;
```

### (24) Lấy hãng hàng không của máy bay
```sql
SELECT * FROM Hang_HK
WHERE Ma_hang = :ma_hang;
```

---

## G. Quản trị — Đăng nhập

### (25) Lấy quản trị viên theo tên đăng nhập — `POST /api/admin/login`
```sql
SELECT * FROM QUAN_TRI_VIEN
WHERE Ten_dang_nhap = :ten_dang_nhap;
```

---

## H. Quản trị — Quản lý Máy bay

### (27) Danh sách máy bay (lọc + phân trang) — `GET /api/admin/aircraft`
```sql
SELECT * FROM May_Bay
WHERE 1 = 1
  [AND Ma_hang = :airline]
  [AND Trang_thai_may_bay = 'Sẵn sàng']   -- khi available_only = true
ORDER BY Ma_hang, So_hieu
LIMIT :limit OFFSET :offset;              -- offset = (page - 1) * limit

-- Đếm tổng để phân trang:
SELECT COUNT(*) FROM May_Bay
WHERE 1 = 1 [AND Ma_hang = :airline] [AND Trang_thai_may_bay = 'Sẵn sàng'];
```

### (28) Đếm số chuyến bay theo từng máy bay — `GET /api/admin/aircraft`
```sql
SELECT So_hieu_may_bay, COUNT(*)
FROM CHUYEN_BAY
GROUP BY So_hieu_may_bay;
```

### (29) Kiểm tra số hiệu máy bay đã tồn tại — `POST /api/admin/aircraft`
```sql
SELECT * FROM May_Bay
WHERE So_hieu = :so_hieu;
```

### (30) Kiểm tra hãng hàng không tồn tại — `POST /api/admin/aircraft`
```sql
SELECT * FROM Hang_HK
WHERE Ma_hang = :ma_hang;
```

### (31) Thêm máy bay
```sql
INSERT INTO May_Bay
       (So_hieu, Model, Suc_chua, Ma_hang, Trang_thai_may_bay,
        Ngay_bao_tri, Dung_tich_nhien_lieu)
VALUES (:so_hieu, :model, :suc_chua, :ma_hang, :trang_thai_may_bay,
        :ngay_bao_tri, :dung_tich_nhien_lieu);
```

### (32) Lấy máy bay theo số hiệu — `PUT /api/admin/aircraft/{so_hieu}`
```sql
SELECT * FROM May_Bay
WHERE So_hieu = :so_hieu;
```

### (33) Kiểm tra hãng hàng không mới tồn tại — `PUT /api/admin/aircraft/{so_hieu}`
```sql
SELECT * FROM Hang_HK
WHERE Ma_hang = :ma_hang;
```

### (34) Cập nhật máy bay
```sql
UPDATE May_Bay
SET Model = :model, Suc_chua = :suc_chua, Ma_hang = :ma_hang,
    Trang_thai_may_bay = :trang_thai_may_bay, Ngay_bao_tri = :ngay_bao_tri,
    Dung_tich_nhien_lieu = :dung_tich_nhien_lieu      -- chỉ các cột được gửi lên
WHERE So_hieu = :so_hieu;
```

### (35) Đếm số chuyến bay của máy bay — `PUT /api/admin/aircraft/{so_hieu}`
```sql
SELECT COUNT(*) FROM CHUYEN_BAY
WHERE So_hieu_may_bay = :so_hieu;
```

### (36) Lấy máy bay theo số hiệu — `DELETE /api/admin/aircraft/{so_hieu}`
```sql
SELECT * FROM May_Bay
WHERE So_hieu = :so_hieu;
```

### (37) Đếm chuyến bay đang dùng máy bay (toàn vẹn dữ liệu) — `DELETE`
```sql
SELECT COUNT(*) FROM CHUYEN_BAY
WHERE So_hieu_may_bay = :so_hieu;
-- nếu > 0 → không cho xoá
```

### (38) Xoá máy bay
```sql
DELETE FROM May_Bay
WHERE So_hieu = :so_hieu;
```

---

## I. Quản trị — Lên lịch Chuyến bay

### (43) Query cơ sở danh sách chuyến + số vé đã bán — `_flights_query`
```sql
SELECT cb.*, mb.Model, hk.Ten_hang, COALESCE(sold.cnt, 0) AS So_ve_da_ban
FROM CHUYEN_BAY cb
JOIN May_Bay mb ON cb.So_hieu_may_bay = mb.So_hieu
JOIN Hang_HK hk ON mb.Ma_hang = hk.Ma_hang
LEFT JOIN (
    SELECT ID_Chuyen_Bay AS cb_id, COUNT(Ma_ve) AS cnt
    FROM VE_MAY_BAY
    GROUP BY ID_Chuyen_Bay
) sold ON sold.cb_id = cb.ID_Chuyen_Bay;
```

### (44) Danh sách chuyến bay (lọc + phân trang) — `GET /api/admin/flights`
```sql
-- (43) + lọc thêm (chỉ áp dụng khi tham số có giá trị):
...
WHERE 1 = 1
  [AND mb.Ma_hang = :airline]
  [AND cb.So_hieu_may_bay = :aircraft]
  [AND cb.Ma_SB_di = :dep]
  [AND cb.Ma_SB_den = :arr]
  [AND (cb.So_hieu_chuyen_bay LIKE :kw OR cb.So_hieu_may_bay LIKE :kw
        OR cb.Ma_SB_di LIKE :kw OR cb.Ma_SB_den LIKE :kw
        OR hk.Ten_hang LIKE :kw)]            -- kw = '%search%'
  [AND DATE(cb.Gio_di) >= :from_date]
  [AND cb.Gio_di >= NOW()]                   -- khi upcoming_only = true
ORDER BY cb.Gio_di
LIMIT :limit OFFSET :offset;                 -- offset = (page - 1) * limit
-- + đếm COUNT(*) tương ứng để phân trang
```

### (39) Sân bay đi tồn tại? — `_validate_flight`
```sql
SELECT * FROM San_Bay WHERE Ma_SB = :ma_sb_di;
```

### (40) Sân bay đến tồn tại? — `_validate_flight`
```sql
SELECT * FROM San_Bay WHERE Ma_SB = :ma_sb_den;
```

### (41) Máy bay tồn tại? — `_validate_flight`
```sql
SELECT * FROM May_Bay WHERE So_hieu = :so_hieu_may_bay;
```

### (42) Chống xung đột lịch bay — `_validate_flight`
```sql
SELECT * FROM CHUYEN_BAY
WHERE So_hieu_may_bay = :so_hieu_may_bay
  AND ID_Chuyen_Bay <> :exclude_id
  AND (Trang_thai IS NULL OR Trang_thai NOT IN ('Hủy', 'Cancelled', 'Huỷ'))
  AND Gio_di < :gio_den
  AND Gio_den > :gio_di
LIMIT 1;
```

### (45) Thêm chuyến bay — `POST /api/admin/flights`
```sql
INSERT INTO CHUYEN_BAY
       (So_hieu_chuyen_bay, Gio_di, Gio_den, Trang_thai,
        So_hieu_may_bay, Ma_SB_di, Ma_SB_den)
VALUES (:so_hieu_chuyen_bay, :gio_di, :gio_den, :trang_thai,
        :so_hieu_may_bay, :ma_sb_di, :ma_sb_den);
```

### (46) Lấy lại chuyến vừa tạo (kèm Model, Ten_hang, số vé) — `POST`
```sql
-- (43) WHERE cb.ID_Chuyen_Bay = :id
```

### (47) Lấy chuyến bay theo khoá chính — `PUT /api/admin/flights/{id}`
```sql
SELECT * FROM CHUYEN_BAY WHERE ID_Chuyen_Bay = :flight_id;
```

### (48) Cập nhật chuyến bay — `PUT /api/admin/flights/{id}`
```sql
UPDATE CHUYEN_BAY
SET So_hieu_chuyen_bay = :..., So_hieu_may_bay = :...,
    Ma_SB_di = :..., Ma_SB_den = :..., Gio_di = :..., Gio_den = :...
                                            -- chỉ các cột được gửi lên
WHERE ID_Chuyen_Bay = :flight_id;
```

### (49) Lấy lại chuyến sau khi cập nhật — `PUT`
```sql
-- (43) WHERE cb.ID_Chuyen_Bay = :flight_id
```

### (50) Lấy chuyến bay — `PATCH /api/admin/flights/{id}/status`
```sql
SELECT * FROM CHUYEN_BAY WHERE ID_Chuyen_Bay = :flight_id;
```

### (51) Đổi trạng thái chuyến bay
```sql
UPDATE CHUYEN_BAY
SET Trang_thai = :trang_thai
WHERE ID_Chuyen_Bay = :flight_id;
```

### (52) Lấy lại chuyến sau khi đổi trạng thái — `PATCH`
```sql
-- (43) WHERE cb.ID_Chuyen_Bay = :flight_id
```

### (53) Lấy chuyến bay — `DELETE /api/admin/flights/{id}`
```sql
SELECT * FROM CHUYEN_BAY WHERE ID_Chuyen_Bay = :flight_id;
```

### (54) Đếm vé đã bán của chuyến (toàn vẹn dữ liệu) — `DELETE`
```sql
SELECT COUNT(*) FROM VE_MAY_BAY
WHERE ID_Chuyen_Bay = :flight_id;
-- nếu > 0 → không cho xoá (chỉ cho chuyển 'Hủy')
```

### (55) Xoá chuyến bay
```sql
DELETE FROM CHUYEN_BAY WHERE ID_Chuyen_Bay = :flight_id;
```

---

## J. Quản trị — Passenger Manifest

### (56) Lấy chuyến bay — `GET /api/admin/flights/{id}/manifest`
```sql
SELECT * FROM CHUYEN_BAY WHERE ID_Chuyen_Bay = :flight_id;
```

### (57) Danh sách hành khách của chuyến — `GET /api/admin/flights/{id}/manifest`
```sql
SELECT ve.*, hk.*
FROM VE_MAY_BAY ve
JOIN HANH_KHACH hk ON ve.ID_Hanh_Khach = hk.ID_Hanh_Khach
WHERE ve.ID_Chuyen_Bay = :flight_id
ORDER BY ve.Hang_ghe, hk.Ho_ten;
```
