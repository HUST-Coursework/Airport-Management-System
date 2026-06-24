"""Mô hình ORM phản ánh schema thật của database **flight_booking**
(xem Data_base/Create.sql).

⚠️ LƯU Ý QUAN TRỌNG:
- Theo yêu cầu bài tập, toàn bộ truy vấn trong `main.py` được viết bằng **SQL THUẦN**
  (qua `sqlalchemy.text(...)`), KHÔNG dùng ORM. File này chỉ để **tra cứu tên bảng /
  tên cột** khi viết SQL. (main.py KHÔNG import models.)
- Vì DB đã được tạo sẵn bằng Create.sql nên `main.py` KHÔNG gọi `create_all()`.

Thiết kế mới (so với bản cũ):
    GHE_MAY_BAY    : sơ đồ ghế thật theo máy bay (thay SucChua × tỉ lệ)
    GIA_CHUYEN_BAY : giá theo chuyến × hạng ghế (thay calc_price động)
    GIU_CHO_TAM    : giữ ghế tạm có thời hạn
    GIAY_TO        : giấy tờ tách khỏi HANH_KHACH (1 khách: nhiều giấy tờ)
    VE_MAY_BAY     : bỏ HangVe, trỏ tới 1 GHẾ cụ thể + 1 GIAY_TO
    Auth lật chiều: HANH_KHACH/NHAN_VIEN_HK trỏ tới TAI_KHOAN
"""
from sqlalchemy import (
    Column, Integer, String, DECIMAL, Date, DateTime,
    ForeignKey, Text, func, ForeignKeyConstraint, PrimaryKeyConstraint,
)
from database import Base


class VaiTro(Base):
    __tablename__ = "VAI_TRO"
    MaVaiTro = Column(String(20), primary_key=True)
    TenVaiTro = Column(String(100), nullable=False)
    MoTa = Column(Text)


class TaiKhoan(Base):
    __tablename__ = "TAI_KHOAN"
    MaTaiKhoan = Column(String(50), primary_key=True)
    TenDangNhap = Column(String(100), nullable=False, unique=True)
    MatKhauHash = Column(String(255), nullable=False)
    TrangThai = Column(String(30), default="HoatDong")   # HoatDong/TamKhoa/DaXoa
    MaVaiTro = Column(String(20), ForeignKey("VAI_TRO.MaVaiTro"))


class HangHangKhong(Base):
    __tablename__ = "HANG_HANG_KHONG"
    MaHang = Column(String(20), primary_key=True)
    TenHang = Column(String(150), nullable=False)
    QuocGia = Column(String(60))
    SDT = Column(String(20))
    Email = Column(String(150))


class HanhKhach(Base):
    __tablename__ = "HANH_KHACH"
    MaHK = Column(String(20), primary_key=True)
    HoTen = Column(String(150), nullable=False)
    NgaySinh = Column(Date)
    QuocTich = Column(String(60))
    Email = Column(String(150))
    SDT = Column(String(20))
    MaTaiKhoan = Column(String(50), ForeignKey("TAI_KHOAN.MaTaiKhoan"), unique=True)


class NhanVienHK(Base):
    __tablename__ = "NHAN_VIEN_HK"
    MaNV = Column(String(20), primary_key=True)
    HoTen = Column(String(150), nullable=False)
    Email = Column(String(150))
    SDT = Column(String(20))
    NgaySinh = Column(Date)
    MaVaiTro = Column(String(20), ForeignKey("VAI_TRO.MaVaiTro"))
    MaTaiKhoan = Column(String(50), ForeignKey("TAI_KHOAN.MaTaiKhoan"), unique=True)
    MaHang = Column(String(20), ForeignKey("HANG_HANG_KHONG.MaHang"))


class SanBay(Base):
    __tablename__ = "SAN_BAY"
    MaSB = Column(String(10), primary_key=True)
    TenSanBay = Column(String(150), nullable=False)
    ThanhPho = Column(String(100))
    QuocGia = Column(String(60))
    MuiGio = Column(DECIMAL(4, 2), nullable=False, default=0)
    KinhDo = Column(DECIMAL(10, 6))
    ViDo = Column(DECIMAL(10, 6))


class TuyenBay(Base):
    __tablename__ = "TUYEN_BAY"
    MaTuyen = Column(String(20), primary_key=True)
    San_Bay_Di = Column(String(10), ForeignKey("SAN_BAY.MaSB"), nullable=False)
    San_Bay_Den = Column(String(10), ForeignKey("SAN_BAY.MaSB"), nullable=False)
    KhoangCach = Column(DECIMAL(10, 2))
    ThoiGianBayPhut = Column(Integer)


class MayBay(Base):
    __tablename__ = "MAY_BAY"
    SoHieu = Column(String(20), primary_key=True)
    Model = Column(String(100))
    SucChua = Column(Integer)
    MaHang = Column(String(20), ForeignKey("HANG_HANG_KHONG.MaHang"), nullable=False)


class GheMayBay(Base):
    __tablename__ = "GHE_MAY_BAY"
    SoHieu = Column(String(20), ForeignKey("MAY_BAY.SoHieu"), primary_key=True)
    ViTriGhe = Column(String(10), primary_key=True)
    HangGhe = Column(String(30))   # PhoThong/ThuongGia/HangNhat


class ChuyenBay(Base):
    __tablename__ = "CHUYEN_BAY"
    IDChuyenBay = Column(String(30), primary_key=True)
    GioDi = Column(DateTime, nullable=False)
    GioDen = Column(DateTime, nullable=False)
    TrangThai = Column(String(30), default="KeHoach")  # KeHoach/DangBay/DaHaCanh/BiHuy
    CongKhoiHanh = Column(String(20))
    SoHieuCB = Column(String(20))
    MaTuyen = Column(String(20), ForeignKey("TUYEN_BAY.MaTuyen"), nullable=False)
    SoHieu = Column(String(20), ForeignKey("MAY_BAY.SoHieu"), nullable=False)


