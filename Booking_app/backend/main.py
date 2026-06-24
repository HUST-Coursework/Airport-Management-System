import random
import re
import string
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

import auth
import database
import schemas

app = FastAPI(title="Flight Booking API (flight_booking)")

def _rows(db: Session, sql: str, params: dict | None = None):
    """Chạy 1 câu SELECT, trả về list dòng (mỗi dòng là dict-like, đọc row["Cot"])."""
    if not sql or not sql.strip():
        return []
    return db.execute(text(sql), params or {}).mappings().all()


def _row(db: Session, sql: str, params: dict | None = None):
    rows = _rows(db, sql, params)
    return rows[0] if rows else None


def _exec(db: Session, sql: str, params: dict | None = None):
    """Chạy INSERT/UPDATE/DELETE (KHÔNG tự commit — gọi db.commit() ở ngoài)."""
    if sql and sql.strip():
        db.execute(text(sql), params or {})


def _gen(prefix: str = "", n: int = 6) -> str:
    """Sinh khoá VARCHAR ngẫu nhiên, vd _gen('DD') -> 'DD7KX9Q2'."""
    return prefix + "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(n))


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
) -> SimpleNamespace:
    """Bắt buộc khách hàng đăng nhập. Trả về object có: MaHK, ID_Khach_Hang,
    MaTaiKhoan, Email, Ho_ten, So_dien_thoai."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Vui lòng đăng nhập để tiếp tục")
    email = auth.verify_token(authorization[len("Bearer "):], kind="customer")
    if not email:
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn")
    # Lấy khách hàng (HANH_KHACH) gắn với tài khoản (TAI_KHOAN).
    # Auth lật chiều khoá: HANH_KHACH.MaTaiKhoan -> TAI_KHOAN.MaTaiKhoan.
    sql = """
        SELECT hk.MaHK, hk.Email, hk.HoTen, hk.SDT, tk.MaTaiKhoan
        FROM TAI_KHOAN tk
        JOIN HANH_KHACH hk ON hk.MaTaiKhoan = tk.MaTaiKhoan
        WHERE tk.TenDangNhap = :email AND tk.MaVaiTro = :role
    """
    row = _row(db, sql, {"email": email, "role": ROLE_CUSTOMER})
    if not row:
        raise HTTPException(401, "Tài khoản không tồn tại")
    return SimpleNamespace(
        MaHK=row["MaHK"],
        ID_Khach_Hang=row["MaHK"],
        MaTaiKhoan=row["MaTaiKhoan"],
        Email=row["Email"],
        Ho_ten=row["HoTen"],
        So_dien_thoai=row["SDT"],
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev only
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROLE_ADMIN = "ADMIN"
ROLE_CUSTOMER = "KHACHHANG"

# -------------------------------------------------------------------
SEAT_CLASSES = {
    "Phổ thông":  {"enum": "PhoThong",  "he_so": 1.0, "ty_le_ghe": 0.70, "xach_tay": "7kg xách tay",  "ky_gui": "23kg ký gửi"},
    "Thương gia": {"enum": "ThuongGia", "he_so": 2.0, "ty_le_ghe": 0.20, "xach_tay": "14kg xách tay", "ky_gui": "2 x 32kg ký gửi"},
    "Hạng nhất":  {"enum": "HangNhat",  "he_so": 2.8, "ty_le_ghe": 0.10, "xach_tay": "18kg xách tay", "ky_gui": "2 x 32kg ký gửi"},
}
DEFAULT_SEAT_CLASS = "Phổ thông"
ENUM_TO_DISPLAY = {cfg["enum"]: ten for ten, cfg in SEAT_CLASSES.items()}

# Trạng thái vé (VE_MAY_BAY.TrangThaiVe) → nhãn hiển thị cho UI
TICKET_STATUS_DISPLAY = {"ChuaSuDung": "Đã thanh toán", "DaSuDung": "Đã sử dụng", "HoanVe": "Đã hủy"}

# Trạng thái chuyến bay: nhãn Frontend → enum CHUYEN_BAY.TrangThai
FLIGHT_STATUS_TO_DB = {
    "Scheduled": "KeHoach", "Đúng giờ": "KeHoach", "KeHoach": "KeHoach",
    "Delayed": "KeHoach",
    "Boarding": "DangBay", "Departed": "DangBay", "DangBay": "DangBay",
    "Arrived": "DaHaCanh", "DaHaCanh": "DaHaCanh",
    "Hủy": "BiHuy", "Huỷ": "BiHuy", "Cancelled": "BiHuy", "BiHuy": "BiHuy",
}
FLIGHT_CANCELLED = "BiHuy"


def to_db_flight_status(s: str | None) -> str:
    return FLIGHT_STATUS_TO_DB.get(s or "", "KeHoach")


def calc_price(gio_di: datetime, gio_den: datetime, hang_ghe: str) -> float:
    minutes = max(int((gio_den - gio_di).total_seconds() // 60), 0)
    base = 590_000 + minutes * 8_000
    return round(base * SEAT_CLASSES[hang_ghe]["he_so"], -3)


def fare_for(db: Session, flight_id: str, gio_di, gio_den, hang_enum: str) -> float:
    """Giá vé 1 hạng: ưu tiên GIA_CHUYEN_BAY, thiếu thì tính động (fallback)."""
    row = _row(db, "SELECT GiaGoc FROM GIA_CHUYEN_BAY WHERE IDChuyenBay = :id AND HangGhe = :h",
               {"id": flight_id, "h": hang_enum})
    if row and row["GiaGoc"] is not None:
        return float(row["GiaGoc"])
    display = ENUM_TO_DISPLAY.get(hang_enum, DEFAULT_SEAT_CLASS)
    return calc_price(gio_di, gio_den, display)


SEAT_LETTERS = "ABCDEF"


def generate_seats(suc_chua: int):
    """Sinh sơ đồ ghế cho 1 máy bay: chia theo tỉ lệ hạng, đánh số hàng × 6 ghế.
    Trả về list (ViTriGhe, HangGhe_enum), vd ('1A','HangNhat')."""
    suc_chua = max(int(suc_chua or 0), 0)
    n_first = int(suc_chua * SEAT_CLASSES["Hạng nhất"]["ty_le_ghe"])
    n_business = int(suc_chua * SEAT_CLASSES["Thương gia"]["ty_le_ghe"])
    seats = []
    for i in range(suc_chua):
        if i < n_first:
            hang = "HangNhat"
        elif i < n_first + n_business:
            hang = "ThuongGia"
        else:
            hang = "PhoThong"
        row_no = i // len(SEAT_LETTERS) + 1
        letter = SEAT_LETTERS[i % len(SEAT_LETTERS)]
        seats.append((f"{row_no}{letter}", hang))
    return seats


def seed_aircraft_seats(db: Session, so_hieu: str, suc_chua: int):
    """Ghi sơ đồ ghế GHE_MAY_BAY cho 1 máy bay (gọi khi tạo máy bay)."""
    for vi_tri, hang in generate_seats(suc_chua):
        _exec(db, "INSERT INTO GHE_MAY_BAY (SoHieu, ViTriGhe, HangGhe) VALUES (:s, :v, :h)",
              {"s": so_hieu, "v": vi_tri, "h": hang})


def seed_flight_fares(db: Session, flight_id: str, gio_di, gio_den):
    """Ghi giá GIA_CHUYEN_BAY cho cả 3 hạng của 1 chuyến (gọi khi tạo chuyến)."""
    for ten, cfg in SEAT_CLASSES.items():
        _exec(db, """INSERT INTO GIA_CHUYEN_BAY (IDChuyenBay, HangGhe, GiaGoc)
                     VALUES (:id, :h, :gia)""",
              {"id": flight_id, "h": cfg["enum"], "gia": calc_price(gio_di, gio_den, ten)})


def parse_seat(vi_tri: str):
    """'10A' -> (10, 'A'). Dùng để dựng sơ đồ ghế theo hàng × cột."""
    m = re.match(r"(\d+)([A-Za-z]+)", vi_tri or "")
    return (int(m.group(1)), m.group(2).upper()) if m else (0, vi_tri or "")


def available_seats(db: Session, flight_id: str, aircraft: str, hang_enum: str):
    """Danh sách ViTriGhe còn trống của 1 hạng trên 1 chuyến
    (= ghế của máy bay − vé đã bán chưa hoàn − ghế đang được giữ chỗ)."""
    sql = """
        SELECT g.ViTriGhe
        FROM GHE_MAY_BAY g
        WHERE g.SoHieu = :ac AND g.HangGhe = :h
          AND NOT EXISTS (
              SELECT 1 FROM VE_MAY_BAY v
              WHERE v.IDChuyenBay = :fid AND v.SoHieuMayBay = g.SoHieu
                AND v.ViTriGhe = g.ViTriGhe AND v.TrangThaiVe <> 'HoanVe')
          AND NOT EXISTS (
              SELECT 1 FROM GIU_CHO_TAM h
              WHERE h.IDChuyenBay = :fid AND h.SoHieu = g.SoHieu
                AND h.ViTriGhe = g.ViTriGhe AND h.Thoi_gian_giu_cho > NOW())
        ORDER BY g.ViTriGhe
    """
    return [r["ViTriGhe"] for r in _rows(db, sql, {"ac": aircraft, "h": hang_enum, "fid": flight_id})]


def free_seats_map(db: Session, flight_id: str, aircraft: str):
    """Dict {ViTriGhe: HangGhe_enum} cho MỌI ghế còn trống của chuyến (mọi hạng).
    Dùng khi đặt vé cho phép mỗi khách chọn ghế ở hạng khác nhau."""
    sql = """
        SELECT g.ViTriGhe, g.HangGhe
        FROM GHE_MAY_BAY g
        WHERE g.SoHieu = :ac
          AND NOT EXISTS (
              SELECT 1 FROM VE_MAY_BAY v
              WHERE v.IDChuyenBay = :fid AND v.SoHieuMayBay = g.SoHieu
                AND v.ViTriGhe = g.ViTriGhe AND v.TrangThaiVe <> 'HoanVe')
          AND NOT EXISTS (
              SELECT 1 FROM GIU_CHO_TAM h
              WHERE h.IDChuyenBay = :fid AND h.SoHieu = g.SoHieu
                AND h.ViTriGhe = g.ViTriGhe AND h.Thoi_gian_giu_cho > NOW())
        ORDER BY g.ViTriGhe
    """
    return {r["ViTriGhe"]: r["HangGhe"]
            for r in _rows(db, sql, {"ac": aircraft, "fid": flight_id})}


def generate_pnr(db: Session, taken: set, length: int = 6) -> str:
    """Sinh mã vé (PNR) không trùng trong DB."""
    while True:
        pnr = _gen("", length)
        # ───────────── ĐIỀN TRUY VẤN (2) ─────────────
        # Kiểm tra PNR đã tồn tại trong VE_MAY_BAY chưa:
        sql = "SELECT MaVe FROM VE_MAY_BAY WHERE MaVe = :pnr"
        exists = _row(db, sql, {"pnr": pnr})
        # ──────────────────────────────────────────────
        if not exists and pnr not in taken:
            taken.add(pnr)
            return pnr


def seed_default_admin():
    """Tạo vai trò + tài khoản quản trị mặc định (admin / admin123) nếu chưa có.
    DB FlightManagement ban đầu rỗng nên cần seed để đăng nhập admin được."""
    db = database.SessionLocal()
    try:
        # ───────────── ĐIỀN TRUY VẤN (3) ─────────────
        # (a) Thêm 2 vai trò nếu chưa có:
        
        sql_roles = """
            INSERT IGNORE INTO VAI_TRO (MaVaiTro, TenVaiTro) VALUES
                (:r_admin, 'Quản trị viên'),
                (:r_cust,  'Khách hàng')
        """
        _exec(db, sql_roles, {"r_admin": ROLE_ADMIN, "r_cust": ROLE_CUSTOMER})

        # (b) Đếm tài khoản admin hiện có:
        sql_count = "SELECT COUNT(*) AS n FROM TAI_KHOAN WHERE MaVaiTro = :role"
        cnt_row = _row(db, sql_count, {"role": ROLE_ADMIN})
        # ──────────────────────────────────────────────
        so_admin = int(cnt_row["n"]) if cnt_row else None
        if so_admin == 0:
            # ───────────── ĐIỀN TRUY VẤN (4) ─────────────
            # Tạo tài khoản admin mặc định (MaNV/MaHK để NULL):
            sql_admin = "INSERT INTO TAI_KHOAN (MaTaiKhoan, TenDangNhap, MatKhauHash, MaVaiTro) VALUES (:ma_tk,'admin',:hash,:role)"
            _exec(db, sql_admin, {
                "ma_tk": _gen("TK"),
                "hash": auth.hash_password("admin123"),
                "role": ROLE_ADMIN,
            })
            # ──────────────────────────────────────────────
        db.commit()
    except Exception as _e:  # pragma: no cover - chỉ log, không chặn khởi động
        db.rollback()
        print(f"[WARN] seed_default_admin lỗi: {_e}")
    finally:
        db.close()


try:
    seed_default_admin()
except Exception as _e:  # pragma: no cover
    print(f"[WARN] Không thể seed admin: {_e}")


# ===========================================================================
# DỮ LIỆU DÙNG CHUNG
# ===========================================================================
@app.get("/api/airports", response_model=List[schemas.SanBayBase])
def get_airports(db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (5) ─────────────
    # Danh sách sân bay. Cột cần trả (alias đúng tên schema): Ma_SB, Ten_SB, Thanh_pho
    sql = "SELECT MaSB AS Ma_SB, TenSanBay AS Ten_SB, ThanhPho AS Thanh_pho FROM SAN_BAY ORDER BY ThanhPho"
    rows = _rows(db, sql)
    # ──────────────────────────────────────────────
    return [schemas.SanBayBase(**r) for r in rows]


# ===========================================================================
# TÌM CHUYẾN BAY & GIÁ VÉ (đặt vé)
#   Sân bay đi/đến nằm ở TUYEN_BAY (CHUYEN_BAY.MaTuyen → TUYEN_BAY.San_Bay_Di/San_Bay_Den).
# ===========================================================================
def _to_flight_result(r, seat_class: str, gia_ve: float) -> schemas.FlightSearchResult:
    cls = SEAT_CLASSES[seat_class]
    return schemas.FlightSearchResult(
        ID_Chuyen_Bay=r["ID_Chuyen_Bay"],
        So_hieu_chuyen_bay=r["So_hieu_chuyen_bay"],
        Gio_di=r["Gio_di"],
        Gio_den=r["Gio_den"],
        Thoi_gian_bay_phut=int((r["Gio_den"] - r["Gio_di"]).total_seconds() // 60),
        Ten_hang=r["Ten_hang"],
        Ma_hang=r["Ma_hang"],
        Model=r["Model"],
        Ma_SB_di=r["Ma_SB_di"],
        Ma_SB_den=r["Ma_SB_den"],
        Gia_ve=gia_ve,
        Hanh_ly_xach_tay=cls["xach_tay"],
        Hanh_ly_ky_gui=cls["ky_gui"],
    )


def _flights_to_results(db, rows, seat_class: str):
    hang_enum = SEAT_CLASSES[seat_class]["enum"]
    return [
        _to_flight_result(
            r, seat_class,
            fare_for(db, r["ID_Chuyen_Bay"], r["Gio_di"], r["Gio_den"], hang_enum),
        )
        for r in rows
    ]


# Các cột (alias) mà query tìm chuyến cần trả ra cho _to_flight_result:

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
    # ───────────── ĐIỀN TRUY VẤN (6) ─────────────
    # Tìm chuyến theo sân bay đi/đến + đúng NGÀY đi:
    sql = """
        SELECT cb.IDChuyenBay AS ID_Chuyen_Bay,
               cb.SoHieuCB    AS So_hieu_chuyen_bay,
               cb.GioDi       AS Gio_di,
               cb.GioDen      AS Gio_den,
               hhk.TenHang    AS Ten_hang,
               hhk.MaHang     AS Ma_hang,
               mb.Model       AS Model,
               tb.San_Bay_Di  AS Ma_SB_di,
               tb.San_Bay_Den AS Ma_SB_den
        FROM CHUYEN_BAY cb
        JOIN TUYEN_BAY tb       ON tb.MaTuyen = cb.MaTuyen
        JOIN MAY_BAY mb         ON mb.SoHieu = cb.SoHieu
        JOIN HANG_HANG_KHONG hhk ON hhk.MaHang = mb.MaHang
        WHERE tb.San_Bay_Di = :dep AND tb.San_Bay_Den = :arr
        AND DATE(cb.GioDi) = :departure_date
        ORDER BY cb.GioDi
    """
    rows = _rows(db, sql, {
        "dep": departure_airport, "arr": arrival_airport, "departure_date": departure_date,
    })
    # ──────────────────────────────────────────────
    return _flights_to_results(db, rows, seat_class)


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
    week_end = week_start + timedelta(days=7)
    # ───────────── ĐIỀN TRUY VẤN (7) ─────────────
    # Lịch bay 7 ngày: lọc theo khoảng tuần:
    #  
    sql = """
        SELECT cb.IDChuyenBay AS ID_Chuyen_Bay,
               cb.SoHieuCB    AS So_hieu_chuyen_bay,
               cb.GioDi       AS Gio_di,
               cb.GioDen      AS Gio_den,
               hhk.TenHang    AS Ten_hang,
               hhk.MaHang     AS Ma_hang,
               mb.Model       AS Model,
               tb.San_Bay_Di  AS Ma_SB_di,
               tb.San_Bay_Den AS Ma_SB_den
        FROM CHUYEN_BAY cb
        JOIN TUYEN_BAY tb       ON tb.MaTuyen = cb.MaTuyen
        JOIN MAY_BAY mb         ON mb.SoHieu = cb.SoHieu
        JOIN HANG_HANG_KHONG hhk ON hhk.MaHang = mb.MaHang
        WHERE tb.San_Bay_Di = :dep AND tb.San_Bay_Den = :arr
        AND cb.GioDi >= :week_start AND cb.GioDi < :week_end
        ORDER BY cb.GioDi
    """
    rows = _rows(db, sql, {
        "dep": departure_airport, "arr": arrival_airport,
        "week_start": week_start, "week_end": week_end,
    })
    # ──────────────────────────────────────────────
    return _flights_to_results(db, rows, seat_class)


@app.get("/api/flights/{flight_id}/fares", response_model=schemas.FlightFares)
def flight_fares(flight_id: str, db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (8) ─────────────
    # Thông tin 1 chuyến + sức chứa máy bay + hãng + sân bay (qua TUYEN_BAY).
    sql = """
        SELECT
            cb.SoHieu as So_hieu_may_bay,
            cb.IDChuyenBay as ID_Chuyen_Bay,
            cb.SoHieuCB as So_hieu_chuyen_bay,
            cb.GioDi as Gio_di,
            cb.GioDen as Gio_den,
            hhk.TenHang as Ten_hang,
            hhk.MaHang as Ma_hang,
            mb.Model as Model,
            tb.San_Bay_Di as Ma_SB_di,
            tb.San_Bay_Den as Ma_SB_den
        FROM CHUYEN_BAY cb
        JOIN MAY_BAY mb on mb.SoHieu = cb.SoHieu
        JOIN HANG_HANG_KHONG hhk on hhk.MaHang = mb.MaHang
        JOIN TUYEN_BAY tb on tb.MaTuyen = cb.MaTuyen
        WHERE cb.IDChuyenBay = :flight_id
            """
    row = _row(db, sql, {"flight_id": flight_id})
    # ──────────────────────────────────────────────
    if not row:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")

    # Số ghế CÒN LẠI theo từng hạng = ghế của máy bay − vé đã bán (chưa hoàn)
    # − ghế đang được giữ chỗ tạm. Tính trực tiếp trên GHE_MAY_BAY.
    sql = """
        SELECT g.HangGhe AS hang, COUNT(*) AS con
        FROM GHE_MAY_BAY g
        WHERE g.SoHieu = :ac
          AND NOT EXISTS (
              SELECT 1 FROM VE_MAY_BAY v
              WHERE v.IDChuyenBay = :flight_id AND v.SoHieuMayBay = g.SoHieu
                AND v.ViTriGhe = g.ViTriGhe AND v.TrangThaiVe <> 'HoanVe')
          AND NOT EXISTS (
              SELECT 1 FROM GIU_CHO_TAM h
              WHERE h.IDChuyenBay = :flight_id AND h.SoHieu = g.SoHieu
                AND h.ViTriGhe = g.ViTriGhe AND h.Thoi_gian_giu_cho > NOW())
        GROUP BY g.HangGhe
    """
    avail_rows = _rows(db, sql, {"ac": row["So_hieu_may_bay"], "flight_id": flight_id})
    con_lai_map = {r["hang"]: int(r["con"]) for r in avail_rows}

    fares = []
    for hang, cfg in SEAT_CLASSES.items():
        fares.append(schemas.FareOption(
            Hang_ghe=hang,
            Gia_ve=fare_for(db, flight_id, row["Gio_di"], row["Gio_den"], cfg["enum"]),
            So_ghe_con_lai=con_lai_map.get(cfg["enum"], 0),
            Hanh_ly_xach_tay=cfg["xach_tay"],
            Hanh_ly_ky_gui=cfg["ky_gui"],
        ))

    return schemas.FlightFares(
        ID_Chuyen_Bay=row["ID_Chuyen_Bay"],
        So_hieu_chuyen_bay=row["So_hieu_chuyen_bay"],
        Gio_di=row["Gio_di"],
        Gio_den=row["Gio_den"],
        Thoi_gian_bay_phut=int((row["Gio_den"] - row["Gio_di"]).total_seconds() // 60),
        Ten_hang=row["Ten_hang"],
        Ma_hang=row["Ma_hang"],
        Model=row["Model"],
        Ma_SB_di=row["Ma_SB_di"],
        Ma_SB_den=row["Ma_SB_den"],
        Fares=fares,
    )

@app.get("/api/flights/{flight_id}/seatmap", response_model=schemas.SeatMap)
def flight_seatmap(flight_id: str, db: Session = Depends(database.get_db)):
    """Sơ đồ ghế của 1 chuyến: mọi ghế của máy bay + hạng + còn trống hay không
    (đã bán chưa hoàn hoặc đang bị giữ chỗ tạm = không còn trống)."""
    flight = _row(db, """
        SELECT cb.SoHieu AS ac, cb.SoHieuCB AS so_hieu_cb, cb.GioDi AS gio_di, cb.GioDen AS gio_den
        FROM CHUYEN_BAY cb WHERE cb.IDChuyenBay = :id
    """, {"id": flight_id})
    if not flight:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")
    ac = flight["ac"]
    # Giá theo từng hạng (tính 1 lần) để gắn vào mỗi ghế.
    price_by_enum = {cfg["enum"]: fare_for(db, flight_id, flight["gio_di"], flight["gio_den"], cfg["enum"])
                     for cfg in SEAT_CLASSES.values()}
    rows = _rows(db, """
        SELECT g.ViTriGhe, g.HangGhe,
          (EXISTS (SELECT 1 FROM VE_MAY_BAY v
                   WHERE v.IDChuyenBay = :id AND v.SoHieuMayBay = g.SoHieu
                     AND v.ViTriGhe = g.ViTriGhe AND v.TrangThaiVe <> 'HoanVe')
           OR EXISTS (SELECT 1 FROM GIU_CHO_TAM h
                   WHERE h.IDChuyenBay = :id AND h.SoHieu = g.SoHieu
                     AND h.ViTriGhe = g.ViTriGhe AND h.Thoi_gian_giu_cho > NOW())) AS taken
        FROM GHE_MAY_BAY g
        WHERE g.SoHieu = :ac
    """, {"id": flight_id, "ac": ac})

    seats, cols = [], set()
    for r in rows:
        hang_no, col = parse_seat(r["ViTriGhe"])
        cols.add(col)
        seats.append(schemas.SeatInfo(
            ViTriGhe=r["ViTriGhe"],
            Hang_ghe=ENUM_TO_DISPLAY.get(r["HangGhe"], r["HangGhe"]),
            Hang=hang_no, Cot=col,
            Gia_ve=price_by_enum.get(r["HangGhe"], 0.0),
            Con_trong=not bool(r["taken"]),
        ))
    seats.sort(key=lambda s: (s.Hang, s.Cot))
    return schemas.SeatMap(
        ID_Chuyen_Bay=flight_id, So_hieu_may_bay=ac,
        So_hieu_chuyen_bay=flight["so_hieu_cb"], Cols=sorted(cols), Seats=seats,
    )


@app.post("/api/book", response_model=schemas.BookingResponse)
def book_flight(
    booking: schemas.BookingRequest,
    customer: SimpleNamespace = Depends(require_customer),
    db: Session = Depends(database.get_db),
):
    # Hạng ghế của TỪNG vé suy ra từ ghế khách chọn (mỗi khách có thể khác hạng).
    # booking.Hang_ghe chỉ là hạng MẶC ĐỊNH khi khách không tự chọn ghế (tự gán).
    default_display = booking.Hang_ghe if booking.Hang_ghe in SEAT_CLASSES else DEFAULT_SEAT_CLASS
    default_enum = SEAT_CLASSES[default_display]["enum"]

    def load_flight(flight_id: str):
        # Lấy 1 chuyến + máy bay + sân bay (qua TUYEN_BAY).
        sql = """
            SELECT
                cb.IDChuyenBay as ID_Chuyen_Bay,
                cb.SoHieuCB as So_hieu_chuyen_bay,
                cb.SoHieu as So_hieu_may_bay,
                cb.GioDi as Gio_di,
                cb.GioDen as Gio_den,
                tb.San_Bay_Di as Ma_SB_di,
                tb.San_Bay_Den as Ma_SB_den
            FROM CHUYEN_BAY cb
            JOIN TUYEN_BAY tb on cb.MaTuyen = tb.MaTuyen
            WHERE cb.IDChuyenBay = :flight_id
