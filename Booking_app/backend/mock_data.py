"""Sinh DỮ LIỆU MOCK lớn & hợp lý cho flight_booking — đủ để optimizer dùng index.

Chạy:  cd Booking_app/backend && ../../.venv/bin/python mock_data.py

Quy mô (chỉnh ở phần CONFIG): ~28 sân bay, 6 hãng, ~48 máy bay (+sơ đồ ghế),
~750 tuyến, ~4.000 chuyến (+giá), ~250 nhân viên (+phân công), ~8.000 hành khách
(+giấy tờ), ~3.000 tài khoản, ~20.000 đơn, ~40.000 vé, thanh toán & hành lý.
Ghế/giá nhất quán với backend (generate_seats / calc_price). Giữ tài khoản admin.
"""
import random
import string
from datetime import datetime, timedelta

from sqlalchemy import text

import database
from main import SEAT_CLASSES, calc_price, generate_seats

random.seed(2026)
db = database.SessionLocal()
NOW = datetime.now()

# ----------------------------- CONFIG ---------------------------------------
N_AIRCRAFT   = 48
FLIGHTS      = 4000
N_STAFF      = 250
N_PASSENGERS = 8000
N_ACCOUNTS   = 3000          # số hành khách có tài khoản đăng nhập
TICKETS      = 40000         # mục tiêu số vé (bảng fact lớn cho index)
DAYS_BACK, DAYS_FWD = 30, 60 # chuyến rải từ NOW-30 ngày .. NOW+60 ngày
BATCH = 1000


def ex(sql, params=None):
    db.execute(text(sql), params or {})


def gen(prefix, n=8):
    return prefix + ''.join(random.choices(string.ascii_uppercase + string.digits, k=n))


def insert_many(table, cols, rows):
    if not rows:
        return
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(':' + c for c in cols)})"
    for i in range(0, len(rows), BATCH):
        db.execute(text(sql), rows[i:i + BATCH])


# --- 0. Dọn dữ liệu cũ (tắt FK check cho nhanh & khỏi lo thứ tự) ------------
ex("SET FOREIGN_KEY_CHECKS=0")
for t in ["GIU_CHO_TAM", "HANH_LY", "VE_MAY_BAY", "GIAY_TO", "THANH_TOAN",
          "DON_DAT_VE", "GIA_CHUYEN_BAY", "PHAN_CONG", "CHUYEN_BAY",
          "GHE_MAY_BAY", "MAY_BAY", "TUYEN_BAY", "SAN_BAY", "HANH_KHACH"]:
    ex(f"DELETE FROM {t}")
ex("DELETE FROM NHAN_VIEN_HK")
ex("DELETE FROM TAI_KHOAN WHERE MaVaiTro = 'KHACHHANG' OR MaVaiTro IS NULL")
ex("DELETE FROM HANG_HANG_KHONG")
ex("SET FOREIGN_KEY_CHECKS=1")

# --- 1. Hãng hàng không ------------------------------------------------------
AIRLINES = [
    ("VN", "Vietnam Airlines"), ("VJ", "Vietjet Air"), ("QH", "Bamboo Airways"),
    ("BL", "Pacific Airlines"), ("VU", "Vietravel Airlines"), ("0V", "Vasco"),
]
insert_many("HANG_HANG_KHONG", ["MaHang", "TenHang", "QuocGia", "SDT", "Email"],
            [{"MaHang": m, "TenHang": t, "QuocGia": "Việt Nam",
              "SDT": f"1900{1000 + i}", "Email": f"contact@{m.lower()}.vn"}
             for i, (m, t) in enumerate(AIRLINES)])

