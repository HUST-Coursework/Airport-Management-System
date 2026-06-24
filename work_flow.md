# Luồng chạy ứng dụng — VNAir Booking

Tài liệu mô tả **luồng chạy (workflow)** của hệ thống đặt vé máy bay: từ lúc khởi động,
qua phân hệ Khách hàng (đặt vé) và phân hệ Quản trị (quản lý máy bay / chuyến bay).

> Mỗi bước có ghi kèm **API backend** được gọi và **(Truy vấn N)** tương ứng — chi tiết câu
> SQL xem trong [sql.md](sql.md).

---

## 1. Tổng quan kiến trúc

```
┌────────────────────────┐      ┌────────────────────────┐
│  Frontend Đặt vé        │      │  Frontend Quản trị      │
│  (React + Vite :5173)   │      │  (React + Vite :5174)   │
│  src/App.tsx            │      │  src/admin/AdminApp.tsx │
└───────────┬─────────────┘      └───────────┬─────────────┘
            │  HTTP/JSON (axios)              │  HTTP/JSON (axios + Bearer token)
            └───────────────┬─────────────────┘
                            ▼
                ┌───────────────────────────┐
                │  Backend FastAPI (:8000)   │
                │  main.py / auth.py         │
                │  models.py / schemas.py    │
                └─────────────┬──────────────┘
                              │  SQLAlchemy (pymysql)
                              ▼
                   ┌────────────────────┐
                   │  MySQL  QuanLyBay   │
                   └────────────────────┘
```

| Thành phần | Vị trí | Cổng | Vai trò |
|---|---|---|---|
| Backend API | `Booking_app/backend` | 8000 | REST API + truy vấn DB (FastAPI + SQLAlchemy) |
| Frontend Khách hàng | `Booking_app/frontend` (`vite.config.ts`) | 5173 | Tìm chuyến, đặt vé, giỏ vé, vé của tôi |
| Frontend Quản trị | `Booking_app/frontend` (`vite.admin.config.ts`) | 5174 | Quản lý máy bay, lịch bay, manifest |
| Cơ sở dữ liệu | MySQL | 3306 | Database `QuanLyBay` |

Xác thực dùng **token HMAC-SHA256 stateless** (`auth.py`): payload `kind|subject|expiry`
được ký bằng `SECRET_KEY`. `kind` là `admin` hoặc `customer` nên token 2 phân hệ **không
dùng lẫn** được. Token sống 8 giờ (`TOKEN_TTL`). Mật khẩu băm bằng PBKDF2-HMAC-SHA256 + salt.

---

## 2. Khởi động hệ thống (`run.sh`)

`run.sh` đặt biến `DATABASE_URL` rồi chạy song song 3 tiến trình: backend (uvicorn :8000),
frontend đặt vé (:5173), frontend quản trị (:5174).

Khi **backend khởi động** (`main.py` chạy từ trên xuống):

1. `models.Base.metadata.create_all(...)` — tạo các bảng còn thiếu (không động bảng đã có).
2. `_ensure_customer_column()` — kiểm tra & thêm cột `ID_Khach_Hang` vào `VE_MAY_BAY` nếu chưa
   có *(Truy vấn 1 & 2 — đây là lệnh khởi tạo schema, không liệt kê trong sql.md)*.
3. `seed_default_admin()` — nếu bảng `QUAN_TRI_VIEN` rỗng thì tạo admin mặc định
   `admin / admin123` *(Truy vấn 3)*.

Frontend khi tải lần đầu gọi `GET /api/airports` *(Truy vấn 6)* để đổ dropdown sân bay.

---

## 3. Luồng Khách hàng (Passenger app — `App.tsx`)

UI theo **5 bước** (`step`) cộng các màn hình phụ (`view`: `flow | cart | tickets | login`).

### 3.0 Xác thực khách hàng (đăng ký / đăng nhập)

```
Người dùng → AuthView (đăng nhập | đăng ký)
   POST /api/customer/login     (Truy vấn 17)     ─┐
   POST /api/customer/register  (Truy vấn 15,16)  ─┴→ trả { token, Khach_hang }
   → lưu token vào localStorage (vnair_customer_token)
   → customerApi tự gắn header  Authorization: Bearer <token>
```

- `customerApi` (axios) tự đính token vào mọi request; khi nhận **401** sẽ tự xoá token và
  phát sự kiện `customer-unauthorized` → App đăng xuất, báo hết phiên.
- Backend bảo vệ các route khách hàng bằng `require_customer` → giải mã token, rồi
  **(Truy vấn 4)** lấy bản ghi `KHACH_HANG` theo email.

### 3.1 Bước 1 — Tìm kiếm chuyến

