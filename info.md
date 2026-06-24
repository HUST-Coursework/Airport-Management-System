# Luồng hoạt động hệ thống Đặt vé máy bay (FlightManagement)

Tài liệu mô tả kiến trúc, cơ sở dữ liệu và các luồng nghiệp vụ của ứng dụng
`Booking_app`. Backend dùng **FastAPI + SQL thuần** (qua `sqlalchemy.text`),
database **MySQL `FlightManagement`** (xem `Data_base/Create.sql`).

---

## 1. Kiến trúc tổng thể

Hệ thống gồm 3 tiến trình chạy song song (xem `Booking_app/run.sh`):

| Thành phần | Cổng | Vai trò |
|------------|------|---------|
| **Backend** (FastAPI) | 8000 | API + truy vấn DB. Tài liệu API: `http://localhost:8000/docs` |
| **Frontend Đặt vé** (Vite) | 5173 | Giao diện khách hàng (passenger) |
| **Frontend Quản trị** (Vite) | 5174 | Giao diện admin (airline) |

```
[Trang Đặt vé :5173]  ─┐
                       ├─► [Backend FastAPI :8000] ─► [MySQL FlightManagement]
[Trang Quản trị :5174]─┘
```

Backend kết nối DB qua biến môi trường `DATABASE_URL`
(`mysql+pymysql://root@localhost:3306/FlightManagement`).

---

## 2. Cơ sở dữ liệu

### Quan hệ chính (FK)

```
HANG_HANG_KHONG 1──* MAY_BAY 1──* CHUYEN_BAY *──1 TUYEN_BAY *──2 SAN_BAY
CHUYEN_BAY 1──* VE_MAY_BAY *──1 DON_DAT_VE *──1 HANH_KHACH
HANH_KHACH 1──* TAI_KHOAN *──1 VAI_TRO
DON_DAT_VE 1──* THANH_TOAN ;  VE_MAY_BAY 1──* HANH_LY
NHAN_VIEN_HK *──1 HANG_HANG_KHONG ;  PHAN_CONG: NHAN_VIEN_HK ↔ CHUYEN_BAY
```

### Vai trò từng bảng

| Bảng | Ý nghĩa | Khoá chính |
|------|---------|-----------|
| `VAI_TRO` | Vai trò tài khoản (`ADMIN`, `KHACHHANG`) | `MaVaiTro` |
| `TAI_KHOAN` | Tài khoản đăng nhập, trỏ tới `HANH_KHACH` (khách) hoặc `NHAN_VIEN_HK` (admin) | `MaTaiKhoan` |
| `HANH_KHACH` | Hành khách / chủ tài khoản khách | `MaHK` |
| `NHAN_VIEN_HK` | Nhân viên hãng (gồm admin) | `MaNV` |
| `HANG_HANG_KHONG` | Hãng hàng không | `MaHang` |
| `MAY_BAY` | Máy bay (Model, SucChua) thuộc 1 hãng | `SoHieu` |
| `SAN_BAY` | Sân bay (thành phố, toạ độ) | `MaSB` |
| `TUYEN_BAY` | Tuyến = cặp sân bay đi/đến + khoảng cách + thời gian bay | `MaTuyen` |
| `CHUYEN_BAY` | Chuyến bay cụ thể (giờ đi/đến, trạng thái) gắn 1 máy bay + 1 tuyến | `IDChuyenBay` |
| `DON_DAT_VE` | Đơn đặt vé của 1 khách | `MaDonDat` |
| `VE_MAY_BAY` | Vé (hạng ghế, giá, trạng thái, check-in) thuộc 1 đơn + 1 chuyến | `MaVe` |
| `THANH_TOAN` | Thanh toán cho 1 đơn | `MaTT` |
| `HANH_LY` | Hành lý gắn 1 vé | `MaHanhLy` |
| `PHAN_CONG` | Phân công nhân viên cho chuyến bay | `MaPhanCong` |

> **Lưu ý quan trọng:** Sân bay **đi/đến không nằm trực tiếp** trong `CHUYEN_BAY`
> mà nằm ở `TUYEN_BAY` (`MaSB_Di`, `MaSB_Den`). Mọi truy vấn cần điểm đi/đến đều
> phải `JOIN CHUYEN_BAY → TUYEN_BAY`.

### Enum đáng chú ý