class GiaChuyenBay(Base):
    __tablename__ = "GIA_CHUYEN_BAY"
    IDChuyenBay = Column(String(30), ForeignKey("CHUYEN_BAY.IDChuyenBay"), primary_key=True)
    HangGhe = Column(String(30), primary_key=True)
    GiaGoc = Column(DECIMAL(15, 2), nullable=False)


class PhanCong(Base):
    __tablename__ = "PHAN_CONG"
    IDChuyenBay = Column(String(30), ForeignKey("CHUYEN_BAY.IDChuyenBay"), primary_key=True)
    MaNV = Column(String(20), ForeignKey("NHAN_VIEN_HK.MaNV"), primary_key=True)
    VaiTro = Column(String(50))


class DonDatVe(Base):
    __tablename__ = "DON_DAT_VE"
    MaDonDat = Column(String(30), primary_key=True)
    NgayDat = Column(DateTime, server_default=func.now())
    TrangThaiDon = Column(String(30), default="ChoThanhToan")  # ChoThanhToan/DaThanhToan/DaHuy
    MaHK = Column(String(20), ForeignKey("HANH_KHACH.MaHK"), nullable=False)
    MaTaiKhoan = Column(String(50), ForeignKey("TAI_KHOAN.MaTaiKhoan"))


class GiayTo(Base):
    __tablename__ = "GIAY_TO"
    MaGiayTo = Column(String(30), primary_key=True)
    LoaiGiayTo = Column(String(50), nullable=False)
    SoGiayTo = Column(String(50), nullable=False)
    QuocGiaCap = Column(String(60))
    NgayHetHan = Column(Date)
    MaHK = Column(String(20), ForeignKey("HANH_KHACH.MaHK"), nullable=False)


class VeMayBay(Base):
    __tablename__ = "VE_MAY_BAY"
    MaVe = Column(String(30), primary_key=True)
    GiaVe = Column(DECIMAL(15, 2), nullable=False)
    TrangThaiVe = Column(String(30), default="ChuaSuDung")     # ChuaSuDung/DaSuDung/HoanVe
    TrangThaiCheckin = Column(String(30), default="ChuaCheckin")
    MaDonDat = Column(String(30), ForeignKey("DON_DAT_VE.MaDonDat"), nullable=False)
    IDChuyenBay = Column(String(30), nullable=False)
    SoHieuMayBay = Column(String(20), nullable=False)
    ViTriGhe = Column(String(10), nullable=False)
    MaGiayTo = Column(String(30), ForeignKey("GIAY_TO.MaGiayTo"))
    # Khoá ngoại kép: (IDChuyenBay, SoHieuMayBay) -> CHUYEN_BAY(IDChuyenBay, SoHieu)
    #                 (SoHieuMayBay, ViTriGhe)   -> GHE_MAY_BAY(SoHieu, ViTriGhe)
    __table_args__ = (
        ForeignKeyConstraint(["IDChuyenBay", "SoHieuMayBay"],
                             ["CHUYEN_BAY.IDChuyenBay", "CHUYEN_BAY.SoHieu"]),
        ForeignKeyConstraint(["SoHieuMayBay", "ViTriGhe"],
                             ["GHE_MAY_BAY.SoHieu", "GHE_MAY_BAY.ViTriGhe"]),
    )


class GiuChoTam(Base):
    __tablename__ = "GIU_CHO_TAM"
    IDChuyenBay = Column(String(30), nullable=False)
    SoHieu = Column(String(20), nullable=False)
    ViTriGhe = Column(String(10), nullable=False)
    MaHK = Column(String(20), ForeignKey("HANH_KHACH.MaHK"), nullable=False)
    Thoi_gian_giu_cho = Column(DateTime, nullable=False)
    __table_args__ = (
        PrimaryKeyConstraint("IDChuyenBay", "SoHieu", "ViTriGhe", "MaHK"),
        ForeignKeyConstraint(["IDChuyenBay", "SoHieu"],
                             ["CHUYEN_BAY.IDChuyenBay", "CHUYEN_BAY.SoHieu"]),
        ForeignKeyConstraint(["SoHieu", "ViTriGhe"],
                             ["GHE_MAY_BAY.SoHieu", "GHE_MAY_BAY.ViTriGhe"]),
    )


class ThanhToan(Base):
    __tablename__ = "THANH_TOAN"
    MaTT = Column(String(30), primary_key=True)
    So_Tien = Column(DECIMAL(15, 2), nullable=False)
    TrangThaiTT = Column(String(30), default="DangXuLy")  # ThanhCong/ThatBai/DangXuLy
    PhuongThucTT = Column(String(50))                     # TheTinDung/ChuyenKhoan/ViDienTu/TienMat
    ThoiGianTT = Column(DateTime, server_default=func.now())
    MaDonDat = Column(String(30), ForeignKey("DON_DAT_VE.MaDonDat"), nullable=False)


class HanhLy(Base):
    __tablename__ = "HANH_LY"
    MaHanhLy = Column(String(30), primary_key=True)
    PhiHanhLy = Column(DECIMAL(12, 2))
    TrongLuong = Column(DECIMAL(8, 2))
    TrangThaiKiemSoat = Column(String(30))
    MaVe = Column(String(30), ForeignKey("VE_MAY_BAY.MaVe"), nullable=False)