# --- 2. Sân bay --------------------------------------------------------------
AIRPORTS = [
    ("HAN", "Nội Bài", "Hà Nội"), ("SGN", "Tân Sơn Nhất", "TP. Hồ Chí Minh"),
    ("DAD", "Đà Nẵng", "Đà Nẵng"), ("CXR", "Cam Ranh", "Nha Trang"),
    ("PQC", "Phú Quốc", "Phú Quốc"), ("HPH", "Cát Bi", "Hải Phòng"),
    ("VII", "Vinh", "Vinh"), ("HUI", "Phú Bài", "Huế"),
    ("DLI", "Liên Khương", "Đà Lạt"), ("BMV", "Buôn Ma Thuột", "Buôn Ma Thuột"),
    ("VCA", "Cần Thơ", "Cần Thơ"), ("UIH", "Phù Cát", "Quy Nhơn"),
    ("THD", "Thọ Xuân", "Thanh Hóa"), ("VDH", "Đồng Hới", "Đồng Hới"),
    ("PXU", "Pleiku", "Pleiku"), ("TBB", "Tuy Hòa", "Tuy Hòa"),
    ("VKG", "Rạch Giá", "Rạch Giá"), ("CAH", "Cà Mau", "Cà Mau"),
    ("DIN", "Điện Biên", "Điện Biên"), ("VCL", "Chu Lai", "Tam Kỳ"),
    ("BKK", "Suvarnabhumi", "Bangkok"), ("SIN", "Changi", "Singapore"),
    ("ICN", "Incheon", "Seoul"), ("NRT", "Narita", "Tokyo"),
    ("KUL", "Kuala Lumpur", "Kuala Lumpur"), ("HKG", "Hong Kong", "Hong Kong"),
    ("TPE", "Đào Viên", "Đài Bắc"), ("SYD", "Kingsford Smith", "Sydney"),
]
insert_many("SAN_BAY", ["MaSB", "TenSanBay", "ThanhPho", "QuocGia", "MuiGio", "KinhDo", "ViDo"],
            [{"MaSB": m, "TenSanBay": t, "ThanhPho": tp,
              "QuocGia": "Việt Nam" if i < 20 else "Quốc tế",
              "MuiGio": 7, "KinhDo": round(random.uniform(100, 145), 4),
              "ViDo": round(random.uniform(-35, 40), 4)}
             for i, (m, t, tp) in enumerate(AIRPORTS)])
airport_codes = [a[0] for a in AIRPORTS]

# --- 3. Máy bay + sơ đồ ghế --------------------------------------------------
MODELS = [("Airbus A321", 184), ("Airbus A320", 180), ("Boeing 787-9", 274),
          ("Airbus A350", 305), ("Embraer E190", 98), ("ATR 72", 68)]
may_bay_rows, ghe_rows = [], []
aircraft = {}   # SoHieu -> (MaHang, [seats])
for i in range(N_AIRCRAFT):
    ma_hang = random.choice(AIRLINES)[0]
    model, cap = random.choice(MODELS)
    so_hieu = f"{ma_hang}{100 + i}"
    may_bay_rows.append({"SoHieu": so_hieu, "Model": model, "SucChua": cap, "MaHang": ma_hang})
    seats = generate_seats(cap)
    for vi_tri, hang in seats:
        ghe_rows.append({"SoHieu": so_hieu, "ViTriGhe": vi_tri, "HangGhe": hang})
    aircraft[so_hieu] = (ma_hang, [s[0] for s in seats], {s[0]: s[1] for s in seats})
insert_many("MAY_BAY", ["SoHieu", "Model", "SucChua", "MaHang"], may_bay_rows)
insert_many("GHE_MAY_BAY", ["SoHieu", "ViTriGhe", "HangGhe"], ghe_rows)
aircraft_ids = list(aircraft)

# --- 4. Tuyến bay (mọi cặp sân bay có hướng) --------------------------------
tuyen_rows, routes = [], []
for di in airport_codes:
    for den in airport_codes:
        if di == den:
            continue
        phut = random.randint(45, 360)
        ma = f"{di}{den}"
        tuyen_rows.append({"MaTuyen": ma, "San_Bay_Di": di, "San_Bay_Den": den,
                           "KhoangCach": round(phut * 11.5, 2), "ThoiGianBayPhut": phut})
        routes.append((ma, phut))
insert_many("TUYEN_BAY", ["MaTuyen", "San_Bay_Di", "San_Bay_Den", "KhoangCach", "ThoiGianBayPhut"],
            tuyen_rows)