```
Người dùng nhập: điểm đi, điểm đến, ngày đi (+ ngày về nếu khứ hồi), số khách
   → handleSearch()
   → GET /api/flights/schedule  (chiều đi)                (Truy vấn 7 + 9)
   → GET /api/flights/schedule  (chiều về, nếu khứ hồi)   (Truy vấn 7 + 9)
   → setStep(2)
```

API `schedule` trả toàn bộ chuyến trong **7 ngày của tuần** chứa ngày đã chọn (để dựng bảng
lịch bay). Không truyền `seat_class` ⇒ backend trả giá "từ" theo hạng Phổ thông.

### 3.2 Bước 2 — Bảng lịch bay tuần & chọn hạng ghế

```
Frontend gom chuyến thành các hàng (theo số hiệu + giờ), hiển thị 7 cột ngày.
Người dùng bấm 1 chuyến → mở FareModal:
   → GET /api/flights/{id}/fares   (Truy vấn 10 + 11)
   → hiển thị 3 hạng ghế: giá + SỐ GHẾ CÒN LẠI + quy định hành lý
Chọn 1 hạng → selectFlight():
   - 1 chiều  → setStep(3)
   - khứ hồi  → chọn chiều đi xong tự chuyển sang chọn chiều về, rồi setStep(3)
```

Ghế còn lại = (sức chứa máy bay × tỉ lệ hạng) − số vé đã bán của hạng đó.
Giá vé tính tất định: `590.000đ + 8.000đ/phút bay`, nhân hệ số theo hạng (`calc_price`).

### 3.3 Bước 3 — Nhập hành khách → thêm vào giỏ

```
Người dùng nhập thông tin từng hành khách (họ tên, giấy tờ, ngày sinh, quốc tịch, SĐT)
   → handlePassengerSubmit()
   → kiểm tra trùng Số giấy tờ (client-side)
   → tạo 1 CartItem (chuyến đi + chuyến về + hạng ghế + danh sách khách)
   → lưu vào localStorage (vnair_cart), setStep(1), view='cart'
```

> Lưu ý: ở bước này **chưa gọi DB** — hành trình chỉ được nạp vào **giỏ vé** phía client.

### 3.4 Giỏ vé & Thanh toán

```
view='cart' → cartCheckout()
   - Nếu CHƯA đăng nhập → chuyển sang màn đăng nhập (pendingCheckout=true),
     đăng nhập xong tự quay lại thanh toán.
   - Với MỖI hành trình trong giỏ:
        POST /api/book   (1 giao dịch / transaction riêng)
   → gộp kết quả vé, xoá giỏ, setStep(5) hiển thị xác nhận.
```

`POST /api/book` (`require_customer`) chạy **toàn bộ trong một transaction**:

1. `load_flight()` lấy & kiểm tra chuyến đi (và chuyến về nếu khứ hồi) — *(Truy vấn 12)*.
   Kiểm tra ràng buộc: chuyến về phải bay ngược hành trình, khởi hành sau khi chuyến đi hạ cánh.
2. Với mỗi hành khách: tìm theo `So_giay_to` *(Truy vấn 13)*, nếu chưa có thì `INSERT` mới
   (lấy `ID_Hanh_Khach` tự sinh).
3. Với mỗi hành khách × mỗi chặng: sinh **PNR** không trùng `generate_pnr` *(Truy vấn 5)*,
   rồi `INSERT VE_MAY_BAY` *(Truy vấn 14)* gắn `ID_Khach_Hang` của người đăng nhập.
4. Lỗi bất kỳ bước nào → `ROLLBACK` toàn bộ. Thành công → `COMMIT`.

### 3.5 Vé của tôi & Huỷ vé

```
view='tickets' → GET /api/customer/me/tickets       (Truy vấn 18)
Bấm huỷ 1 vé   → PATCH /api/customer/me/tickets/{ma_ve}/cancel
                    (Truy vấn 19,20,21,22,23,24)
```

Quy tắc huỷ: chỉ huỷ vé thuộc tài khoản mình; vé chưa ở trạng thái huỷ; chuyến **chưa khởi
hành** → `UPDATE Trang_thai = 'Đã hủy'`.

---

## 4. Luồng Quản trị (Admin app — `admin/AdminApp.tsx`)

Mọi route `/api/admin/*` (trừ `/login`) yêu cầu `Bearer token` qua `require_admin`.
`adminApi` (axios) tự gắn token; nhận 401 → đăng xuất khỏi trang admin.

### 4.1 Đăng nhập quản trị

