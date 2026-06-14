import random
import string
from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import auth
import database
import models
import schemas

# Tạo các bảng còn thiếu (nếu có) khi khởi động
models.Base.metadata.create_all(bind=database.engine)


def _ensure_customer_column():
    """VE_MAY_BAY là bảng đã có sẵn — create_all không tự thêm cột mới.
    Thêm cột ID_Khach_Hang (nếu chưa có) để gắn vé với tài khoản khách hàng."""
    from sqlalchemy import text
    with database.engine.begin() as conn:
        exists = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = 'VE_MAY_BAY' "
            "AND column_name = 'ID_Khach_Hang'"
        )).scalar()
        if not exists:
            conn.execute(text(
                "ALTER TABLE VE_MAY_BAY ADD COLUMN ID_Khach_Hang INT NULL, "
                "ADD CONSTRAINT fk_ve_khach_hang FOREIGN KEY (ID_Khach_Hang) "
                "REFERENCES KHACH_HANG(ID_Khach_Hang)"
            ))


try:
    _ensure_customer_column()
except Exception as _e:  # pragma: no cover - chỉ log, không chặn khởi động
    print(f"[WARN] Không thể thêm cột ID_Khach_Hang: {_e}")


def seed_default_admin():
    """Tạo tài khoản quản trị mặc định nếu bảng QUAN_TRI_VIEN còn rỗng."""
    db = database.SessionLocal()
    try:
        if db.query(models.QuanTriVien).count() == 0:
            db.add(
                models.QuanTriVien(
                    Ten_dang_nhap="admin",
                    Mat_khau_hash=auth.hash_password("admin123"),
                    Ho_ten="Quản trị viên hệ thống",
                    Vai_tro="Super Admin",
                )
            )
            db.commit()
    finally:
        db.close()


seed_default_admin()

app = FastAPI(title="Flight Booking API")


# ---------------------------------------------------------------------------
# Bảo vệ API quản trị: mọi route /api/admin/* (trừ /login) cần Bearer token
# ---------------------------------------------------------------------------
def require_admin(authorization: str = Header(default="")) -> str:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Thiếu token đăng nhập")
    username = auth.verify_token(authorization[len("Bearer "):], kind="admin")
    if not username:
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn")
    return username