- `CHUYEN_BAY.TrangThai`: `KeHoach` / `DangBay` / `DaHaCanh` / `BiHuy`
- `VE_MAY_BAY.HangVe`: `PhoThong` / `ThuongGia` / `HangNhat`
- `VE_MAY_BAY.TrangThaiVe`: `ChuaSuDung` / `DaSuDung` / `HoanVe`
- `DON_DAT_VE.TrangThaiDon`: `ChoThanhToan` / `DaThanhToan` / `DaHuy`
- `THANH_TOAN.TrangThaiTT`: `ThanhCong` / `ThatBai` / `DangXuLy`

---

## 3. Cơ chế xác thực (`auth.py`)

- **Mật khẩu**: băm PBKDF2-HMAC-SHA256 (có salt), lưu ở `TAI_KHOAN.MatKhauHash`.
- **Token**: chuỗi ký HMAC-SHA256 **không trạng thái** (stateless) dạng
  `payload.signature`, payload = `kind|subject|expiry`. TTL 8 giờ.
- `kind` phân tách `admin` và `customer` → token loại này **không dùng** cho loại kia.
- Mỗi request gửi header `Authorization: Bearer <token>`. Backend kiểm bằng:
  - `require_admin` → cho route `/api/admin/*`
  - `require_customer` → cho route khách (đặt vé, vé của tôi…), trả về object khách hàng.
- Khi khởi động, `seed_default_admin()` tạo sẵn tài khoản **admin / admin123** nếu DB rỗng.

---

## 4. Luồng KHÁCH HÀNG (Trang Đặt vé :5173)

### 4.1 Đăng ký / Đăng nhập
1. **Đăng ký** `POST /api/customer/register`
   → kiểm tra email tồn tại → tạo `HANH_KHACH` + `TAI_KHOAN` (vai trò `KHACHHANG`)
   → trả về token + thông tin khách.
2. **Đăng nhập** `POST /api/customer/login`
   → JOIN `TAI_KHOAN`+`HANH_KHACH` theo email → verify mật khẩu → trả token.
3. **Thông tin tôi** `GET /api/customer/me` (cần token).

### 4.2 Tìm chuyến & xem giá
1. **Danh sách sân bay** `GET /api/airports` → đổ vào ô chọn điểm đi/đến.
2. **Tìm chuyến** `GET /api/flights/search?departure_airport&arrival_airport&departure_date&seat_class`
   → JOIN `CHUYEN_BAY+TUYEN_BAY+MAY_BAY+HANG_HANG_KHONG`, lọc theo cặp sân bay + đúng ngày.
   (Biến thể `GET /api/flights/schedule` xem lịch cả tuần.)
3. **Bảng giá theo hạng ghế** `GET /api/flights/{flight_id}/fares`
   → lấy sức chứa máy bay, đếm vé đã bán theo từng hạng (`GROUP BY HangVe`),
   tính **số ghế còn lại** theo tỉ lệ ghế mỗi hạng (`SEAT_CLASSES`).

> **Giá vé** tính động bằng `calc_price()`: `(590k + số_phút_bay × 8k) × hệ_số_hạng_ghế`.
> Hệ số: Phổ thông ×1.0, Thương gia ×2.0, Hạng nhất ×2.8.

### 4.3 Đặt vé `POST /api/book` (cần đăng nhập)
1. Validate hạng ghế; nạp chuyến đi (và chuyến về nếu khứ hồi — phải bay ngược
   hành trình, ngày về ≥ ngày đi, khởi hành sau khi chuyến đi hạ cánh).
2. Trong **một transaction**:
   - Tạo `DON_DAT_VE` (`TrangThaiDon = 'DaThanhToan'`).
   - Với mỗi hành khách × mỗi chiều: sinh **PNR** (mã vé không trùng) → INSERT `VE_MAY_BAY`
     (`TrangThaiVe='ChuaSuDung'`, `TrangThaiCheckin=FALSE`).
   - Ghi `THANH_TOAN` cho tổng tiền.
   - `commit()`. Lỗi bất kỳ → `rollback()` toàn bộ.
3. Trả về `BookingResponse` (tổng tiền + danh sách vé).

### 4.4 Quản lý vé
1. **Vé của tôi** `GET /api/customer/me/tickets`
   → mọi vé qua `DON_DAT_VE.MaHK`, kèm thông tin chuyến/hãng/hạng ghế.
2. **Huỷ vé** `PATCH /api/customer/me/tickets/{ma_ve}/cancel`
   → kiểm tra vé thuộc về khách → không cho huỷ nếu chuyến đã khởi hành
   → `UPDATE VE_MAY_BAY SET TrangThaiVe='HoanVe'`.

---

## 5. Luồng QUẢN TRỊ (Trang Quản trị :5174)