# --- 5. Chuyến bay + giá -----------------------------------------------------
cb_rows, gia_rows = [], []
flights = []   # (id, sohieu_mb, gio_di, gio_den, status, {enum:gia})
for i in range(FLIGHTS):
    ma_tuyen, phut = random.choice(routes)
    so_hieu_mb = random.choice(aircraft_ids)
    ma_hang = aircraft[so_hieu_mb][0]
    day = NOW.date() + timedelta(days=random.randint(-DAYS_BACK, DAYS_FWD))
    gio_di = datetime(day.year, day.month, day.day,
                      random.randint(5, 22), random.choice([0, 15, 30, 45]))
    gio_den = gio_di + timedelta(minutes=phut)
    if random.random() < 0.04:
        status = "BiHuy"
    elif gio_den < NOW:
        status = "DaHaCanh"
    elif gio_di <= NOW <= gio_den:
        status = "DangBay"
    else:
        status = "KeHoach"
    id_cb = f"CB{i:06d}"
    cb_rows.append({"IDChuyenBay": id_cb, "SoHieuCB": f"{ma_hang}{random.randint(100, 9999)}",
                    "GioDi": gio_di, "GioDen": gio_den, "TrangThai": status,
                    "CongKhoiHanh": f"{random.choice('ABCD')}{random.randint(1, 30)}",
                    "SoHieu": so_hieu_mb, "MaTuyen": ma_tuyen})
    price = {}
    mult = random.uniform(0.85, 1.4)   # biến động giá theo chuyến
    for ten, cfg in SEAT_CLASSES.items():
        g = round(calc_price(gio_di, gio_den, ten) * mult, -3)
        price[cfg["enum"]] = g
        gia_rows.append({"IDChuyenBay": id_cb, "HangGhe": cfg["enum"], "GiaGoc": g})
    flights.append((id_cb, so_hieu_mb, gio_di, gio_den, status, price))
insert_many("CHUYEN_BAY", ["IDChuyenBay", "SoHieuCB", "GioDi", "GioDen", "TrangThai",
                           "CongKhoiHanh", "SoHieu", "MaTuyen"], cb_rows)
insert_many("GIA_CHUYEN_BAY", ["IDChuyenBay", "HangGhe", "GiaGoc"], gia_rows)

# --- 6. Nhân viên + phân công ------------------------------------------------
HO = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Phan", "Vũ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý"]
TEN = ["An", "Bình", "Cường", "Dũng", "Hà", "Hải", "Hùng", "Lan", "Linh", "Mai", "Minh", "Nam",
       "Ngọc", "Phong", "Quân", "Sơn", "Thảo", "Trang", "Tuấn", "Vân", "Việt", "Yến", "Khánh", "Như"]


def full_name():
    return f"{random.choice(HO)} {random.choice(TEN)} {random.choice(TEN)}"


nv_rows = []
nv_by_airline = {a[0]: [] for a in AIRLINES}
for i in range(N_STAFF):
    ma_hang = random.choice(AIRLINES)[0]
    ma_nv = f"NV{i:05d}"
    nv_rows.append({"MaNV": ma_nv, "HoTen": full_name(),
                    "Email": f"nv{i}@{ma_hang.lower()}.vn", "SDT": f"028{i:07d}",
                    "NgaySinh": datetime(random.randint(1975, 2000), random.randint(1, 12), random.randint(1, 28)).date(),
                    "MaVaiTro": None, "MaTaiKhoan": None, "MaHang": ma_hang})
    nv_by_airline[ma_hang].append(ma_nv)
insert_many("NHAN_VIEN_HK", ["MaNV", "HoTen", "Email", "SDT", "NgaySinh", "MaVaiTro", "MaTaiKhoan", "MaHang"], nv_rows)

ROLES_CREW = ["Cơ trưởng", "Cơ phó", "Tiếp viên trưởng", "Tiếp viên"]
pc_rows, pc_seen = [], set()
for (id_cb, so_hieu_mb, *_rest) in flights:
    if random.random() < 0.6:          # 60% chuyến có phân công tổ bay
        ma_hang = aircraft[so_hieu_mb][0]
        crew = nv_by_airline.get(ma_hang) or []
        if crew:
            for ma_nv in random.sample(crew, k=min(len(crew), random.randint(2, 4))):
                if (id_cb, ma_nv) not in pc_seen:
                    pc_seen.add((id_cb, ma_nv))
                    pc_rows.append({"IDChuyenBay": id_cb, "MaNV": ma_nv, "VaiTro": random.choice(ROLES_CREW)})
