"""Nạp dữ liệu mẫu cho database flight_booking.

Chạy:  cd Booking_app/backend && ../../.venv/bin/python seed.py

Script xoá sạch dữ liệu nghiệp vụ rồi nạp lại (giữ tài khoản admin do main.py seed).
Ghế (GHE_MAY_BAY) và giá (GIA_CHUYEN_BAY) được sinh bằng chính helper của app
(generate_seats / calc_price) để luôn khớp logic backend.
"""
from datetime import datetime, time, timedelta

from sqlalchemy import text

import database
from main import SEAT_CLASSES, calc_price, generate_seats

db = database.SessionLocal()


def ex(sql, **params):
    db.execute(text(sql), params)


# --- 1. Dọn dữ liệu cũ (thứ tự an toàn FK) -----------------------------------
for t in ["GIU_CHO_TAM", "HANH_LY", "VE_MAY_BAY", "GIAY_TO", "THANH_TOAN",
          "DON_DAT_VE", "GIA_CHUYEN_BAY", "PHAN_CONG", "CHUYEN_BAY",
          "GHE_MAY_BAY", "MAY_BAY", "TUYEN_BAY", "SAN_BAY"]:
    ex(f"DELETE FROM {t}")
ex("DELETE FROM HANH_KHACH")
ex("DELETE FROM TAI_KHOAN WHERE MaVaiTro = 'KHACHHANG'")
ex("DELETE FROM HANG_HANG_KHONG")

# --- 2. Hãng hàng không ------------------------------------------------------
airlines = [
    ("VN", "Vietnam Airlines", "Việt Nam", "1900-1100", "contact@vietnamairlines.com"),
    ("VJ", "Vietjet Air", "Việt Nam", "1900-1886", "support@vietjetair.com"),
    ("QH", "Bamboo Airways", "Việt Nam", "1900-1166", "care@bambooairways.com"),
]
for ma, ten, qg, sdt, email in airlines:
    ex("""INSERT INTO HANG_HANG_KHONG (MaHang, TenHang, QuocGia, SDT, Email)
          VALUES (:a, :b, :c, :d, :e)""", a=ma, b=ten, c=qg, d=sdt, e=email)

# --- 3. Sân bay --------------------------------------------------------------
airports = [
    ("HAN", "Nội Bài", "Hà Nội", "Việt Nam", 7, 105.8019, 21.2212),
    ("SGN", "Tân Sơn Nhất", "TP. Hồ Chí Minh", "Việt Nam", 7, 106.6520, 10.8188),
    ("DAD", "Đà Nẵng", "Đà Nẵng", "Việt Nam", 7, 108.1996, 16.0439),
]
for ma, ten, tp, qg, mg, kd, vd in airports:
    ex("""INSERT INTO SAN_BAY (MaSB, TenSanBay, ThanhPho, QuocGia, MuiGio, KinhDo, ViDo)
          VALUES (:a, :b, :c, :d, :e, :f, :g)""",
       a=ma, b=ten, c=tp, d=qg, e=mg, f=kd, g=vd)

# --- 4. Máy bay + sơ đồ ghế --------------------------------------------------
aircraft = [
    ("VN221", "Airbus A321", 180, "VN"),
    ("VJ333", "Airbus A320", 180, "VJ"),
    ("QH118", "Airbus A321", 180, "QH"),
]
for so_hieu, model, suc_chua, ma_hang in aircraft:
    ex("""INSERT INTO MAY_BAY (SoHieu, Model, SucChua, MaHang)
          VALUES (:a, :b, :c, :d)""", a=so_hieu, b=model, c=suc_chua, d=ma_hang)
    for vi_tri, hang in generate_seats(suc_chua):
        ex("""INSERT INTO GHE_MAY_BAY (SoHieu, ViTriGhe, HangGhe)
              VALUES (:a, :b, :c)""", a=so_hieu, b=vi_tri, c=hang)

# --- 5. Tuyến bay (cả 2 chiều) ----------------------------------------------
routes = [
    ("HAN_SGN", "HAN", "SGN", 1160, 125),
    ("SGN_HAN", "SGN", "HAN", 1160, 125),
    ("HAN_DAD", "HAN", "DAD", 630, 80),
    ("DAD_HAN", "DAD", "HAN", 630, 80),
    ("SGN_DAD", "SGN", "DAD", 610, 85),
    ("DAD_SGN", "DAD", "SGN", 610, 85),
]
for ma, di, den, kc, phut in routes:
    ex("""INSERT INTO TUYEN_BAY (MaTuyen, San_Bay_Di, San_Bay_Den, KhoangCach, ThoiGianBayPhut)
          VALUES (:a, :b, :c, :d, :e)""", a=ma, b=di, c=den, d=kc, e=phut)

route_minutes = {r[0]: r[4] for r in routes}

# --- 6. Chuyến bay + giá (10 ngày tới, mỗi tuyến 2 khung giờ) ----------------
# Phân bổ máy bay theo hãng của tuyến (đơn giản: HAN/SGN dùng VN221, DAD dùng QH118, xen VJ333)
plan = [
    ("HAN_SGN", "VN221", "VN211", time(7, 0)),
    ("HAN_SGN", "VJ333", "VJ511", time(15, 30)),
    ("SGN_HAN", "VN221", "VN212", time(11, 0)),
    ("SGN_HAN", "VJ333", "VJ512", time(19, 30)),
    ("HAN_DAD", "QH118", "QH121", time(8, 30)),
    ("DAD_HAN", "QH118", "QH122", time(12, 0)),
    ("SGN_DAD", "VJ333", "VJ611", time(9, 0)),
    ("DAD_SGN", "VJ333", "VJ612", time(13, 0)),
]
today = datetime.now().date()
n_flights = 0
for d in range(10):
    day = today + timedelta(days=d)
    for ma_tuyen, may_bay, so_hieu_cb, gio in plan:
        gio_di = datetime.combine(day, gio)
        gio_den = gio_di + timedelta(minutes=route_minutes[ma_tuyen])
        id_cb = f"CB{day:%y%m%d}{so_hieu_cb}"
        ex("""INSERT INTO CHUYEN_BAY
                 (IDChuyenBay, SoHieuCB, GioDi, GioDen, TrangThai, CongKhoiHanh, SoHieu, MaTuyen)
              VALUES (:id, :cb, :gd, :gden, 'KeHoach', :cong, :mb, :mt)""",
           id=id_cb, cb=so_hieu_cb, gd=gio_di, gden=gio_den,
           cong=f"A{(d % 9) + 1}", mb=may_bay, mt=ma_tuyen)
        for ten, cfg in SEAT_CLASSES.items():
            ex("""INSERT INTO GIA_CHUYEN_BAY (IDChuyenBay, HangGhe, GiaGoc)
                  VALUES (:id, :h, :gia)""",
               id=id_cb, h=cfg["enum"], gia=calc_price(gio_di, gio_den, ten))
        n_flights += 1

db.commit()
db.close()
print(f"Seed xong: {len(airlines)} hãng, {len(airports)} sân bay, "
      f"{len(aircraft)} máy bay, {len(routes)} tuyến, {n_flights} chuyến bay.")