### 5.1 Đăng nhập
- `POST /api/admin/login` → JOIN `TAI_KHOAN+NHAN_VIEN_HK+VAI_TRO`, lọc vai trò `ADMIN`
  → verify mật khẩu → trả token admin (kind=`admin`).
- `GET /api/admin/airlines` → danh sách hãng cho dropdown.

### 5.2 Quản lý Máy bay
| Thao tác | Endpoint |
|----------|----------|
| Danh sách (phân trang, lọc theo hãng) | `GET /api/admin/aircraft` |
| Thêm | `POST /api/admin/aircraft` (chặn trùng số hiệu, kiểm tra hãng tồn tại) |
| Sửa | `PUT /api/admin/aircraft/{so_hieu}` |
| Xoá | `DELETE /api/admin/aircraft/{so_hieu}` (chặn nếu còn gắn chuyến bay) |

> `MAY_BAY` chỉ có 4 cột thật (`SoHieu, Model, SucChua, MaHang`). Các trường
> trạng thái/bảo trì/nhiên liệu trên UI là "ảo" → backend trả mặc định và bỏ qua khi ghi.

### 5.3 Quản lý Chuyến bay
| Thao tác | Endpoint |
|----------|----------|
| Danh sách (phân trang, nhiều bộ lọc + tìm kiếm) | `GET /api/admin/flights` |
| Thêm | `POST /api/admin/flights` |
| Sửa | `PUT /api/admin/flights/{flight_id}` |
| Đổi trạng thái | `PATCH /api/admin/flights/{flight_id}/status` |
| Xoá | `DELETE /api/admin/flights/{flight_id}` (chặn nếu đã bán vé) |
| Danh sách hành khách | `GET /api/admin/flights/{flight_id}/manifest` |

Khi **tạo/sửa chuyến** (`_validate_flight`):
- Điểm đi ≠ điểm đến; sân bay & máy bay phải tồn tại.
- Giờ khởi hành ở tương lai (khi tạo); giờ hạ cánh sau giờ đi ≥ 30 phút.
- **Chống xung đột lịch**: cùng máy bay không được có 2 chuyến (chưa huỷ) trùng khung giờ.
- Cặp sân bay phải có sẵn `TUYEN_BAY` tương ứng (`_find_route`) — nếu chưa có thì báo lỗi,
  yêu cầu tạo tuyến trước.

---

## 6. Tóm tắt toàn bộ API

| Nhóm | Method | Đường dẫn | Mô tả |
|------|--------|-----------|-------|
| Chung | GET | `/api/airports` | Danh sách sân bay |
| Tìm chuyến | GET | `/api/flights/search` | Tìm chuyến theo ngày |
| Tìm chuyến | GET | `/api/flights/schedule` | Lịch bay 7 ngày |
| Tìm chuyến | GET | `/api/flights/{id}/fares` | Bảng giá theo hạng ghế |
| Đặt vé | POST | `/api/book` | Đặt vé (cần đăng nhập) |
| Khách | POST | `/api/customer/register` | Đăng ký |
| Khách | POST | `/api/customer/login` | Đăng nhập |
| Khách | GET | `/api/customer/me` | Thông tin tài khoản |
| Khách | GET | `/api/customer/me/tickets` | Vé của tôi |
| Khách | PATCH | `/api/customer/me/tickets/{ma_ve}/cancel` | Huỷ vé |
| Admin | POST | `/api/admin/login` | Đăng nhập admin |
| Admin | GET | `/api/admin/airlines` | Danh sách hãng |
| Admin | GET/POST/PUT/DELETE | `/api/admin/aircraft[/{so_hieu}]` | CRUD máy bay |
| Admin | GET/POST/PUT/DELETE | `/api/admin/flights[/{id}]` | CRUD chuyến bay |
| Admin | PATCH | `/api/admin/flights/{id}/status` | Đổi trạng thái chuyến |
| Admin | GET | `/api/admin/flights/{id}/manifest` | Danh sách hành khách |

---

## 7. Ghi chú triển khai

- Backend dùng **SQL thuần** trong `main.py` (qua các helper `_rows / _row / _exec`),
  `models.py` chỉ để **tra cứu tên bảng/cột** (không dùng ORM, không gọi `create_all`).
- Một số câu truy vấn trong `main.py` được để trống (`sql = ""`) như bài tập tự điền;
  helper no-op khi SQL rỗng nên app vẫn khởi động được.
- Tên cột hiển thị (alias trong SQL) thường khác tên cột DB — backend map lại
  trước khi trả JSON cho frontend.