insert_many("PHAN_CONG", ["IDChuyenBay", "MaNV", "VaiTro"], pc_rows)

# --- 7. Hành khách + giấy tờ + tài khoản ------------------------------------
QT = ["Việt Nam", "Việt Nam", "Việt Nam", "Hoa Kỳ", "Nhật Bản", "Hàn Quốc", "Anh", "Pháp", "Úc"]
hk_rows, gt_rows = [], []
pax = []   # (MaHK, MaGiayTo_CCCD)
for i in range(N_PASSENGERS):
    ma_hk = f"HK{i:06d}"
    hk_rows.append({"MaHK": ma_hk, "HoTen": full_name(),
                    "NgaySinh": datetime(random.randint(1955, 2015), random.randint(1, 12), random.randint(1, 28)).date(),
                    "QuocTich": random.choice(QT), "Email": f"khach{i}@gmail.com",
                    "SDT": f"09{i:08d}"[:11], "MaTaiKhoan": None})
    ma_gt = f"GT{i:06d}"
    gt_rows.append({"MaGiayTo": ma_gt, "LoaiGiayTo": "CCCD", "SoGiayTo": f"0{i:011d}",
                    "QuocGiaCap": "Việt Nam",
                    "NgayHetHan": (NOW + timedelta(days=random.randint(-200, 3650))).date(), "MaHK": ma_hk})
    # ~25% có thêm Passport (một số sắp hết hạn để demo truy vấn hạn hộ chiếu)
    if random.random() < 0.25:
        gt_rows.append({"MaGiayTo": f"GP{i:06d}", "LoaiGiayTo": "Passport",
                        "SoGiayTo": f"P{i:07d}", "QuocGiaCap": "Việt Nam",
                        "NgayHetHan": (NOW + timedelta(days=random.randint(-120, 3650))).date(), "MaHK": ma_hk})
    pax.append((ma_hk, ma_gt))
insert_many("HANH_KHACH", ["MaHK", "HoTen", "NgaySinh", "QuocTich", "Email", "SDT", "MaTaiKhoan"], hk_rows)
insert_many("GIAY_TO", ["MaGiayTo", "LoaiGiayTo", "SoGiayTo", "QuocGiaCap", "NgayHetHan", "MaHK"], gt_rows)

from main import auth  # noqa: E402  (băm mật khẩu giống app)
pwd_hash = auth.hash_password("khach123")
tk_rows, link_rows, acc_of = [], [], {}
for i in range(min(N_ACCOUNTS, N_PASSENGERS)):
    ma_hk = pax[i][0]
    ma_tk = f"TKK{i:06d}"
    tk_rows.append({"MaTaiKhoan": ma_tk, "TenDangNhap": f"khach{i}@gmail.com",
                    "MatKhauHash": pwd_hash, "TrangThai": "HoatDong", "MaVaiTro": "KHACHHANG"})
    link_rows.append({"hk": ma_hk, "tk": ma_tk})
    acc_of[ma_hk] = ma_tk
insert_many("TAI_KHOAN", ["MaTaiKhoan", "TenDangNhap", "MatKhauHash", "TrangThai", "MaVaiTro"], tk_rows)
for i in range(0, len(link_rows), BATCH):
    db.execute(text("UPDATE HANH_KHACH SET MaTaiKhoan = :tk WHERE MaHK = :hk"), link_rows[i:i + BATCH])

# --- 8. Đơn đặt + vé + thanh toán + hành lý ---------------------------------
PTTT = ["TheTinDung", "ChuyenKhoan", "ViDienTu", "TienMat"]
don_rows, ve_rows, tt_rows, hl_rows = [], [], [], []
made = 0
sellable = [f for f in flights if f[4] != "BiHuy"]
random.shuffle(sellable)