```
AdminLogin → POST /api/admin/login   (Truy vấn 25)
   → trả { token, Ten_dang_nhap, Ho_ten, Vai_tro }
   → vào Dashboard (2 tab: "Chuyến bay" | "Máy bay")
Khi vào Dashboard nạp dropdown:
   GET /api/admin/airlines   (Truy vấn 26)
   GET /api/airports         (Truy vấn 6)
```

### 4.2 Tab Quản lý Máy bay

```
GET    /api/admin/aircraft           (Truy vấn 27 + 28)  — danh sách + phân trang + số chuyến
POST   /api/admin/aircraft           (Truy vấn 29,30,31) — thêm (chặn trùng số hiệu, hãng phải tồn tại)
PUT    /api/admin/aircraft/{so_hieu} (Truy vấn 32,33,34,35) — sửa
DELETE /api/admin/aircraft/{so_hieu} (Truy vấn 36,37,38) — xoá (chặn nếu còn gán chuyến bay)
```

Số chuyến bay của mỗi máy bay được đếm để biết có **được phép xoá** hay không (toàn vẹn dữ liệu).

### 4.3 Tab Lên lịch Chuyến bay

```
GET    /api/admin/flights              (Truy vấn 43 + 44) — danh sách + lọc (hãng/máy bay/
                                          sân bay/từ khoá/ngày) + phân trang + số vé đã bán
POST   /api/admin/flights              (Truy vấn 39-42, 45, 46) — thêm
PUT    /api/admin/flights/{id}         (Truy vấn 47, 39-42, 48, 49) — sửa
PATCH  /api/admin/flights/{id}/status  (Truy vấn 50, 51, 52) — đổi trạng thái
DELETE /api/admin/flights/{id}         (Truy vấn 53, 54, 55) — xoá (chặn nếu đã bán vé)
```

**Validation khi tạo/sửa lịch bay** (`_validate_flight`):

1. Điểm đi ≠ điểm đến; cả hai sân bay phải tồn tại *(Truy vấn 39, 40)*.
2. Máy bay phải tồn tại *(Truy vấn 41)* và đang ở trạng thái **"Sẵn sàng"**.
3. `Gio_di` ở tương lai; `Gio_den ≥ Gio_di + 30 phút`.
4. **Chống xung đột lịch bay** *(Truy vấn 42)*: cùng máy bay không được có 2 chuyến trùng khung
   giờ (bỏ qua chuyến đang sửa và các chuyến trạng thái Hủy/Cancelled).

### 4.4 Passenger Manifest

```
Bấm 1 chuyến → ManifestModal
   → GET /api/admin/flights/{id}/manifest   (Truy vấn 56, 57)
   → hiển thị danh sách hành khách (JOIN VE_MAY_BAY + HANH_KHACH)
```

---

## 5. Bảng ánh xạ Endpoint ↔ Truy vấn

| Phân hệ | Method & Endpoint | Truy vấn (xem sql.md) |
|---|---|---|
| Chung | `GET /api/airports` | 6 |
| Khách | `POST /api/customer/register` | 15, 16 |
| Khách | `POST /api/customer/login` | 17 |
| Khách | `GET /api/customer/me` | 4 *(qua require_customer)* |
| Khách | `GET /api/customer/me/tickets` | 18 |
| Khách | `PATCH /api/customer/me/tickets/{ma_ve}/cancel` | 19, 20, 21, 22, 23, 24 |
| Đặt vé | `GET /api/flights/search` | 7, 8 |
| Đặt vé | `GET /api/flights/schedule` | 7, 9 |
| Đặt vé | `GET /api/flights/{id}/fares` | 10, 11 |
| Đặt vé | `POST /api/book` | 5, 12, 13, 14 |
| Admin | `POST /api/admin/login` | 25 |
| Admin | `GET /api/admin/airlines` | 26 |
| Admin | `GET /api/admin/aircraft` | 27, 28 |
| Admin | `POST /api/admin/aircraft` | 29, 30, 31 |
| Admin | `PUT /api/admin/aircraft/{so_hieu}` | 32, 33, 34, 35 |
| Admin | `DELETE /api/admin/aircraft/{so_hieu}` | 36, 37, 38 |
| Admin | `GET /api/admin/flights` | 43, 44 |
| Admin | `POST /api/admin/flights` | 39, 40, 41, 42, 45, 46 |
| Admin | `PUT /api/admin/flights/{id}` | 47, 39, 40, 41, 42, 48, 49 |
| Admin | `PATCH /api/admin/flights/{id}/status` | 50, 51, 52 |
| Admin | `DELETE /api/admin/flights/{id}` | 53, 54, 55 |
| Admin | `GET /api/admin/flights/{id}/manifest` | 56, 57 |
| Khởi động | `_ensure_customer_column` / `seed_default_admin` | 1, 2 *(DDL)*, 3 |