"""
        flight = _row(db, sql, {"flight_id": flight_id})
        if not flight:
            raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")
        if flight["Gio_den"] <= flight["Gio_di"]:
            raise HTTPException(400, "Dữ liệu chuyến bay không hợp lệ (Giờ đến <= Giờ đi)")
        return flight

    flight_out = load_flight(booking.ID_Chuyen_Bay_di)
    flights = [("Chiều đi", flight_out)]

    if booking.ID_Chuyen_Bay_ve is not None:
        flight_ret = load_flight(booking.ID_Chuyen_Bay_ve)
        if (flight_ret["Ma_SB_di"] != flight_out["Ma_SB_den"]
                or flight_ret["Ma_SB_den"] != flight_out["Ma_SB_di"]):
            raise HTTPException(400, "Chuyến về phải bay ngược hành trình chuyến đi")
        if flight_ret["Gio_di"].date() < flight_out["Gio_di"].date():
            raise HTTPException(400, "Ngày về phải bằng hoặc sau Ngày đi")
        if flight_ret["Gio_di"] <= flight_out["Gio_den"]:
            raise HTTPException(400, "Chuyến về phải khởi hành sau khi chuyến đi hạ cánh")
        flights.append(("Chiều về", flight_ret))

    try:
        ma_don = _gen("DD")
        # Tạo đơn đặt vé cho khách đang đăng nhập (đã thanh toán):
        sql = """
            INSERT INTO DON_DAT_VE (MaDonDat, NgayDat, TrangThaiDon, MaHK, MaTaiKhoan)
            VALUES (:ma_don, NOW(), 'DaThanhToan', :ma_hk, :ma_tk)
        """
        _exec(db, sql, {"ma_don": ma_don, "ma_hk": customer.MaHK, "ma_tk": customer.MaTaiKhoan})

        # Quỹ ghế trống cho từng chặng (mọi hạng) — {ViTriGhe: HangGhe_enum}
        free_map = {flight["ID_Chuyen_Bay"]: free_seats_map(db, flight["ID_Chuyen_Bay"], flight["So_hieu_may_bay"])
                    for _chieu, flight in flights}

        def upsert_passenger(p):
            """Tìm/khởi tạo hành khách + giấy tờ theo Số giấy tờ. Trả (MaHK, MaGiayTo)."""
            gt = _row(db, "SELECT MaGiayTo, MaHK FROM GIAY_TO WHERE SoGiayTo = :sgt",
                      {"sgt": p.So_giay_to})
            if gt:
                return gt["MaHK"], gt["MaGiayTo"]
            ma_hk = _gen("HK")
            _exec(db, """INSERT INTO HANH_KHACH (MaHK, HoTen, NgaySinh, QuocTich, SDT)
                         VALUES (:ma_hk, :ho_ten, :ns, :qt, :sdt)""",
                  {"ma_hk": ma_hk, "ho_ten": p.Ho_ten.strip(), "ns": p.Ngay_sinh,
                   "qt": p.Quoc_tich, "sdt": p.So_dien_thoai or None})
            ma_gt = _gen("GT")
            _exec(db, """INSERT INTO GIAY_TO (MaGiayTo, LoaiGiayTo, SoGiayTo, QuocGiaCap, MaHK)
                         VALUES (:ma_gt, 'CCCD', :sgt, :qt, :ma_hk)""",
                  {"ma_gt": ma_gt, "sgt": p.So_giay_to, "qt": p.Quoc_tich, "ma_hk": ma_hk})
            return ma_hk, ma_gt

        tickets: List[schemas.TicketInfo] = []
        taken_pnrs: set = set()
        total = 0.0

        for p in booking.Hanh_khach:
            ma_hk_pax, ma_gt = upsert_passenger(p)
            for chieu, flight in flights:
                fid = flight["ID_Chuyen_Bay"]
                seats = free_map[fid]
                chosen = p.Ghe_di if chieu == "Chiều đi" else p.Ghe_ve
                if chosen:
                    if chosen not in seats:
                        raise HTTPException(
                            409,
                            f"Ghế {chosen} (chuyến {flight['So_hieu_chuyen_bay'] or fid}) "
                            f"không còn trống — vui lòng chọn ghế khác",
                        )
                    vi_tri = chosen
                    hang_seat = seats.pop(chosen)
                else:
                    # tự gán: lấy ghế trống đầu tiên thuộc hạng mặc định
                    vi_tri = next((s for s, h in seats.items() if h == default_enum), None)
                    if vi_tri is None:
                        raise HTTPException(
                            409,
                            f"Chuyến {flight['So_hieu_chuyen_bay'] or fid} hết ghế hạng {default_display}",
                        )
                    hang_seat = seats.pop(vi_tri)
                # Hạng & giá vé suy ra từ ghế đã gán (mỗi khách có thể khác hạng).
                gia_ve = fare_for(db, fid, flight["Gio_di"], flight["Gio_den"], hang_seat)
                pnr = generate_pnr(db, taken_pnrs)
                # Thêm 1 vé: gắn GHẾ cụ thể + GIẤY TỜ của hành khách (không còn cột HangVe)
                sql = """
                    INSERT INTO VE_MAY_BAY
                        (MaVe, GiaVe, TrangThaiVe, TrangThaiCheckin,
                         MaDonDat, IDChuyenBay, SoHieuMayBay, ViTriGhe, MaGiayTo)
                    VALUES (:pnr, :gia, 'ChuaSuDung', 'ChuaCheckin',
                         :ma_don, :id_cb, :ac, :ghe, :ma_gt)
                """
                _exec(db, sql, {
                    "pnr": pnr, "gia": gia_ve, "ma_don": ma_don,
                    "id_cb": fid, "ac": flight["So_hieu_may_bay"],
                    "ghe": vi_tri, "ma_gt": ma_gt,
                })
                total += gia_ve
                tickets.append(schemas.TicketInfo(
                    Ma_ve=pnr,
                    Ho_ten=p.Ho_ten,
                    ID_Hanh_Khach=ma_hk_pax,
                    So_hieu_chuyen_bay=flight["So_hieu_chuyen_bay"] or fid,
                    Chieu=chieu,
                    Gia_ve=gia_ve,
                ))

        # Ghi nhận thanh toán cho đơn (tổng tiền)
        sql = "INSERT INTO THANH_TOAN(MaTT, PhuongThucTT, So_Tien, TrangThaiTT, MaDonDat) VALUES (:ma_tt, 'ViDienTu', :tien, 'ThanhCong', :ma_don)"
        _exec(db, sql, {"ma_tt": _gen("TT"), "tien": total, "ma_don": ma_don})

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"Đặt vé thất bại, đã hoàn tác toàn bộ: {e}")

    return schemas.BookingResponse(Trang_thai="Đã thanh toán", Tong_tien=total, Ve=tickets)


# ===========================================================================
# TÀI KHOẢN KHÁCH HÀNG
#   Tài khoản = TAI_KHOAN (TenDangNhap = email, MaVaiTro = KHACHHANG) gắn 1 HANH_KHACH.
#   Lưu ý: HANH_KHACH.SoGiayTo NOT NULL & UNIQUE → khi đăng ký dùng giá trị tạm.
# ===========================================================================
@app.post("/api/customer/register", response_model=schemas.CustomerAuthResponse, status_code=201)
def customer_register(payload: schemas.CustomerRegister, db: Session = Depends(database.get_db)):
    email = payload.Email.strip().lower()
    if "@" not in email or "." not in email:
        raise HTTPException(400, "Email không hợp lệ")
    # ───────────── ĐIỀN TRUY VẤN (14) ─────────────
    # Email đã đăng ký chưa? (Cột trả: bất kỳ, chỉ cần có dòng là đã tồn tại)
    sql = "SELECT MaHK FROM HANH_KHACH WHERE Email = :email"
    da_ton_tai = _row(db, sql, {"email": email})
    # ──────────────────────────────────────────────
    if da_ton_tai:
        raise HTTPException(409, "Email này đã được đăng ký")

    ma_hk = _gen("HK")
    ma_tk = _gen("TK")
    try:
        # Auth lật chiều khoá: tạo TAI_KHOAN trước, rồi HANH_KHACH trỏ tới nó.
        # (a) Tài khoản đăng nhập:
        sql = """
            INSERT INTO TAI_KHOAN (MaTaiKhoan, TenDangNhap, MatKhauHash, MaVaiTro)
            VALUES (:ma_tk, :email, :hash, :role)
        """
        _exec(db, sql, {
            "ma_tk": ma_tk, "email": email,
            "hash": auth.hash_password(payload.Mat_khau), "role": ROLE_CUSTOMER,
        })
        # (b) Hành khách (chủ tài khoản) — giấy tờ nay nằm ở bảng GIAY_TO riêng:
        sql = """
            INSERT INTO HANH_KHACH (MaHK, HoTen, SDT, Email, MaTaiKhoan)
            VALUES (:ma_hk, :ho_ten, :sdt, :email, :ma_tk)
        """
        _exec(db, sql, {
            "ma_hk": ma_hk, "ho_ten": payload.Ho_ten.strip(),
            "sdt": (payload.So_dien_thoai or "").strip() or None,
            "email": email, "ma_tk": ma_tk,
        })
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, f"Đăng ký thất bại: {e}")

    return schemas.CustomerAuthResponse(
        token=auth.create_token(email, kind="customer"),
        Khach_hang=schemas.CustomerOut(
            ID_Khach_Hang=ma_hk, Email=email,
            Ho_ten=payload.Ho_ten.strip(),
            So_dien_thoai=(payload.So_dien_thoai or "").strip() or None,
        ),
    )


@app.post("/api/customer/login", response_model=schemas.CustomerAuthResponse)
def customer_login(payload: schemas.CustomerLogin, db: Session = Depends(database.get_db)):
    email = payload.Email.strip().lower()
    # ───────────── ĐIỀN TRUY VẤN (16) ─────────────
    # Lấy khách hàng + hash mật khẩu theo email.
    sql = """
        SELECT
            tk.MatKhauHash,
            hk.Email,
            hk.MaHK,
            hk.HoTen,
            hk.SDT
        FROM TAI_KHOAN tk
        JOIN HANH_KHACH hk on hk.MaTaiKhoan = tk.MaTaiKhoan
        WHERE tk.TenDangNhap = :email AND tk.MaVaiTro = :role
    """
    kh = _row(db, sql, {"email": email, "role": ROLE_CUSTOMER})
    # ──────────────────────────────────────────────
    if not kh or not auth.verify_password(payload.Mat_khau, kh["MatKhauHash"]):
        raise HTTPException(401, "Sai email hoặc mật khẩu")
    return schemas.CustomerAuthResponse(
        token=auth.create_token(kh["Email"], kind="customer"),
        Khach_hang=schemas.CustomerOut(
            ID_Khach_Hang=kh["MaHK"], Email=kh["Email"],
            Ho_ten=kh["HoTen"], So_dien_thoai=kh["SDT"],
        ),
    )


@app.get("/api/customer/me", response_model=schemas.CustomerOut)
def customer_me(customer: SimpleNamespace = Depends(require_customer)):
    return schemas.CustomerOut(
        ID_Khach_Hang=customer.ID_Khach_Hang, Email=customer.Email,
        Ho_ten=customer.Ho_ten, So_dien_thoai=customer.So_dien_thoai,
    )


@app.get("/api/customer/me/tickets", response_model=List[schemas.MyTicket])
def customer_tickets(
    customer: SimpleNamespace = Depends(require_customer),
    db: Session = Depends(database.get_db),
):
    # ───────────── ĐIỀN TRUY VẤN (17) ─────────────
    # Toàn bộ vé của khách đang đăng nhập (qua đơn DON_DAT_VE.MaHK).
    # Cột cần trả (alias): Ma_ve, Ho_ten, So_hieu_chuyen_bay, Ma_SB_di, Ma_SB_den,
    #   Gio_di, Gio_den, Ten_hang, Hang_ghe (=HangVe), Gia_ve, Ngay_dat, Trang_thai (=TrangThaiVe)
    sql = """
        SELECT
            vmb.MaVe as Ma_ve,
            COALESCE(pax.HoTen, hk.HoTen) as Ho_ten,
            cb.SoHieuCB as So_hieu_chuyen_bay,
            tb.San_Bay_Di as Ma_SB_di,
            tb.San_Bay_Den as Ma_SB_den,
            cb.GioDi as Gio_di,
            cb.GioDen as Gio_den,
            hhk.TenHang as Ten_hang,
            g.HangGhe as Hang_ghe,
            vmb.GiaVe as Gia_ve,
            ddv.NgayDat as Ngay_dat,
            vmb.TrangThaiVe as Trang_thai
        FROM VE_MAY_BAY vmb
        JOIN DON_DAT_VE ddv on ddv.MaDonDat = vmb.MaDonDat
        JOIN HANH_KHACH hk on hk.MaHK = ddv.MaHK
        LEFT JOIN GIAY_TO gt on gt.MaGiayTo = vmb.MaGiayTo
        LEFT JOIN HANH_KHACH pax on pax.MaHK = gt.MaHK
        JOIN GHE_MAY_BAY g on g.SoHieu = vmb.SoHieuMayBay AND g.ViTriGhe = vmb.ViTriGhe
        JOIN CHUYEN_BAY cb on cb.IDChuyenBay = vmb.IDChuyenBay
        JOIN TUYEN_BAY tb on tb.MaTuyen = cb.MaTuyen
        JOIN MAY_BAY mb on mb.SoHieu = cb.SoHieu
        JOIN HANG_HANG_KHONG hhk on hhk.MaHang = mb.MaHang
        WHERE ddv.MaHK = :ma_hk
    """
    rows = _rows(db, sql, {"ma_hk": customer.MaHK})
    # ──────────────────────────────────────────────
    return [
        schemas.MyTicket(
            Ma_ve=r["Ma_ve"],
            Ho_ten=r["Ho_ten"],
            So_hieu_chuyen_bay=r["So_hieu_chuyen_bay"],
            Ma_SB_di=r["Ma_SB_di"],
            Ma_SB_den=r["Ma_SB_den"],
            Gio_di=r["Gio_di"],
            Gio_den=r["Gio_den"],
            Ten_hang=r["Ten_hang"],
            Hang_ghe=ENUM_TO_DISPLAY.get(r["Hang_ghe"], r["Hang_ghe"]),
            Gia_ve=float(r["Gia_ve"]),
            Ngay_dat=r["Ngay_dat"],
            Trang_thai=TICKET_STATUS_DISPLAY.get(r["Trang_thai"], r["Trang_thai"]),
        )
        for r in rows
    ]


@app.patch("/api/customer/me/tickets/{ma_ve}/cancel", response_model=schemas.MyTicket)
def customer_cancel_ticket(
    ma_ve: str,
    customer: SimpleNamespace = Depends(require_customer),
    db: Session = Depends(database.get_db),
):
    # ───────────── ĐIỀN TRUY VẤN (18) ─────────────
    # Lấy vé + chủ đơn để kiểm tra quyền sở hữu. Cột cần trả (alias):
    #   Ma_ve, Trang_thai_ve (=TrangThaiVe), Ma_HK_don (=dd.MaHK)
    sql = """
        SELECT 
            vmb.MaVe as Ma_ve,
            vmb.TrangThaiVe as Trang_thai_ve,
            ddv.MaHK as Ma_HK_don
        FROM VE_MAY_BAY vmb
        JOIN DON_DAT_VE ddv on ddv.MaDonDat = vmb.MaDonDat
        WHERE vmb.MaVe  = :ma_ve
    """
    ve = _row(db, sql, {"ma_ve": ma_ve})
    # ──────────────────────────────────────────────
    if not ve or ve["Ma_HK_don"] != customer.MaHK:
        raise HTTPException(404, "Không tìm thấy vé này trong tài khoản của bạn")
    if ve["Trang_thai_ve"] == "HoanVe":
        raise HTTPException(400, "Vé đã ở trạng thái huỷ")

    # ───────────── ĐIỀN TRUY VẤN (19) ─────────────
    # Lấy thông tin chuyến/hành khách của vé (để dựng dữ liệu trả về + kiểm tra giờ đi).
    # Cột cần trả (alias): So_hieu_chuyen_bay, Gio_di, Gio_den, Ma_SB_di, Ma_SB_den,
    #   Ten_hang, Ho_ten, Hang_ghe (=HangVe), Gia_ve
    sql = """
        SELECT
            COALESCE(pax.HoTen, hk.HoTen) as Ho_ten,
            cb.SoHieuCB as So_hieu_chuyen_bay,
            tb.San_Bay_Di as Ma_SB_di,
            tb.San_Bay_Den as Ma_SB_den,
            cb.GioDi as Gio_di,
            cb.GioDen as Gio_den,
            hhk.TenHang as Ten_hang,
            g.HangGhe as Hang_ghe,
            vmb.GiaVe as Gia_ve,
            ddv.NgayDat as Ngay_dat,
            vmb.TrangThaiVe as Trang_thai
        FROM VE_MAY_BAY vmb
        JOIN DON_DAT_VE ddv on ddv.MaDonDat = vmb.MaDonDat
        JOIN HANH_KHACH hk on hk.MaHK = ddv.MaHK
        LEFT JOIN GIAY_TO gt on gt.MaGiayTo = vmb.MaGiayTo
        LEFT JOIN HANH_KHACH pax on pax.MaHK = gt.MaHK
        JOIN GHE_MAY_BAY g on g.SoHieu = vmb.SoHieuMayBay AND g.ViTriGhe = vmb.ViTriGhe
        JOIN CHUYEN_BAY cb on cb.IDChuyenBay = vmb.IDChuyenBay
        JOIN TUYEN_BAY tb on tb.MaTuyen = cb.MaTuyen
        JOIN MAY_BAY mb on mb.SoHieu = cb.SoHieu
        JOIN HANG_HANG_KHONG hhk on hhk.MaHang = mb.MaHang
        WHERE vmb.MaVe = :ma_ve
    """
    info = _row(db, sql, {"ma_ve": ma_ve})
    # ──────────────────────────────────────────────
    if info and info["Gio_di"] <= datetime.now():
        raise HTTPException(400, "Không thể huỷ vé của chuyến đã khởi hành")

    # ───────────── ĐIỀN TRUY VẤN (20) ─────────────
    # Huỷ vé:
    sql = "UPDATE VE_MAY_BAY SET TrangThaiVe = 'HoanVe' WHERE MaVe = :ma_ve"
    _exec(db, sql, {"ma_ve": ma_ve})
    db.commit()
    # ──────────────────────────────────────────────

    return schemas.MyTicket(
        Ma_ve=ma_ve,
        Ho_ten=info["Ho_ten"] if info else "",
        So_hieu_chuyen_bay=info["So_hieu_chuyen_bay"] if info else None,
        Ma_SB_di=info["Ma_SB_di"] if info else "",
        Ma_SB_den=info["Ma_SB_den"] if info else "",
        Gio_di=info["Gio_di"] if info else datetime.now(),
        Gio_den=info["Gio_den"] if info else datetime.now(),
        Ten_hang=info["Ten_hang"] if info else None,
        Hang_ghe=ENUM_TO_DISPLAY.get(info["Hang_ghe"], info["Hang_ghe"]) if info else "",
        Gia_ve=float(info["Gia_ve"]) if info else 0.0,
        Ngay_dat=datetime.now(),
        Trang_thai="Đã hủy",
    )


# ===========================================================================
# PHÂN HỆ QUẢN TRỊ (Admin)
# ===========================================================================
@app.post("/api/admin/login", response_model=schemas.LoginResponse)
def admin_login(payload: schemas.LoginRequest, db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (21) ─────────────
    # Lấy tài khoản quản trị theo tên đăng nhập. Cột cần trả (alias):
    #   Ten_dang_nhap (=TenDangNhap), Mat_khau_hash (=MatKhauHash),
    #   Ho_ten (=nv.HoTen, có thể NULL), Vai_tro (=vt.TenVaiTro)

    sql = """
        SELECT 
            tk.TenDangNhap as Ten_dang_nhap,
            tk.MatKhauHash as Mat_khau_hash,
            nvhk.HoTen as Ho_ten,
            vt.TenVaiTro as Vai_tro
        FROM TAI_KHOAN tk
        LEFT JOIN NHAN_VIEN_HK nvhk on nvhk.MaTaiKhoan = tk.MaTaiKhoan
        JOIN VAI_TRO vt on vt.MaVaiTro = tk.MaVaiTro
        WHERE tk.TenDangNhap = :ten AND tk.MaVaiTro = :role
    """
    admin = _row(db, sql, {"ten": payload.Ten_dang_nhap, "role": ROLE_ADMIN})
    # ──────────────────────────────────────────────
    if not admin or not auth.verify_password(payload.Mat_khau, admin["Mat_khau_hash"]):
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    return schemas.LoginResponse(
        token=auth.create_token(admin["Ten_dang_nhap"], kind="admin"),
        Ten_dang_nhap=admin["Ten_dang_nhap"],
        Ho_ten=admin["Ho_ten"],
        Vai_tro=admin["Vai_tro"],
    )


@app.get("/api/admin/airlines", response_model=List[schemas.AirlineOut],
         dependencies=[Depends(require_admin)])
def admin_airlines(db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (22) ─────────────
    # Danh sách hãng. Cột cần trả (alias): Ma_hang, Ten_hang
    sql = """SELECT MaHang AS Ma_hang, TenHang AS Ten_hang FROM HANG_HANG_KHONG ORDER BY TenHang"""
    airlines = _rows(db, sql)
    # ──────────────────────────────────────────────
    return [schemas.AirlineOut(**r) for r in airlines]


# ---------------------------------------------------------------------------
# Quản lý Máy bay
#   Lưu ý: MAY_BAY chỉ có (SoHieuMB, Model, SucChua, MaHang). KHÔNG có cột trạng thái /
#   bảo trì / nhiên liệu → API trả Trang_thai_may_bay = "Sẵn sàng" cho tất cả, và bỏ
#   qua các trường đó khi ghi.
# ---------------------------------------------------------------------------
def _aircraft_payload(r, so_chuyen: int = 0) -> schemas.AircraftOut:
    return schemas.AircraftOut(
        So_hieu=r["So_hieu"],
        Model=r["Model"],
        Suc_chua=r["Suc_chua"] or 0,
        Trang_thai_may_bay="Sẵn sàng",   # MAY_BAY không lưu trạng thái → mặc định
        Ngay_bao_tri=None,
        Dung_tich_nhien_lieu=None,
        Ma_hang=r["Ma_hang"],
        Ten_hang=r.get("Ten_hang"),
        So_chuyen_bay=so_chuyen,
    )


@app.get("/api/admin/aircraft", response_model=schemas.PaginatedAircraft,
         dependencies=[Depends(require_admin)])
def admin_list_aircraft(
    airline: Optional[str] = None,
    available_only: bool = False,   # MAY_BAY không có trạng thái → tham số này bị bỏ qua
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(database.get_db),
):
    params = {"airline": airline, "limit": limit, "offset": (page - 1) * limit}
    # ───────────── ĐIỀN TRUY VẤN (23) ─────────────
    # (a) Đếm tổng số máy bay khớp lọc (cột trả: total):
    sql_count = """
        SELECT COUNT(*) AS total
        FROM MAY_BAY mb
        WHERE (:airline IS NULL OR mb.MaHang = :airline)
    """
    crow = _row(db, sql_count, params)
    # (b) Lấy 1 trang. Cột cần trả (alias): So_hieu, Model, Suc_chua, Ma_hang, Ten_hang
    sql_page = """
        SELECT mb.SoHieu AS So_hieu, mb.Model AS Model, mb.SucChua AS Suc_chua,
               mb.MaHang AS Ma_hang, h.TenHang AS Ten_hang
        FROM MAY_BAY mb
        JOIN HANG_HANG_KHONG h ON h.MaHang = mb.MaHang
        WHERE (:airline IS NULL OR mb.MaHang = :airline)
        ORDER BY mb.SoHieu
        LIMIT :limit OFFSET :offset
    """
    aircraft = _rows(db, sql_page, params)
    # ──────────────────────────────────────────────
    total = int(crow["total"]) if crow else 0

    # ───────────── ĐIỀN TRUY VẤN (24) ─────────────
    # Đếm số chuyến mỗi máy bay (cột trả: so_hieu, cnt):
    #   SELECT SoHieuMayBay AS so_hieu, COUNT(*) AS cnt FROM CHUYEN_BAY GROUP BY SoHieuMayBay
    sql = "SELECT SoHieu AS so_hieu, COUNT(*) AS cnt FROM CHUYEN_BAY GROUP BY SoHieu"
    cnt_rows = _rows(db, sql)
    # ──────────────────────────────────────────────
    counts = {r["so_hieu"]: int(r["cnt"]) for r in cnt_rows}
    return schemas.PaginatedAircraft(
        items=[_aircraft_payload(mb, counts.get(mb["So_hieu"], 0)) for mb in aircraft],
        total=total, page=page, limit=limit, pages=max(1, -(-total // limit)),
    )


@app.post("/api/admin/aircraft", response_model=schemas.AircraftOut, status_code=201,
          dependencies=[Depends(require_admin)])
def admin_create_aircraft(payload: schemas.AircraftCreate, db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (25) ─────────────
    # Số hiệu máy bay đã tồn tại chưa?  SELECT SoHieu FROM MAY_BAY WHERE SoHieu = :so_hieu
    sql = "SELECT SoHieu FROM MAY_BAY WHERE SoHieu = :so_hieu"
    da_co = _row(db, sql, {"so_hieu": payload.So_hieu})
    # ──────────────────────────────────────────────
    if da_co:
        raise HTTPException(409, f"Số hiệu máy bay '{payload.So_hieu}' đã tồn tại")
    # ───────────── ĐIỀN TRUY VẤN (26) ─────────────
    # Hãng có tồn tại không?  SELECT MaHang FROM HANG_HANG_KHONG WHERE MaHang = :ma_hang
    sql = "SELECT MaHang, TenHang FROM HANG_HANG_KHONG WHERE MaHang = :ma_hang"
    hang = _row(db, sql, {"ma_hang": payload.Ma_hang})
    # ──────────────────────────────────────────────
    if not hang:
        raise HTTPException(400, f"Không tìm thấy hãng hàng không '{payload.Ma_hang}'")
    # ───────────── ĐIỀN TRUY VẤN (27) ─────────────
    # Thêm máy bay (chỉ 4 cột MAY_BAY có thật):
    #   INSERT INTO MAY_BAY (SoHieuMB, Model, SucChua, MaHang)
    #   VALUES (:so_hieu, :model, :suc_chua, :ma_hang)
    sql = """
        INSERT INTO MAY_BAY (SoHieu, Model, SucChua, MaHang)
        VALUES (:so_hieu, :model, :suc_chua, :ma_hang)
    """
    _exec(db, sql, {
        "so_hieu": payload.So_hieu, "model": payload.Model,
        "suc_chua": payload.Suc_chua, "ma_hang": payload.Ma_hang,
    })
    # Sinh sơ đồ ghế GHE_MAY_BAY cho máy bay mới (theo sức chứa + tỉ lệ hạng):
    seed_aircraft_seats(db, payload.So_hieu, payload.Suc_chua)
    db.commit()
    # ──────────────────────────────────────────────
    return _aircraft_payload(
        {"So_hieu": payload.So_hieu, "Model": payload.Model, "Suc_chua": payload.Suc_chua,
         "Ma_hang": payload.Ma_hang, "Ten_hang": hang.get("TenHang") if hasattr(hang, "get") else None},
        0,
    )


@app.put("/api/admin/aircraft/{so_hieu}", response_model=schemas.AircraftOut,
         dependencies=[Depends(require_admin)])
def admin_update_aircraft(so_hieu: str, payload: schemas.AircraftUpdate,
                          db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (28) ─────────────
    # Lấy máy bay. Cột cần trả (alias): So_hieu, Model, Suc_chua, Ma_hang, Ten_hang
    #   SELECT mb.SoHieu AS So_hieu, mb.Model, mb.SucChua AS Suc_chua,
    #          mb.MaHang AS Ma_hang, h.TenHang AS Ten_hang
    #   FROM MAY_BAY mb JOIN HANG_HANG_KHONG h ON mb.MaHang = h.MaHang
    #   WHERE mb.SoHieu = :so_hieu
    sql = """
        SELECT mb.SoHieu AS So_hieu, mb.Model AS Model, mb.SucChua AS Suc_chua,
               mb.MaHang AS Ma_hang, h.TenHang AS Ten_hang
        FROM MAY_BAY mb
        JOIN HANG_HANG_KHONG h ON h.MaHang = mb.MaHang
        WHERE mb.SoHieu = :so_hieu
    """
    mb = _row(db, sql, {"so_hieu": so_hieu})
    # ──────────────────────────────────────────────
    if not mb:
        raise HTTPException(404, f"Không tìm thấy máy bay '{so_hieu}'")

    data = payload.model_dump(exclude_unset=True)
    new_model = data.get("Model", mb["Model"])
    new_suc_chua = data.get("Suc_chua", mb["Suc_chua"])
    new_ma_hang = data.get("Ma_hang", mb["Ma_hang"])
    if "Ma_hang" in data:
        # ───────────── ĐIỀN TRUY VẤN (29) ─────────────
        # Hãng mới có tồn tại?  SELECT MaHang FROM HANG_HANG_KHONG WHERE MaHang = :ma_hang
        sql = "SELECT MaHang FROM HANG_HANG_KHONG WHERE MaHang = :ma_hang"
        if not _row(db, sql, {"ma_hang": new_ma_hang}):
            raise HTTPException(400, f"Không tìm thấy hãng hàng không '{new_ma_hang}'")
        # ──────────────────────────────────────────────

    # ───────────── ĐIỀN TRUY VẤN (30) ─────────────
    # Cập nhật máy bay (các cột Trang_thai/Ngay_bao_tri/Dung_tich KHÔNG có trong DB nên bỏ qua):
    #   UPDATE MAY_BAY SET Model = :model, SucChua = :suc_chua, MaHang = :ma_hang
    #   WHERE SoHieuMB = :so_hieu
    sql = """
        UPDATE MAY_BAY SET Model = :model, SucChua = :suc_chua, MaHang = :ma_hang
        WHERE SoHieu = :so_hieu
    """
    _exec(db, sql, {"model": new_model, "suc_chua": new_suc_chua,
                    "ma_hang": new_ma_hang, "so_hieu": so_hieu})
    db.commit()
    # ──────────────────────────────────────────────

    # ───────────── ĐIỀN TRUY VẤN (31) ─────────────
    # Đếm số chuyến của máy bay (cột trả: n):
    #   SELECT COUNT(*) AS n FROM CHUYEN_BAY WHERE SoHieu = :so_hieu
    sql = "SELECT COUNT(*) AS n FROM CHUYEN_BAY WHERE SoHieu = :so_hieu"
    crow = _row(db, sql, {"so_hieu": so_hieu})
    # ──────────────────────────────────────────────
    so_chuyen = int(crow["n"]) if crow else 0
    return _aircraft_payload(
        {"So_hieu": so_hieu, "Model": new_model, "Suc_chua": new_suc_chua,
         "Ma_hang": new_ma_hang, "Ten_hang": mb.get("Ten_hang")},
        so_chuyen,
    )


@app.delete("/api/admin/aircraft/{so_hieu}", dependencies=[Depends(require_admin)])
def admin_delete_aircraft(so_hieu: str, db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (32) ─────────────
    # Lấy máy bay:  SELECT SoHieu FROM MAY_BAY WHERE SoHieu = :so_hieu
    sql = "SELECT SoHieu FROM MAY_BAY WHERE SoHieu = :so_hieu"
    mb = _row(db, sql, {"so_hieu": so_hieu})
    # ──────────────────────────────────────────────
    if not mb:
        raise HTTPException(404, f"Không tìm thấy máy bay '{so_hieu}'")
    # ───────────── ĐIỀN TRUY VẤN (33) ─────────────
    # Đếm chuyến đang dùng máy bay (cột trả: n):
    #   SELECT COUNT(*) AS n FROM CHUYEN_BAY WHERE SoHieu = :so_hieu
    sql = "SELECT COUNT(*) AS n FROM CHUYEN_BAY WHERE SoHieu = :so_hieu"
    urow = _row(db, sql, {"so_hieu": so_hieu})
    # ──────────────────────────────────────────────
    used = int(urow["n"]) if urow else 0
    if used:
        raise HTTPException(409, f"Máy bay '{so_hieu}' đang gán cho {used} chuyến bay nên không thể xoá.")
    # ───────────── ĐIỀN TRUY VẤN (34) ─────────────
    # Xoá máy bay:  DELETE FROM MAY_BAY WHERE SoHieuMB = :so_hieu
    # Xoá sơ đồ ghế trước (FK không cascade), rồi xoá máy bay:
    _exec(db, "DELETE FROM GHE_MAY_BAY WHERE SoHieu = :so_hieu", {"so_hieu": so_hieu})
    sql = "DELETE FROM MAY_BAY WHERE SoHieu = :so_hieu"
    _exec(db, sql, {"so_hieu": so_hieu})
    db.commit()
    # ──────────────────────────────────────────────
    return {"Trang_thai": "Đã xoá", "So_hieu": so_hieu}


# ---------------------------------------------------------------------------
# Lên lịch Chuyến bay
#   Sân bay đi/đến nằm ở TUYEN_BAY → tạo chuyến phải có sẵn TUYEN_BAY tương ứng.
# ---------------------------------------------------------------------------
MIN_FLIGHT_MINUTES = 30


def _find_route(db: Session, ma_sb_di: str, ma_sb_den: str) -> Optional[str]:
    # ───────────── ĐIỀN TRUY VẤN (35) ─────────────
    # Tìm mã tuyến theo cặp sân bay (cột trả: MaTuyen):
    #   SELECT MaTuyen FROM TUYEN_BAY WHERE San_Bay_Di = :dep AND San_Bay_Den = :arr LIMIT 1
    sql = "SELECT MaTuyen FROM TUYEN_BAY WHERE San_Bay_Di = :dep AND San_Bay_Den = :arr LIMIT 1"
    row = _row(db, sql, {"dep": ma_sb_di, "arr": ma_sb_den})
    # ──────────────────────────────────────────────
    return row["MaTuyen"] if row else None


def _validate_flight(db, so_hieu_may_bay, ma_sb_di, ma_sb_den, gio_di, gio_den,
                     exclude_id=None, require_future=True):
    if ma_sb_di == ma_sb_den:
        raise HTTPException(400, "Điểm đi và Điểm đến không được trùng nhau")
    # ───────────── ĐIỀN TRUY VẤN (36) ─────────────
    # Sân bay đi tồn tại?  SELECT MaSB FROM SAN_BAY WHERE MaSB = :ma_sb
    sql = "SELECT MaSB FROM SAN_BAY WHERE MaSB = :ma_sb"
    if not _row(db, sql, {"ma_sb": ma_sb_di}):
        raise HTTPException(400, f"Không tìm thấy sân bay đi '{ma_sb_di}'")
    # ───────────── ĐIỀN TRUY VẤN (37) ─────────────
    # Sân bay đến tồn tại?  SELECT MaSB FROM SAN_BAY WHERE MaSB = :ma_sb
    sql = "SELECT MaSB FROM SAN_BAY WHERE MaSB = :ma_sb"
    if not _row(db, sql, {"ma_sb": ma_sb_den}):
        raise HTTPException(400, f"Không tìm thấy sân bay đến '{ma_sb_den}'")
    # ───────────── ĐIỀN TRUY VẤN (38) ─────────────
    # Máy bay tồn tại?  SELECT SoHieu FROM MAY_BAY WHERE SoHieu = :so_hieu
    sql = "SELECT SoHieu FROM MAY_BAY WHERE SoHieu = :so_hieu"
    if not _row(db, sql, {"so_hieu": so_hieu_may_bay}):
        raise HTTPException(400, f"Không tìm thấy máy bay '{so_hieu_may_bay}'")

    if require_future and gio_di <= datetime.now():
        raise HTTPException(400, "Giờ khởi hành phải ở thì tương lai")
    if gio_den < gio_di + timedelta(minutes=MIN_FLIGHT_MINUTES):
        raise HTTPException(400, f"Giờ hạ cánh phải sau Giờ khởi hành ít nhất {MIN_FLIGHT_MINUTES} phút")

    # ───────────── ĐIỀN TRUY VẤN (39) ─────────────
    # Chống xung đột: cùng máy bay, khác chuyến đang sửa, không phải BiHuy, khung giờ chồng lấn.
    # Cột cần trả (alias): IDChuyenBay AS id, SoHieuCB AS so_hieu_cb, GioDi AS gio_di, GioDen AS gio_den
    #   SELECT IDChuyenBay AS id, SoHieuCB AS so_hieu_cb, GioDi AS gio_di, GioDen AS gio_den
    #   FROM CHUYEN_BAY
    #   WHERE SoHieuMayBay = :so_hieu_may_bay
    #     AND (:exclude_id IS NULL OR IDChuyenBay <> :exclude_id)
    #     AND (TrangThai IS NULL OR TrangThai <> 'BiHuy')
    #     AND GioDi < :gio_den AND GioDen > :gio_di
    #   LIMIT 1
    sql = """
        SELECT IDChuyenBay AS id, SoHieuCB AS so_hieu_cb, GioDi AS gio_di, GioDen AS gio_den
        FROM CHUYEN_BAY
        WHERE SoHieu = :so_hieu_may_bay
          AND (:exclude_id IS NULL OR IDChuyenBay <> :exclude_id)
          AND (TrangThai IS NULL OR TrangThai <> 'BiHuy')
          AND GioDi < :gio_den AND GioDen > :gio_di
        LIMIT 1
    """
    overlap = _row(db, sql, {
        "so_hieu_may_bay": so_hieu_may_bay, "exclude_id": exclude_id,
        "gio_di": gio_di, "gio_den": gio_den,
    })
    # ──────────────────────────────────────────────
    if overlap:
        raise HTTPException(
            409,
            f"Xung đột lịch bay: máy bay '{so_hieu_may_bay}' đã có chuyến "
            f"{overlap['so_hieu_cb'] or overlap['id']} "
            f"({overlap['gio_di']:%d/%m %H:%M} - {overlap['gio_den']:%H:%M}) trùng khung giờ.",
        )


def _flight_payload(r) -> schemas.FlightAdminOut:
    return schemas.FlightAdminOut(
        ID_Chuyen_Bay=r["ID_Chuyen_Bay"],
        So_hieu_chuyen_bay=r["So_hieu_chuyen_bay"],
        Gio_di=r["Gio_di"],
        Gio_den=r["Gio_den"],
        Trang_thai=r["Trang_thai"],
        So_hieu_may_bay=r["So_hieu_may_bay"],
        Model=r.get("Model"),
        Ten_hang=r.get("Ten_hang"),
        Ma_SB_di=r["Ma_SB_di"],
        Ma_SB_den=r["Ma_SB_den"],
        So_ve_da_ban=int(r["So_ve_da_ban"] or 0),
    )


def _load_flight_admin(db: Session, flight_id: str):
    # ───────────── ĐIỀN TRUY VẤN (40) ─────────────
    # Lấy 1 chuyến kèm Model, Ten_hang, sân bay & SỐ VÉ ĐÃ BÁN. Cột cần trả (alias):
    #   ID_Chuyen_Bay, So_hieu_chuyen_bay, Gio_di, Gio_den, Trang_thai,
    #   So_hieu_may_bay, Model, Ten_hang, Ma_SB_di, Ma_SB_den, So_ve_da_ban
    #   SELECT cb.IDChuyenBay AS ID_Chuyen_Bay, cb.SoHieuCB AS So_hieu_chuyen_bay,
    #          cb.GioDi AS Gio_di, cb.GioDen AS Gio_den, cb.TrangThai AS Trang_thai,
    #          cb.SoHieu AS So_hieu_may_bay, mb.Model, h.TenHang AS Ten_hang,
    #          t.San_Bay_Di AS Ma_SB_di, t.San_Bay_Den AS Ma_SB_den,
    #          (SELECT COUNT(*) FROM VE_MAY_BAY v WHERE v.IDChuyenBay = cb.IDChuyenBay) AS So_ve_da_ban
    #   FROM CHUYEN_BAY cb JOIN MAY_BAY mb ON cb.SoHieu = mb.SoHieu
    #        JOIN HANG_HANG_KHONG h ON mb.MaHang = h.MaHang
    #        JOIN TUYEN_BAY t ON cb.MaTuyen = t.MaTuyen
    #   WHERE cb.IDChuyenBay = :flight_id
    sql = """
        SELECT cb.IDChuyenBay AS ID_Chuyen_Bay, cb.SoHieuCB AS So_hieu_chuyen_bay,
               cb.GioDi AS Gio_di, cb.GioDen AS Gio_den, cb.TrangThai AS Trang_thai,
               cb.SoHieu AS So_hieu_may_bay, mb.Model AS Model, h.TenHang AS Ten_hang,
               t.San_Bay_Di AS Ma_SB_di, t.San_Bay_Den AS Ma_SB_den,
               (SELECT COUNT(*) FROM VE_MAY_BAY v WHERE v.IDChuyenBay = cb.IDChuyenBay) AS So_ve_da_ban
        FROM CHUYEN_BAY cb
        JOIN MAY_BAY mb ON mb.SoHieu = cb.SoHieu
        JOIN HANG_HANG_KHONG h ON h.MaHang = mb.MaHang
        JOIN TUYEN_BAY t ON t.MaTuyen = cb.MaTuyen
        WHERE cb.IDChuyenBay = :flight_id
    """
    return _row(db, sql, {"flight_id": flight_id})
    # ──────────────────────────────────────────────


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
    params = {
        "airline": airline, "aircraft": aircraft,
        "kw": f"%{search}%" if search else None,
        "dep": dep, "arr": arr, "from_date": from_date,
        "upcoming": 1 if upcoming_only else 0,
        "limit": limit, "offset": (page - 1) * limit,
    }
    # Mệnh đề WHERE dùng tham số "trơ" (NULL ⇒ bỏ lọc) — áp cho CẢ (a) và (b):
    #   WHERE (:airline  IS NULL OR mb.MaHang = :airline)
    #     AND (:aircraft IS NULL OR cb.SoHieu = :aircraft)
    #     AND (:dep      IS NULL OR t.San_Bay_Di = :dep)
    #     AND (:arr      IS NULL OR t.San_Bay_Den = :arr)
    #     AND (:from_date IS NULL OR DATE(cb.GioDi) >= :from_date)
    #     AND (:upcoming = 0 OR cb.GioDi >= NOW())
    #     AND (:kw IS NULL OR cb.SoHieuCB LIKE :kw OR cb.SoHieu LIKE :kw
    #          OR t.San_Bay_Di LIKE :kw OR t.San_Bay_Den LIKE :kw OR h.TenHang LIKE :kw)
    # ───────────── ĐIỀN TRUY VẤN (41) ─────────────
    # (a) Đếm tổng (cột trả: total) — JOIN CHUYEN_BAY+MAY_BAY+HANG_HANG_KHONG+TUYEN_BAY + WHERE ở trên:
    #   SELECT COUNT(*) AS total FROM CHUYEN_BAY cb JOIN MAY_BAY mb ON ...
    #        JOIN HANG_HANG_KHONG h ON ... JOIN TUYEN_BAY t ON ... WHERE <như trên>
    sql_count = """
        SELECT COUNT(*) AS total
        FROM CHUYEN_BAY cb
        JOIN MAY_BAY mb ON mb.SoHieu = cb.SoHieu
        JOIN HANG_HANG_KHONG h ON h.MaHang = mb.MaHang
        JOIN TUYEN_BAY t ON t.MaTuyen = cb.MaTuyen
        WHERE (:airline IS NULL OR mb.MaHang = :airline)
          AND (:aircraft IS NULL OR cb.SoHieu = :aircraft)
          AND (:dep IS NULL OR t.San_Bay_Di = :dep)
          AND (:arr IS NULL OR t.San_Bay_Den = :arr)
          AND (:from_date IS NULL OR DATE(cb.GioDi) >= :from_date)
          AND (:upcoming = 0 OR cb.GioDi >= NOW())
          AND (:kw IS NULL OR cb.SoHieuCB LIKE :kw OR cb.SoHieu LIKE :kw
               OR t.San_Bay_Di LIKE :kw OR t.San_Bay_Den LIKE :kw OR h.TenHang LIKE :kw)
    """
    crow = _row(db, sql_count, params)
    # (b) Lấy 1 trang — cùng JOIN + cùng WHERE, các cột alias như _load_flight_admin,
    #     thêm: ORDER BY cb.GioDi LIMIT :limit OFFSET :offset
    sql_page = """
        SELECT cb.IDChuyenBay AS ID_Chuyen_Bay, cb.SoHieuCB AS So_hieu_chuyen_bay,
               cb.GioDi AS Gio_di, cb.GioDen AS Gio_den, cb.TrangThai AS Trang_thai,
               cb.SoHieu AS So_hieu_may_bay, mb.Model AS Model, h.TenHang AS Ten_hang,
               t.San_Bay_Di AS Ma_SB_di, t.San_Bay_Den AS Ma_SB_den,
               (SELECT COUNT(*) FROM VE_MAY_BAY v WHERE v.IDChuyenBay = cb.IDChuyenBay) AS So_ve_da_ban
        FROM CHUYEN_BAY cb
        JOIN MAY_BAY mb ON mb.SoHieu = cb.SoHieu
        JOIN HANG_HANG_KHONG h ON h.MaHang = mb.MaHang
        JOIN TUYEN_BAY t ON t.MaTuyen = cb.MaTuyen
        WHERE (:airline IS NULL OR mb.MaHang = :airline)
          AND (:aircraft IS NULL OR cb.SoHieu = :aircraft)
          AND (:dep IS NULL OR t.San_Bay_Di = :dep)
          AND (:arr IS NULL OR t.San_Bay_Den = :arr)
          AND (:from_date IS NULL OR DATE(cb.GioDi) >= :from_date)
          AND (:upcoming = 0 OR cb.GioDi >= NOW())
          AND (:kw IS NULL OR cb.SoHieuCB LIKE :kw OR cb.SoHieu LIKE :kw
               OR t.San_Bay_Di LIKE :kw OR t.San_Bay_Den LIKE :kw OR h.TenHang LIKE :kw)
        ORDER BY cb.GioDi
        LIMIT :limit OFFSET :offset
    """
    rows = _rows(db, sql_page, params)
    # ──────────────────────────────────────────────
    total = int(crow["total"]) if crow else 0
    return schemas.PaginatedFlights(
        items=[_flight_payload(r) for r in rows],
        total=total, page=page, limit=limit, pages=max(1, -(-total // limit)),
    )


@app.post("/api/admin/flights", response_model=schemas.FlightAdminOut, status_code=201,
          dependencies=[Depends(require_admin)])
def admin_create_flight(payload: schemas.FlightCreate, db: Session = Depends(database.get_db)):
    _validate_flight(db, payload.So_hieu_may_bay, payload.Ma_SB_di, payload.Ma_SB_den,
                     payload.Gio_di, payload.Gio_den)
    ma_tuyen = _find_route(db, payload.Ma_SB_di, payload.Ma_SB_den)
    if not ma_tuyen:
        raise HTTPException(400, f"Chưa có tuyến bay {payload.Ma_SB_di}→{payload.Ma_SB_den} "
                                 f"trong TUYEN_BAY. Hãy tạo tuyến trước.")
    id_cb = _gen("CB")
    # ───────────── ĐIỀN TRUY VẤN (42) ─────────────
    # Thêm chuyến bay (sân bay đã gói trong MaTuyen):
    #   INSERT INTO CHUYEN_BAY (IDChuyenBay, SoHieuCB, GioDi, GioDen, TrangThai, SoHieuMayBay, MaTuyen)
    #   VALUES (:id_cb, :so_hieu_cb, :gio_di, :gio_den, :trang_thai, :so_hieu_may_bay, :ma_tuyen)
    sql = """
        INSERT INTO CHUYEN_BAY (IDChuyenBay, SoHieuCB, GioDi, GioDen, TrangThai, SoHieu, MaTuyen)
        VALUES (:id_cb, :so_hieu_cb, :gio_di, :gio_den, :trang_thai, :so_hieu_may_bay, :ma_tuyen)
    """
    _exec(db, sql, {
        "id_cb": id_cb, "so_hieu_cb": payload.So_hieu_chuyen_bay,
        "gio_di": payload.Gio_di, "gio_den": payload.Gio_den,
        "trang_thai": to_db_flight_status(payload.Trang_thai),
        "so_hieu_may_bay": payload.So_hieu_may_bay, "ma_tuyen": ma_tuyen,
    })
    # Seed giá GIA_CHUYEN_BAY cho cả 3 hạng của chuyến mới:
    seed_flight_fares(db, id_cb, payload.Gio_di, payload.Gio_den)
    db.commit()
    # ──────────────────────────────────────────────
    return _flight_payload(_load_flight_admin(db, id_cb))


@app.put("/api/admin/flights/{flight_id}", response_model=schemas.FlightAdminOut,
         dependencies=[Depends(require_admin)])
def admin_update_flight(flight_id: str, payload: schemas.FlightUpdate,
                        db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (43) ─────────────
    # Lấy chuyến hiện tại (kèm sân bay qua TUYEN_BAY). Cột cần trả (alias):
    #   So_hieu_may_bay, Ma_SB_di, Ma_SB_den, Gio_di, Gio_den
    #   SELECT cb.SoHieu AS So_hieu_may_bay, t.San_Bay_Di AS Ma_SB_di,
    #          t.San_Bay_Den AS Ma_SB_den, cb.GioDi AS Gio_di, cb.GioDen AS Gio_den
    #   FROM CHUYEN_BAY cb JOIN TUYEN_BAY t ON cb.MaTuyen = t.MaTuyen
    #   WHERE cb.IDChuyenBay = :flight_id
    sql = """
        SELECT cb.SoHieu AS So_hieu_may_bay, t.San_Bay_Di AS Ma_SB_di,
               t.San_Bay_Den AS Ma_SB_den, cb.GioDi AS Gio_di, cb.GioDen AS Gio_den
        FROM CHUYEN_BAY cb
        JOIN TUYEN_BAY t ON t.MaTuyen = cb.MaTuyen
        WHERE cb.IDChuyenBay = :flight_id
    """
    cb = _row(db, sql, {"flight_id": flight_id})
    # ──────────────────────────────────────────────
    if not cb:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")

    data = payload.model_dump(exclude_unset=True)
    so_hieu_may_bay = data.get("So_hieu_may_bay", cb["So_hieu_may_bay"])
    ma_sb_di = data.get("Ma_SB_di", cb["Ma_SB_di"])
    ma_sb_den = data.get("Ma_SB_den", cb["Ma_SB_den"])
    gio_di = data.get("Gio_di", cb["Gio_di"])
    gio_den = data.get("Gio_den", cb["Gio_den"])

    changing = any(k in data for k in ("So_hieu_may_bay", "Ma_SB_di", "Ma_SB_den", "Gio_di", "Gio_den"))
    ma_tuyen = None
    if changing:
        _validate_flight(db, so_hieu_may_bay, ma_sb_di, ma_sb_den, gio_di, gio_den,
                         exclude_id=flight_id, require_future=False)
        ma_tuyen = _find_route(db, ma_sb_di, ma_sb_den)
        if not ma_tuyen:
            raise HTTPException(400, f"Chưa có tuyến bay {ma_sb_di}→{ma_sb_den} trong TUYEN_BAY.")

    # ───────────── ĐIỀN TRUY VẤN (44) ─────────────
    # Cập nhật chuyến. Gợi ý: cập nhật SoHieuCB, GioDi, GioDen, SoHieuMayBay,
    # và MaTuyen (chỉ khi :ma_tuyen khác NULL → dùng COALESCE để giữ tuyến cũ):
    #   UPDATE CHUYEN_BAY
    #   SET SoHieuCB = COALESCE(:so_hieu_cb, SoHieuCB),
    #       GioDi = :gio_di, GioDen = :gio_den,
    #       SoHieuMayBay = :so_hieu_may_bay,
    #       MaTuyen = COALESCE(:ma_tuyen, MaTuyen)
    #   WHERE IDChuyenBay = :flight_id
    sql = """
        UPDATE CHUYEN_BAY
        SET SoHieuCB = COALESCE(:so_hieu_cb, SoHieuCB),
            GioDi = :gio_di, GioDen = :gio_den,
            SoHieu = :so_hieu_may_bay,
            MaTuyen = COALESCE(:ma_tuyen, MaTuyen)
        WHERE IDChuyenBay = :flight_id
    """
    _exec(db, sql, {
        "so_hieu_cb": data.get("So_hieu_chuyen_bay"),
        "gio_di": gio_di, "gio_den": gio_den,
        "so_hieu_may_bay": so_hieu_may_bay, "ma_tuyen": ma_tuyen,
        "flight_id": flight_id,
    })
    db.commit()
    # ──────────────────────────────────────────────
    return _flight_payload(_load_flight_admin(db, flight_id))


@app.patch("/api/admin/flights/{flight_id}/status", response_model=schemas.FlightAdminOut,
           dependencies=[Depends(require_admin)])
def admin_update_flight_status(flight_id: str, payload: schemas.FlightStatusUpdate,
                               db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (45) ─────────────
    # Chuyến tồn tại?  SELECT IDChuyenBay FROM CHUYEN_BAY WHERE IDChuyenBay = :flight_id
    sql = "SELECT IDChuyenBay FROM CHUYEN_BAY WHERE IDChuyenBay = :flight_id"
    if not _row(db, sql, {"flight_id": flight_id}):
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")
    # ───────────── ĐIỀN TRUY VẤN (46) ─────────────
    # Đổi trạng thái (giá trị enum: KeHoach/DangBay/DaHaCanh/BiHuy):
    #   UPDATE CHUYEN_BAY SET TrangThai = :trang_thai WHERE IDChuyenBay = :flight_id
    sql = "UPDATE CHUYEN_BAY SET TrangThai = :trang_thai WHERE IDChuyenBay = :flight_id"
    _exec(db, sql, {"trang_thai": to_db_flight_status(payload.Trang_thai), "flight_id": flight_id})
    db.commit()
    # ──────────────────────────────────────────────
    return _flight_payload(_load_flight_admin(db, flight_id))


@app.delete("/api/admin/flights/{flight_id}", dependencies=[Depends(require_admin)])
def admin_delete_flight(flight_id: str, db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (47) ─────────────
    # Chuyến tồn tại?  SELECT IDChuyenBay FROM CHUYEN_BAY WHERE IDChuyenBay = :flight_id
    sql = "SELECT IDChuyenBay FROM CHUYEN_BAY WHERE IDChuyenBay = :flight_id"
    if not _row(db, sql, {"flight_id": flight_id}):
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")
    # ───────────── ĐIỀN TRUY VẤN (48) ─────────────
    # Đã bán vé chưa? (cột trả: n)  SELECT COUNT(*) AS n FROM VE_MAY_BAY WHERE IDChuyenBay = :flight_id
    sql = "SELECT COUNT(*) AS n FROM VE_MAY_BAY WHERE IDChuyenBay = :flight_id"
    srow = _row(db, sql, {"flight_id": flight_id})
    # ──────────────────────────────────────────────
    sold = int(srow["n"]) if srow else 0
    if sold:
        raise HTTPException(409, f"Chuyến bay #{flight_id} đã bán {sold} vé nên không thể xoá. "
                                 f"Hãy chuyển trạng thái sang 'Hủy'.")
    # ───────────── ĐIỀN TRUY VẤN (49) ─────────────
    # Xoá bảng giá + giữ chỗ tạm của chuyến trước (FK không cascade), rồi xoá chuyến:
    _exec(db, "DELETE FROM GIA_CHUYEN_BAY WHERE IDChuyenBay = :flight_id", {"flight_id": flight_id})
    _exec(db, "DELETE FROM GIU_CHO_TAM WHERE IDChuyenBay = :flight_id", {"flight_id": flight_id})
    sql = "DELETE FROM CHUYEN_BAY WHERE IDChuyenBay = :flight_id"
    _exec(db, sql, {"flight_id": flight_id})
    db.commit()
    # ──────────────────────────────────────────────
    return {"Trang_thai": "Đã xoá", "ID_Chuyen_Bay": flight_id}


@app.get("/api/admin/flights/{flight_id}/manifest", response_model=schemas.ManifestOut,
         dependencies=[Depends(require_admin)])
def admin_manifest(flight_id: str, db: Session = Depends(database.get_db)):
    # ───────────── ĐIỀN TRUY VẤN (50) ─────────────
    # Lấy chuyến + sân bay. Cột cần trả (alias):
    #   ID_Chuyen_Bay, So_hieu_chuyen_bay, Ma_SB_di, Ma_SB_den, Gio_di, Gio_den
    #   SELECT cb.IDChuyenBay AS ID_Chuyen_Bay, cb.SoHieuCB AS So_hieu_chuyen_bay,
    #          t.San_Bay_Di AS Ma_SB_di, t.San_Bay_Den AS Ma_SB_den,
    #          cb.GioDi AS Gio_di, cb.GioDen AS Gio_den
    #   FROM CHUYEN_BAY cb JOIN TUYEN_BAY t ON cb.MaTuyen = t.MaTuyen
    #   WHERE cb.IDChuyenBay = :flight_id
    sql = """
        SELECT cb.IDChuyenBay AS ID_Chuyen_Bay, cb.SoHieuCB AS So_hieu_chuyen_bay,
               t.San_Bay_Di AS Ma_SB_di, t.San_Bay_Den AS Ma_SB_den,
               cb.GioDi AS Gio_di, cb.GioDen AS Gio_den
        FROM CHUYEN_BAY cb
        JOIN TUYEN_BAY t ON t.MaTuyen = cb.MaTuyen
        WHERE cb.IDChuyenBay = :flight_id
    """
    cb = _row(db, sql, {"flight_id": flight_id})
    # ──────────────────────────────────────────────
    if not cb:
        raise HTTPException(404, f"Không tìm thấy chuyến bay #{flight_id}")

    # ───────────── ĐIỀN TRUY VẤN (51) ─────────────
    # Danh sách hành khách của chuyến (qua đơn DON_DAT_VE → HANH_KHACH). Cột cần trả (alias):
    #   Ma_ve, Ho_ten, So_giay_to, Ngay_sinh, Quoc_tich, So_dien_thoai,
    #   Hang_ghe (=HangVe), Gia_ve, Trang_thai (=TrangThaiVe)
    sql = """
        SELECT ve.MaVe AS Ma_ve,
               COALESCE(pax.HoTen, hk.HoTen) AS Ho_ten,
               COALESCE(gt.SoGiayTo, '') AS So_giay_to,
               COALESCE(pax.NgaySinh, hk.NgaySinh) AS Ngay_sinh,
               COALESCE(pax.QuocTich, hk.QuocTich) AS Quoc_tich,
               COALESCE(pax.SDT, hk.SDT) AS So_dien_thoai,
               g.HangGhe AS Hang_ghe, ve.GiaVe AS Gia_ve, ve.TrangThaiVe AS Trang_thai
        FROM VE_MAY_BAY ve
        JOIN DON_DAT_VE dd ON ve.MaDonDat = dd.MaDonDat
        JOIN HANH_KHACH hk ON dd.MaHK = hk.MaHK
        LEFT JOIN GIAY_TO gt ON gt.MaGiayTo = ve.MaGiayTo
        LEFT JOIN HANH_KHACH pax ON pax.MaHK = gt.MaHK
        JOIN GHE_MAY_BAY g ON g.SoHieu = ve.SoHieuMayBay AND g.ViTriGhe = ve.ViTriGhe
        WHERE ve.IDChuyenBay = :flight_id
        ORDER BY g.HangGhe, Ho_ten
    """
    rows = _rows(db, sql, {"flight_id": flight_id})
    # ──────────────────────────────────────────────

    passengers = [
        schemas.ManifestPassenger(
            Ma_ve=r["Ma_ve"],
            Ho_ten=r["Ho_ten"],
            So_giay_to=r["So_giay_to"],
            Ngay_sinh=r["Ngay_sinh"],
            Quoc_tich=r["Quoc_tich"],
            So_dien_thoai=r["So_dien_thoai"],
            Hang_ghe=ENUM_TO_DISPLAY.get(r["Hang_ghe"], r["Hang_ghe"]),
            Gia_ve=float(r["Gia_ve"]),
            Trang_thai=TICKET_STATUS_DISPLAY.get(r["Trang_thai"], r["Trang_thai"]),
        )
        for r in rows
    ]
    return schemas.ManifestOut(
        ID_Chuyen_Bay=cb["ID_Chuyen_Bay"],
        So_hieu_chuyen_bay=cb["So_hieu_chuyen_bay"],
        Tuyen=f"{cb['Ma_SB_di']} → {cb['Ma_SB_den']}",
        Gio_di=cb["Gio_di"],
        Gio_den=cb["Gio_den"],
        So_khach=len(passengers),
        Hanh_khach=passengers,
    )