for (id_cb, so_hieu_mb, gio_di, gio_den, status, price) in sellable:
    if made >= TICKETS:
        break
    seats = aircraft[so_hieu_mb][1][:]
    random.shuffle(seats)
    target = int(len(seats) * random.uniform(0.2, 0.9))
    pos = 0
    da_qua = gio_den < NOW
    while pos < target and made < TICKETS:
        grp = min(random.randint(1, 3), target - pos)
        ma_don = gen("DD")
        holder = random.choice(pax)
        ngay_dat = gio_di - timedelta(days=random.randint(1, 45), hours=random.randint(0, 23))
        tien = 0.0
        for k in range(grp):
            seat = seats[pos + k]
            p_hk, p_gt = random.choice(pax)
            enum = aircraft[so_hieu_mb][2][seat]   # hạng của ghế đã gán
            gia = float(price[enum])
            tien += gia
            if da_qua:
                tve = "HoanVe" if random.random() < 0.1 else "DaSuDung"
                ckin = "DaCheckin"
            else:
                tve = "HoanVe" if random.random() < 0.05 else "ChuaSuDung"
                ckin = "ChuaCheckin"
            mave = gen("VE", 6)
            ve_rows.append({"MaVe": mave, "GiaVe": gia, "TrangThaiVe": tve,
                            "TrangThaiCheckin": ckin, "MaDonDat": ma_don, "IDChuyenBay": id_cb,
                            "SoHieuMayBay": so_hieu_mb, "ViTriGhe": seat, "MaGiayTo": p_gt})
            if random.random() < 0.5:
                hl_rows.append({"MaHanhLy": gen("HL"), "PhiHanhLy": random.choice([0, 200000, 350000, 500000]),
                                "TrongLuong": round(random.uniform(7, 32), 1),
                                "TrangThaiKiemSoat": random.choice(["DaKiemTra", "ChuaKiemTra", "TamGiu"]),
                                "MaVe": mave})
        don_rows.append({"MaDonDat": ma_don, "NgayDat": ngay_dat,
                         "TrangThaiDon": "DaThanhToan" if random.random() < 0.9 else "DaHuy",
                         "MaHK": holder[0], "MaTaiKhoan": acc_of.get(holder[0])})
        tt_rows.append({"MaTT": gen("TT"), "So_Tien": tien if tien > 0 else 1000,
                        "TrangThaiTT": random.choices(["ThanhCong", "DangXuLy", "ThatBai"], [0.9, 0.06, 0.04])[0],
                        "PhuongThucTT": random.choice(PTTT), "ThoiGianTT": ngay_dat, "MaDonDat": ma_don})
        pos += grp
        made += grp

insert_many("DON_DAT_VE", ["MaDonDat", "NgayDat", "TrangThaiDon", "MaHK", "MaTaiKhoan"], don_rows)
insert_many("VE_MAY_BAY", ["MaVe", "GiaVe", "TrangThaiVe", "TrangThaiCheckin", "MaDonDat",
                           "IDChuyenBay", "SoHieuMayBay", "ViTriGhe", "MaGiayTo"], ve_rows)
insert_many("THANH_TOAN", ["MaTT", "So_Tien", "TrangThaiTT", "PhuongThucTT", "ThoiGianTT", "MaDonDat"], tt_rows)
insert_many("HANH_LY", ["MaHanhLy", "PhiHanhLy", "TrongLuong", "TrangThaiKiemSoat", "MaVe"], hl_rows)

db.commit()
db.close()
print("===== MOCK DATA xong =====")
for label, n in [
    ("Hãng", len(AIRLINES)), ("Sân bay", len(AIRPORTS)), ("Tuyến", len(tuyen_rows)),
    ("Máy bay", len(may_bay_rows)), ("Ghế", len(ghe_rows)), ("Chuyến", len(cb_rows)),
    ("Giá chuyến", len(gia_rows)), ("Nhân viên", len(nv_rows)), ("Phân công", len(pc_rows)),
    ("Hành khách", len(hk_rows)), ("Giấy tờ", len(gt_rows)), ("Tài khoản khách", len(tk_rows)),
    ("Đơn đặt", len(don_rows)), ("Vé", len(ve_rows)), ("Thanh toán", len(tt_rows)),
    ("Hành lý", len(hl_rows)),
]:
    print(f"  {label:16}: {n:>7,}")