def require_customer(
    authorization: str = Header(default=""),
    db: Session = Depends(database.get_db),
) -> "models.KhachHang":
    """Bắt buộc khách hàng đăng nhập (token kind=customer). Trả về bản ghi KhachHang."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Vui lòng đăng nhập để tiếp tục")
    email = auth.verify_token(authorization[len("Bearer "):], kind="customer")
    if not email:
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn")
    customer = db.query(models.KhachHang).filter(models.KhachHang.Email == email).first()
    if not customer:
        raise HTTPException(401, "Tài khoản không tồn tại")
    return customer

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev only
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Quy định giá vé, hành lý & tỉ lệ ghế theo hạng.
# DB không có bảng giá nên giá được tính tất định từ thời gian bay:
#   giá Phổ thông = 590.000đ + 8.000đ/phút bay; các hạng cao hơn nhân hệ số.
# ty_le_ghe: phần sức chứa máy bay phân cho mỗi hạng (để tính ghế còn lại).
# ---------------------------------------------------------------------------
SEAT_CLASSES = {
    "Phổ thông":          {"he_so": 1.0,  "ty_le_ghe": 0.70, "xach_tay": "7kg xách tay",  "ky_gui": "23kg ký gửi"},
    "Phổ thông đặc biệt": {"he_so": 1.68, "ty_le_ghe": 0.20, "xach_tay": "10kg xách tay", "ky_gui": "32kg ký gửi"},
    "Thương gia":         {"he_so": 2.0,  "ty_le_ghe": 0.10, "xach_tay": "14kg xách tay", "ky_gui": "2 x 32kg ký gửi"},
}
DEFAULT_SEAT_CLASS = "Phổ thông"


def calc_price(gio_di: datetime, gio_den: datetime, hang_ghe: str) -> float:
    minutes = max(int((gio_den - gio_di).total_seconds() // 60), 0)
    base = 590_000 + minutes * 8_000
    return round(base * SEAT_CLASSES[hang_ghe]["he_so"], -3)


def generate_pnr(db: Session, taken: set, length: int = 6) -> str:
    """Sinh mã đặt chỗ PNR ngẫu nhiên, đảm bảo không trùng trong DB."""
    chars = string.ascii_uppercase + string.digits
    while True:
        pnr = "".join(random.choice(chars) for _ in range(length))
        exists = db.query(models.VeMayBay).filter(models.VeMayBay.Ma_ve == pnr).first()
        if not exists and pnr not in taken:
            taken.add(pnr)
            return pnr


# ---------------------------------------------------------------------------
# Bước 1: Load danh sách sân bay
# SELECT Ma_SB, Ten_SB, Thanh_pho FROM SAN_BAY
# ---------------------------------------------------------------------------
@app.get("/api/airports", response_model=List[schemas.SanBayBase])
def get_airports(db: Session = Depends(database.get_db)):
    return (
        db.query(models.SanBay.Ma_SB, models.SanBay.Ten_SB, models.SanBay.Thanh_pho)
        .order_by(models.SanBay.Thanh_pho)
        .all()
    )


# ---------------------------------------------------------------------------
# Bước 2: Tìm chuyến bay — JOIN CHUYEN_BAY + MAY_BAY + HANG_HK
# Dùng chung cho cả chiều đi và chiều về (gọi 2 lần với tham số đảo ngược)
# ---------------------------------------------------------------------------
def _flights_base_query(db: Session, departure_airport: str, arrival_airport: str):
    return (
        db.query(
            models.ChuyenBay.ID_Chuyen_Bay,
            models.ChuyenBay.So_hieu_chuyen_bay,
            models.ChuyenBay.Gio_di,
            models.ChuyenBay.Gio_den,
            models.ChuyenBay.Ma_SB_di,
            models.ChuyenBay.Ma_SB_den,
            models.HangHK.Ten_hang,
            models.HangHK.Ma_hang,
            models.MayBay.Model,
        )
        .join(models.MayBay, models.ChuyenBay.So_hieu_may_bay == models.MayBay.So_hieu)
        .join(models.HangHK, models.MayBay.Ma_hang == models.HangHK.Ma_hang)
        .filter(
            models.ChuyenBay.Ma_SB_di == departure_airport,
            models.ChuyenBay.Ma_SB_den == arrival_airport,
        )
    )


def _to_flight_result(r, seat_class: str) -> schemas.FlightSearchResult:
    cls = SEAT_CLASSES[seat_class]
    return schemas.FlightSearchResult(
        ID_Chuyen_Bay=r.ID_Chuyen_Bay,
        So_hieu_chuyen_bay=r.So_hieu_chuyen_bay,
        Gio_di=r.Gio_di,
        Gio_den=r.Gio_den,
        Thoi_gian_bay_phut=int((r.Gio_den - r.Gio_di).total_seconds() // 60),
        Ten_hang=r.Ten_hang,
        Ma_hang=r.Ma_hang,
        Model=r.Model,
        Ma_SB_di=r.Ma_SB_di,
        Ma_SB_den=r.Ma_SB_den,
        Gia_ve=calc_price(r.Gio_di, r.Gio_den, seat_class),
        Hanh_ly_xach_tay=cls["xach_tay"],
        Hanh_ly_ky_gui=cls["ky_gui"],
    )


@app.get("/api/flights/search", response_model=List[schemas.FlightSearchResult])
def search_flights(
    departure_airport: str,
    arrival_airport: str,
    departure_date: date,
    seat_class: str = DEFAULT_SEAT_CLASS,
    db: Session = Depends(database.get_db),
):
    if departure_airport == arrival_airport:
        raise HTTPException(400, "Điểm đi và điểm đến không được trùng nhau")
    if seat_class not in SEAT_CLASSES:
        raise HTTPException(400, f"Hạng ghế không hợp lệ: {seat_class}")

    rows = (
        _flights_base_query(db, departure_airport, arrival_airport)
        .filter(func.date(models.ChuyenBay.Gio_di) == departure_date)
        .order_by(models.ChuyenBay.Gio_di)
        .all()
    )
    return [_to_flight_result(r, seat_class) for r in rows]


# ---------------------------------------------------------------------------
# Bước 2 (giao diện lịch bay): trả toàn bộ chuyến trong 7 ngày của 1 tuần
# để Frontend dựng bảng timetable (mỗi hàng 1 lịch bay, mỗi cột 1 ngày).
# ---------------------------------------------------------------------------
@app.get("/api/flights/schedule", response_model=List[schemas.FlightSearchResult])
def schedule_flights(
    departure_airport: str,
    arrival_airport: str,
    week_start: date,
    seat_class: str = DEFAULT_SEAT_CLASS,
    db: Session = Depends(database.get_db),
):
    if departure_airport == arrival_airport:
        raise HTTPException(400, "Điểm đi và điểm đến không được trùng nhau")
    if seat_class not in SEAT_CLASSES:
        raise HTTPException(400, f"Hạng ghế không hợp lệ: {seat_class}")

    week_end = week_start + timedelta(days=7)  # [week_start, week_start+7)
    rows = (
        _flights_base_query(db, departure_airport, arrival_airport)
        .filter(
            models.ChuyenBay.Gio_di >= week_start,
            models.ChuyenBay.Gio_di < week_end,
        )
        .order_by(models.ChuyenBay.Gio_di)
        .all()
    )
    return [_to_flight_result(r, seat_class) for r in rows]


# ---------------------------------------------------------------------------
# Bước 2.5: Các hạng ghế & giá + SỐ GHẾ CÒN LẠI của 1 chuyến cụ thể.
#   Ghế còn lại = (sức chứa máy bay × tỉ lệ hạng) − số vé đã bán của hạng đó.
#   (VE_MAY_BAY.Hang_ghe lưu hạng ghế nên đếm được số đã bán theo hạng.)
# ---------------------------------------------------------------------------
@app.get("/api/flights/{flight_id}/fares", response_model=schemas.FlightFares)
def flight_fares(flight_id: int, db: Session = Depends(database.get_db)):
    row = (
        db.query(
            models.ChuyenBay,
            models.MayBay.Model.label("Model"),
            models.MayBay.Suc_chua.label("Suc_chua"),
            models.HangHK.Ten_hang.label("Ten_hang"),
            models.HangHK.Ma_hang.label("Ma_hang"),
        )
        .join(models.MayBay, models.ChuyenBay.So_hieu_may_bay == models.MayBay.So_hieu)
        .join(models.HangHK, models.MayBay.Ma_hang == models.HangHK.Ma_hang)
        .filter(models.ChuyenBay.ID_Chuyen_Bay == flight_id)
        .first()
    )
    if not row:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")
    cb = row.ChuyenBay

    # Số vé đã bán theo từng hạng ghế của chuyến này
    sold = dict(
        db.query(models.VeMayBay.Hang_ghe, func.count())
        .filter(models.VeMayBay.ID_Chuyen_Bay == flight_id)
        .group_by(models.VeMayBay.Hang_ghe)
        .all()
    )

    fares = []
    for hang, cfg in SEAT_CLASSES.items():
        suc_chua_hang = int((row.Suc_chua or 0) * cfg["ty_le_ghe"])
        con_lai = max(0, suc_chua_hang - sold.get(hang, 0))
        fares.append(
            schemas.FareOption(
                Hang_ghe=hang,
                Gia_ve=calc_price(cb.Gio_di, cb.Gio_den, hang),
                So_ghe_con_lai=con_lai,
                Hanh_ly_xach_tay=cfg["xach_tay"],
                Hanh_ly_ky_gui=cfg["ky_gui"],
            )
        )

    return schemas.FlightFares(
        ID_Chuyen_Bay=cb.ID_Chuyen_Bay,
        So_hieu_chuyen_bay=cb.So_hieu_chuyen_bay,
        Gio_di=cb.Gio_di,
        Gio_den=cb.Gio_den,
        Thoi_gian_bay_phut=int((cb.Gio_den - cb.Gio_di).total_seconds() // 60),
        Ten_hang=row.Ten_hang,
        Ma_hang=row.Ma_hang,
        Model=row.Model,
        Ma_SB_di=cb.Ma_SB_di,
        Ma_SB_den=cb.Ma_SB_den,
        Fares=fares,
    )


# ---------------------------------------------------------------------------
# Bước 3 & 4: Đặt vé — toàn bộ trong MỘT transaction
#   1) Kiểm tra/Thêm HANH_KHACH theo So_giay_to, lấy ID_Hanh_Khach tự sinh
#   2) INSERT VE_MAY_BAY (PNR tự sinh) cho từng hành khách × từng chặng
#   Lỗi ở bất kỳ bước nào → ROLLBACK toàn bộ
# ---------------------------------------------------------------------------
@app.post("/api/book", response_model=schemas.BookingResponse)
def book_flight(
    booking: schemas.BookingRequest,
    customer: models.KhachHang = Depends(require_customer),
    db: Session = Depends(database.get_db),
):
    if booking.Hang_ghe not in SEAT_CLASSES:
        raise HTTPException(400, f"Hạng ghế không hợp lệ: {booking.Hang_ghe}")

    def load_flight(flight_id: int) -> models.ChuyenBay:
        flight = db.get(models.ChuyenBay, flight_id)
        if not flight:
            raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")
        if flight.Gio_den <= flight.Gio_di:
            raise HTTPException(400, "Dữ liệu chuyến bay không hợp lệ (Giờ đến <= Giờ đi)")
        return flight

    flight_out = load_flight(booking.ID_Chuyen_Bay_di)
    flights = [("Chiều đi", flight_out)]

    if booking.ID_Chuyen_Bay_ve is not None:
        flight_ret = load_flight(booking.ID_Chuyen_Bay_ve)
        if (
            flight_ret.Ma_SB_di != flight_out.Ma_SB_den
            or flight_ret.Ma_SB_den != flight_out.Ma_SB_di
        ):
            raise HTTPException(400, "Chuyến về phải bay ngược hành trình chuyến đi")
        if flight_ret.Gio_di.date() < flight_out.Gio_di.date():
            raise HTTPException(400, "Ngày về phải bằng hoặc sau Ngày đi")
        if flight_ret.Gio_di <= flight_out.Gio_den:
            raise HTTPException(400, "Chuyến về phải khởi hành sau khi chuyến đi hạ cánh")
        flights.append(("Chiều về", flight_ret))

    try:
        tickets: List[schemas.TicketInfo] = []
        taken_pnrs: set = set()
        total = 0.0

        for p in booking.Hanh_khach:
            # Kiểm tra hành khách theo So_giay_to, chưa có thì INSERT
            passenger = (
                db.query(models.HanhKhach)
                .filter(models.HanhKhach.So_giay_to == p.So_giay_to)
                .first()
            )
            if not passenger:
                passenger = models.HanhKhach(
                    Ho_ten=p.Ho_ten,
                    So_giay_to=p.So_giay_to,
                    Ngay_sinh=p.Ngay_sinh,
                    Quoc_tich=p.Quoc_tich,
                    So_dien_thoai=p.So_dien_thoai,
                )
                db.add(passenger)
                db.flush()  # lấy ID_Hanh_Khach vừa tự sinh

            for chieu, flight in flights:
                gia_ve = calc_price(flight.Gio_di, flight.Gio_den, booking.Hang_ghe)
                pnr = generate_pnr(db, taken_pnrs)
                db.add(
                    models.VeMayBay(
                        Ma_ve=pnr,
                        ID_Hanh_Khach=passenger.ID_Hanh_Khach,
                        ID_Chuyen_Bay=flight.ID_Chuyen_Bay,
                        ID_Khach_Hang=customer.ID_Khach_Hang,
                        Gia_ve=gia_ve,
                        Hang_ghe=booking.Hang_ghe,
                    )
                )
                total += gia_ve
                tickets.append(
                    schemas.TicketInfo(
                        Ma_ve=pnr,
                        Ho_ten=p.Ho_ten,
                        ID_Hanh_Khach=passenger.ID_Hanh_Khach,
                        So_hieu_chuyen_bay=flight.So_hieu_chuyen_bay,
                        Chieu=chieu,
                        Gia_ve=gia_ve,
                    )
                )

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"Đặt vé thất bại, đã hoàn tác toàn bộ: {e}")

    return schemas.BookingResponse(Trang_thai="Đã thanh toán", Tong_tien=total, Ve=tickets)


# ===========================================================================
# TÀI KHOẢN KHÁCH HÀNG (đăng ký / đăng nhập / vé của tôi / huỷ vé)
# ===========================================================================
@app.post("/api/customer/register", response_model=schemas.CustomerAuthResponse, status_code=201)
def customer_register(payload: schemas.CustomerRegister, db: Session = Depends(database.get_db)):
    email = payload.Email.strip().lower()
    if "@" not in email or "." not in email:
        raise HTTPException(400, "Email không hợp lệ")
    if db.query(models.KhachHang).filter(models.KhachHang.Email == email).first():
        raise HTTPException(409, "Email này đã được đăng ký")
    kh = models.KhachHang(
        Email=email,
        Mat_khau_hash=auth.hash_password(payload.Mat_khau),
        Ho_ten=payload.Ho_ten.strip(),
        So_dien_thoai=(payload.So_dien_thoai or "").strip() or None,
    )
    db.add(kh)
    db.commit()
    db.refresh(kh)
    return schemas.CustomerAuthResponse(
        token=auth.create_token(kh.Email, kind="customer"),
        Khach_hang=schemas.CustomerOut.model_validate(kh),
    )


@app.post("/api/customer/login", response_model=schemas.CustomerAuthResponse)
def customer_login(payload: schemas.CustomerLogin, db: Session = Depends(database.get_db)):
    email = payload.Email.strip().lower()
    kh = db.query(models.KhachHang).filter(models.KhachHang.Email == email).first()
    if not kh or not auth.verify_password(payload.Mat_khau, kh.Mat_khau_hash):
        raise HTTPException(401, "Sai email hoặc mật khẩu")
    return schemas.CustomerAuthResponse(
        token=auth.create_token(kh.Email, kind="customer"),
        Khach_hang=schemas.CustomerOut.model_validate(kh),
    )


@app.get("/api/customer/me", response_model=schemas.CustomerOut)
def customer_me(customer: models.KhachHang = Depends(require_customer)):
    return schemas.CustomerOut.model_validate(customer)


@app.get("/api/customer/me/tickets", response_model=List[schemas.MyTicket])
def customer_tickets(
    customer: models.KhachHang = Depends(require_customer),
    db: Session = Depends(database.get_db),
):
    rows = (
        db.query(models.VeMayBay, models.HanhKhach, models.ChuyenBay, models.HangHK.Ten_hang)
        .join(models.HanhKhach, models.VeMayBay.ID_Hanh_Khach == models.HanhKhach.ID_Hanh_Khach)
        .join(models.ChuyenBay, models.VeMayBay.ID_Chuyen_Bay == models.ChuyenBay.ID_Chuyen_Bay)
        .join(models.MayBay, models.ChuyenBay.So_hieu_may_bay == models.MayBay.So_hieu)
        .join(models.HangHK, models.MayBay.Ma_hang == models.HangHK.Ma_hang)
        .filter(models.VeMayBay.ID_Khach_Hang == customer.ID_Khach_Hang)
        .order_by(models.VeMayBay.Ngay_dat.desc())
        .all()
    )
    return [
        schemas.MyTicket(
            Ma_ve=ve.Ma_ve,
            Ho_ten=hk.Ho_ten,
            So_hieu_chuyen_bay=cb.So_hieu_chuyen_bay,
            Ma_SB_di=cb.Ma_SB_di,
            Ma_SB_den=cb.Ma_SB_den,
            Gio_di=cb.Gio_di,
            Gio_den=cb.Gio_den,
            Ten_hang=ten_hang,
            Hang_ghe=ve.Hang_ghe,
            Gia_ve=float(ve.Gia_ve),
            Ngay_dat=ve.Ngay_dat,
            Trang_thai=ve.Trang_thai,
        )
        for ve, hk, cb, ten_hang in rows
    ]


@app.patch("/api/customer/me/tickets/{ma_ve}/cancel", response_model=schemas.MyTicket)
def customer_cancel_ticket(
    ma_ve: str,
    customer: models.KhachHang = Depends(require_customer),
    db: Session = Depends(database.get_db),
):
    ve = db.get(models.VeMayBay, ma_ve)
    if not ve or ve.ID_Khach_Hang != customer.ID_Khach_Hang:
        raise HTTPException(404, "Không tìm thấy vé này trong tài khoản của bạn")
    if str(ve.Trang_thai).startswith("Đã hủy") or str(ve.Trang_thai).startswith("Đã huỷ"):
        raise HTTPException(400, "Vé đã ở trạng thái huỷ")
    cb = db.get(models.ChuyenBay, ve.ID_Chuyen_Bay)
    if cb and cb.Gio_di <= datetime.now():
        raise HTTPException(400, "Không thể huỷ vé của chuyến đã khởi hành")
    ve.Trang_thai = "Đã hủy"
    db.commit()
    db.refresh(ve)
    hk = db.get(models.HanhKhach, ve.ID_Hanh_Khach)
    ten_hang = None
    if cb:
        mb = db.get(models.MayBay, cb.So_hieu_may_bay)
        if mb:
            hh = db.get(models.HangHK, mb.Ma_hang)
            ten_hang = hh.Ten_hang if hh else None
    return schemas.MyTicket(
        Ma_ve=ve.Ma_ve,
        Ho_ten=hk.Ho_ten if hk else "",
        So_hieu_chuyen_bay=cb.So_hieu_chuyen_bay if cb else None,
        Ma_SB_di=cb.Ma_SB_di if cb else "",
        Ma_SB_den=cb.Ma_SB_den if cb else "",
        Gio_di=cb.Gio_di if cb else datetime.now(),
        Gio_den=cb.Gio_den if cb else datetime.now(),
        Ten_hang=ten_hang,
        Hang_ghe=ve.Hang_ghe,
        Gia_ve=float(ve.Gia_ve),
        Ngay_dat=ve.Ngay_dat,
        Trang_thai=ve.Trang_thai,
    )


# ===========================================================================
# PHÂN HỆ QUẢN TRỊ (Admin / Airline App) — Manager_info.md
#   1. Quản lý danh mục Máy bay
#   2. Lên lịch Chuyến bay (chống xung đột lịch bay)
#   3. Passenger Manifest (danh sách hành khách của 1 chuyến)
# ===========================================================================

# ----- Đăng nhập (công khai) -----
@app.post("/api/admin/login", response_model=schemas.LoginResponse)
def admin_login(payload: schemas.LoginRequest, db: Session = Depends(database.get_db)):
    admin = db.get(models.QuanTriVien, payload.Ten_dang_nhap)
    if not admin or not auth.verify_password(payload.Mat_khau, admin.Mat_khau_hash):
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    return schemas.LoginResponse(
        token=auth.create_token(admin.Ten_dang_nhap, kind="admin"),
        Ten_dang_nhap=admin.Ten_dang_nhap,
        Ho_ten=admin.Ho_ten,
        Vai_tro=admin.Vai_tro,
    )


# Trạng thái máy bay được phép gán cho chuyến bay mới
AIRCRAFT_AVAILABLE = "Sẵn sàng"
# Các trạng thái chuyến bay KHÔNG chiếm dụng máy bay (không tính xung đột)
FLIGHT_INACTIVE = ("Hủy", "Cancelled", "Huỷ")
# Khoảng bay tối thiểu (phút) giữa Gio_di và Gio_den
MIN_FLIGHT_MINUTES = 30


def _aircraft_payload(mb: models.MayBay, so_chuyen: int = 0) -> schemas.AircraftOut:
    return schemas.AircraftOut(
        So_hieu=mb.So_hieu,
        Model=mb.Model,
        Suc_chua=mb.Suc_chua,
        Trang_thai_may_bay=mb.Trang_thai_may_bay,
        Ngay_bao_tri=mb.Ngay_bao_tri,
        Dung_tich_nhien_lieu=mb.Dung_tich_nhien_lieu,
        Ma_hang=mb.Ma_hang,
        Ten_hang=mb.hang_hk.Ten_hang if mb.hang_hk else None,
        So_chuyen_bay=so_chuyen,
    )


# ----- Dropdown: danh sách hãng hàng không -----
@app.get("/api/admin/airlines", response_model=List[schemas.AirlineOut],
         dependencies=[Depends(require_admin)])
def admin_airlines(db: Session = Depends(database.get_db)):
    return db.query(models.HangHK).order_by(models.HangHK.Ten_hang).all()


# ---------------------------------------------------------------------------
# Bước 1: Quản lý Máy bay — SELECT * FROM MAY_BAY [WHERE Ma_hang = ?]
# ---------------------------------------------------------------------------
@app.get("/api/admin/aircraft", response_model=schemas.PaginatedAircraft,
         dependencies=[Depends(require_admin)])
def admin_list_aircraft(
    airline: Optional[str] = None,
    available_only: bool = False,
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(database.get_db),
):
    q = db.query(models.MayBay)
    if airline:
        q = q.filter(models.MayBay.Ma_hang == airline)
    if available_only:
        q = q.filter(models.MayBay.Trang_thai_may_bay == AIRCRAFT_AVAILABLE)

    total = q.count()
    aircraft = (
        q.order_by(models.MayBay.Ma_hang, models.MayBay.So_hieu)
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    # Đếm số chuyến bay đang gán cho mỗi máy bay (để biết có xoá được không)
    counts = dict(
        db.query(models.ChuyenBay.So_hieu_may_bay, func.count())
        .group_by(models.ChuyenBay.So_hieu_may_bay)
        .all()
    )
    return schemas.PaginatedAircraft(
        items=[_aircraft_payload(mb, counts.get(mb.So_hieu, 0)) for mb in aircraft],
        total=total,
        page=page,
        limit=limit,
        pages=max(1, -(-total // limit)),  # ceil
    )


@app.post("/api/admin/aircraft", response_model=schemas.AircraftOut, status_code=201,
          dependencies=[Depends(require_admin)])
def admin_create_aircraft(
    payload: schemas.AircraftCreate, db: Session = Depends(database.get_db)
):
    if db.get(models.MayBay, payload.So_hieu):
        raise HTTPException(409, f"Số hiệu máy bay '{payload.So_hieu}' đã tồn tại")
    if not db.get(models.HangHK, payload.Ma_hang):
        raise HTTPException(400, f"Không tìm thấy hãng hàng không '{payload.Ma_hang}'")

    mb = models.MayBay(
        So_hieu=payload.So_hieu,
        Model=payload.Model,
        Suc_chua=payload.Suc_chua,
        Ma_hang=payload.Ma_hang,
        Trang_thai_may_bay=payload.Trang_thai_may_bay,
        Ngay_bao_tri=payload.Ngay_bao_tri,
        Dung_tich_nhien_lieu=payload.Dung_tich_nhien_lieu,
    )
    db.add(mb)
    db.commit()
    db.refresh(mb)
    return _aircraft_payload(mb, 0)


@app.put("/api/admin/aircraft/{so_hieu}", response_model=schemas.AircraftOut,
         dependencies=[Depends(require_admin)])
def admin_update_aircraft(
    so_hieu: str,
    payload: schemas.AircraftUpdate,
    db: Session = Depends(database.get_db),
):
    mb = db.get(models.MayBay, so_hieu)
    if not mb:
        raise HTTPException(404, f"Không tìm thấy máy bay '{so_hieu}'")
    if payload.Ma_hang and not db.get(models.HangHK, payload.Ma_hang):
        raise HTTPException(400, f"Không tìm thấy hãng hàng không '{payload.Ma_hang}'")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(mb, field, value)
    db.commit()

    so_chuyen = (
        db.query(func.count(models.ChuyenBay.ID_Chuyen_Bay))
        .filter(models.ChuyenBay.So_hieu_may_bay == so_hieu)
        .scalar()
    )
    db.refresh(mb)
    return _aircraft_payload(mb, so_chuyen)


@app.delete("/api/admin/aircraft/{so_hieu}", dependencies=[Depends(require_admin)])
def admin_delete_aircraft(so_hieu: str, db: Session = Depends(database.get_db)):
    mb = db.get(models.MayBay, so_hieu)
    if not mb:
        raise HTTPException(404, f"Không tìm thấy máy bay '{so_hieu}'")

    # Toàn vẹn dữ liệu: không xoá máy bay đang được dùng cho chuyến bay
    used = (
        db.query(func.count(models.ChuyenBay.ID_Chuyen_Bay))
        .filter(models.ChuyenBay.So_hieu_may_bay == so_hieu)
        .scalar()
    )
    if used:
        raise HTTPException(
            409,
            f"Máy bay '{so_hieu}' đang gán cho {used} chuyến bay nên không thể xoá. "
            f"Hãy chuyển trạng thái sang 'Bảo trì' hoặc 'Ngừng khai thác'.",
        )
    db.delete(mb)
    db.commit()
    return {"Trang_thai": "Đã xoá", "So_hieu": so_hieu}


# ---------------------------------------------------------------------------
# Bước 2: Lên lịch Chuyến bay
# ---------------------------------------------------------------------------
def _validate_flight(
    db: Session,
    so_hieu_may_bay: str,
    ma_sb_di: str,
    ma_sb_den: str,
    gio_di: datetime,
    gio_den: datetime,
    exclude_id: Optional[int] = None,
    require_future: bool = True,
    require_available_aircraft: bool = True,
):
    """Áp các Validation Rules của Manager_info.md cho 1 chuyến bay."""
    # Sân bay đi/đến phải tồn tại và khác nhau
    if ma_sb_di == ma_sb_den:
        raise HTTPException(400, "Điểm đi và Điểm đến không được trùng nhau")
    if not db.get(models.SanBay, ma_sb_di):
        raise HTTPException(400, f"Không tìm thấy sân bay đi '{ma_sb_di}'")
    if not db.get(models.SanBay, ma_sb_den):
        raise HTTPException(400, f"Không tìm thấy sân bay đến '{ma_sb_den}'")

    # Máy bay phải tồn tại (và khả dụng nếu là tạo mới)
    aircraft = db.get(models.MayBay, so_hieu_may_bay)
    if not aircraft:
        raise HTTPException(400, f"Không tìm thấy máy bay '{so_hieu_may_bay}'")
    if require_available_aircraft and aircraft.Trang_thai_may_bay != AIRCRAFT_AVAILABLE:
        raise HTTPException(
            400,
            f"Máy bay '{so_hieu_may_bay}' đang ở trạng thái "
            f"'{aircraft.Trang_thai_may_bay}', không thể xếp lịch bay.",
        )

    # Ràng buộc thời gian
    if require_future and gio_di <= datetime.now():
        raise HTTPException(400, "Giờ khởi hành phải ở thì tương lai")
    if gio_den < gio_di + timedelta(minutes=MIN_FLIGHT_MINUTES):
        raise HTTPException(
            400,
            f"Giờ hạ cánh phải sau Giờ khởi hành ít nhất {MIN_FLIGHT_MINUTES} phút",
        )

    # Chống xung đột lịch bay: cùng máy bay, khoảng thời gian chồng lấn
    overlap = (
        db.query(models.ChuyenBay)
        .filter(
            models.ChuyenBay.So_hieu_may_bay == so_hieu_may_bay,
            models.ChuyenBay.ID_Chuyen_Bay != (exclude_id or -1),
            or_(
                models.ChuyenBay.Trang_thai.is_(None),
                models.ChuyenBay.Trang_thai.notin_(FLIGHT_INACTIVE),
            ),
            models.ChuyenBay.Gio_di < gio_den,
            models.ChuyenBay.Gio_den > gio_di,
        )
        .first()
    )
    if overlap:
        raise HTTPException(
            409,
            f"Xung đột lịch bay: máy bay '{so_hieu_may_bay}' đã có chuyến "
            f"{overlap.So_hieu_chuyen_bay or overlap.ID_Chuyen_Bay} "
            f"({overlap.Gio_di:%d/%m %H:%M} - {overlap.Gio_den:%H:%M}) trùng khung giờ.",
        )
    return aircraft


def _flight_payload(row) -> schemas.FlightAdminOut:
    cb = row.ChuyenBay
    return schemas.FlightAdminOut(
        ID_Chuyen_Bay=cb.ID_Chuyen_Bay,
        So_hieu_chuyen_bay=cb.So_hieu_chuyen_bay,
        Gio_di=cb.Gio_di,
        Gio_den=cb.Gio_den,
        Trang_thai=cb.Trang_thai,
        So_hieu_may_bay=cb.So_hieu_may_bay,
        Model=row.Model,
        Ten_hang=row.Ten_hang,
        Ma_SB_di=cb.Ma_SB_di,
        Ma_SB_den=cb.Ma_SB_den,
        So_ve_da_ban=row.So_ve_da_ban or 0,
    )


def _flights_query(db: Session):
    sold = (
        db.query(
            models.VeMayBay.ID_Chuyen_Bay.label("cb_id"),
            func.count(models.VeMayBay.Ma_ve).label("cnt"),
        )
        .group_by(models.VeMayBay.ID_Chuyen_Bay)
        .subquery()
    )
    return (
        db.query(
            models.ChuyenBay,
            models.MayBay.Model.label("Model"),
            models.HangHK.Ten_hang.label("Ten_hang"),
            func.coalesce(sold.c.cnt, 0).label("So_ve_da_ban"),
        )
        .join(models.MayBay, models.ChuyenBay.So_hieu_may_bay == models.MayBay.So_hieu)
        .join(models.HangHK, models.MayBay.Ma_hang == models.HangHK.Ma_hang)
        .outerjoin(sold, sold.c.cb_id == models.ChuyenBay.ID_Chuyen_Bay)
    )


@app.get("/api/admin/flights", response_model=schemas.PaginatedFlights,
         dependencies=[Depends(require_admin)])
def admin_list_flights(
    airline: Optional[str] = None,
    aircraft: Optional[str] = None,
    search: Optional[str] = None,
    dep: Optional[str] = None,
    arr: Optional[str] = None,
    from_date: Optional[date] = None,
    upcoming_only: bool = False,
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(database.get_db),
):
    q = _flights_query(db)
    if airline:
        q = q.filter(models.MayBay.Ma_hang == airline)
    if aircraft:
        q = q.filter(models.ChuyenBay.So_hieu_may_bay == aircraft)
    if dep:
        q = q.filter(models.ChuyenBay.Ma_SB_di == dep)
    if arr:
        q = q.filter(models.ChuyenBay.Ma_SB_den == arr)
    if search:
        kw = f"%{search.strip()}%"
        q = q.filter(
            or_(
                models.ChuyenBay.So_hieu_chuyen_bay.like(kw),
                models.ChuyenBay.So_hieu_may_bay.like(kw),
                models.ChuyenBay.Ma_SB_di.like(kw),
                models.ChuyenBay.Ma_SB_den.like(kw),
                models.HangHK.Ten_hang.like(kw),
            )
        )
    if from_date:
        q = q.filter(func.date(models.ChuyenBay.Gio_di) >= from_date)
    if upcoming_only:
        q = q.filter(models.ChuyenBay.Gio_di >= datetime.now())

    total = q.count()
    rows = (
        q.order_by(models.ChuyenBay.Gio_di)
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return schemas.PaginatedFlights(
        items=[_flight_payload(r) for r in rows],
        total=total,
        page=page,
        limit=limit,
        pages=max(1, -(-total // limit)),  # ceil
    )


@app.post("/api/admin/flights", response_model=schemas.FlightAdminOut, status_code=201,
          dependencies=[Depends(require_admin)])
def admin_create_flight(
    payload: schemas.FlightCreate, db: Session = Depends(database.get_db)
):
    _validate_flight(
        db,
        payload.So_hieu_may_bay,
        payload.Ma_SB_di,
        payload.Ma_SB_den,
        payload.Gio_di,
        payload.Gio_den,
    )
    cb = models.ChuyenBay(
        So_hieu_chuyen_bay=payload.So_hieu_chuyen_bay,
        Gio_di=payload.Gio_di,
        Gio_den=payload.Gio_den,
        Trang_thai=payload.Trang_thai,
        So_hieu_may_bay=payload.So_hieu_may_bay,
        Ma_SB_di=payload.Ma_SB_di,
        Ma_SB_den=payload.Ma_SB_den,
    )
    db.add(cb)
    db.commit()
    row = _flights_query(db).filter(models.ChuyenBay.ID_Chuyen_Bay == cb.ID_Chuyen_Bay).first()
    return _flight_payload(row)


@app.put("/api/admin/flights/{flight_id}", response_model=schemas.FlightAdminOut,
         dependencies=[Depends(require_admin)])
def admin_update_flight(
    flight_id: int,
    payload: schemas.FlightUpdate,
    db: Session = Depends(database.get_db),
):
    cb = db.get(models.ChuyenBay, flight_id)
    if not cb:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")

    data = payload.model_dump(exclude_unset=True)
    so_hieu_may_bay = data.get("So_hieu_may_bay", cb.So_hieu_may_bay)
    ma_sb_di = data.get("Ma_SB_di", cb.Ma_SB_di)
    ma_sb_den = data.get("Ma_SB_den", cb.Ma_SB_den)
    gio_di = data.get("Gio_di", cb.Gio_di)
    gio_den = data.get("Gio_den", cb.Gio_den)

    # Khi đổi giờ/máy bay, kiểm tra lại xung đột (bỏ qua chính nó).
    # Không bắt buộc giờ tương lai khi chỉ sửa thông tin chuyến cũ.
    changing_schedule = any(
        k in data for k in ("So_hieu_may_bay", "Ma_SB_di", "Ma_SB_den", "Gio_di", "Gio_den")
    )
    if changing_schedule:
        _validate_flight(
            db, so_hieu_may_bay, ma_sb_di, ma_sb_den, gio_di, gio_den,
            exclude_id=flight_id,
            require_future=False,
            require_available_aircraft="So_hieu_may_bay" in data,
        )

    for field, value in data.items():
        setattr(cb, field, value)
    db.commit()
    row = _flights_query(db).filter(models.ChuyenBay.ID_Chuyen_Bay == flight_id).first()
    return _flight_payload(row)


@app.patch("/api/admin/flights/{flight_id}/status", response_model=schemas.FlightAdminOut,
           dependencies=[Depends(require_admin)])
def admin_update_flight_status(
    flight_id: int,
    payload: schemas.FlightStatusUpdate,
    db: Session = Depends(database.get_db),
):
    cb = db.get(models.ChuyenBay, flight_id)
    if not cb:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")
    cb.Trang_thai = payload.Trang_thai
    db.commit()
    row = _flights_query(db).filter(models.ChuyenBay.ID_Chuyen_Bay == flight_id).first()
    return _flight_payload(row)


@app.delete("/api/admin/flights/{flight_id}", dependencies=[Depends(require_admin)])
def admin_delete_flight(flight_id: int, db: Session = Depends(database.get_db)):
    cb = db.get(models.ChuyenBay, flight_id)
    if not cb:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")

    # Toàn vẹn dữ liệu: đã bán vé thì không xoá, chỉ cho phép chuyển 'Hủy'
    sold = (
        db.query(func.count(models.VeMayBay.Ma_ve))
        .filter(models.VeMayBay.ID_Chuyen_Bay == flight_id)
        .scalar()
    )
    if sold:
        raise HTTPException(
            409,
            f"Chuyến bay #{flight_id} đã bán {sold} vé nên không thể xoá. "
            f"Hãy chuyển trạng thái sang 'Hủy' (Cancelled).",
        )
    db.delete(cb)
    db.commit()
    return {"Trang_thai": "Đã xoá", "ID_Chuyen_Bay": flight_id}


# ---------------------------------------------------------------------------
# Bước 3: Passenger Manifest — JOIN VE_MAY_BAY + HANH_KHACH theo ID_Chuyen_Bay
# ---------------------------------------------------------------------------
@app.get("/api/admin/flights/{flight_id}/manifest", response_model=schemas.ManifestOut,
         dependencies=[Depends(require_admin)])
def admin_manifest(flight_id: int, db: Session = Depends(database.get_db)):
    cb = db.get(models.ChuyenBay, flight_id)
    if not cb:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")

    rows = (
        db.query(models.VeMayBay, models.HanhKhach)
        .join(
            models.HanhKhach,
            models.VeMayBay.ID_Hanh_Khach == models.HanhKhach.ID_Hanh_Khach,
        )
        .filter(models.VeMayBay.ID_Chuyen_Bay == flight_id)
        .order_by(models.VeMayBay.Hang_ghe, models.HanhKhach.Ho_ten)
        .all()
    )

    passengers = [
        schemas.ManifestPassenger(
            Ma_ve=ve.Ma_ve,
            Ho_ten=hk.Ho_ten,
            So_giay_to=hk.So_giay_to,
            Ngay_sinh=hk.Ngay_sinh,
            Quoc_tich=hk.Quoc_tich,
            So_dien_thoai=hk.So_dien_thoai,
            Hang_ghe=ve.Hang_ghe,
            Gia_ve=float(ve.Gia_ve),
            Trang_thai=ve.Trang_thai,
        )
        for ve, hk in rows
    ]
    return schemas.ManifestOut(
        ID_Chuyen_Bay=cb.ID_Chuyen_Bay,
        So_hieu_chuyen_bay=cb.So_hieu_chuyen_bay,
        Tuyen=f"{cb.Ma_SB_di} → {cb.Ma_SB_den}",
        Gio_di=cb.Gio_di,
        Gio_den=cb.Gio_den,
        So_khach=len(passengers),
        Hanh_khach=passengers,
    )
