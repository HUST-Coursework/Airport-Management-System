from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Date, DECIMAL
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime

class HangHK(Base):
    __tablename__ = "Hang_HK"
    Ma_hang = Column(String(20), primary_key=True, index=True)
    Ten_hang = Column(String(100), nullable=False, unique=True)
    
    may_bays = relationship("MayBay", back_populates="hang_hk")

class SanBay(Base):
    __tablename__ = "San_Bay"
    Ma_SB = Column(String(20), primary_key=True, index=True)
    Ten_SB = Column(String(100), nullable=False)
    Quoc_gia = Column(String(50), nullable=False)
    Thanh_pho = Column(String(50), nullable=False)
    Kinh_do = Column(DECIMAL(9, 5))
    Vi_do = Column(DECIMAL(9, 5))

class MayBay(Base):
    __tablename__ = "May_Bay"
    So_hieu = Column(String(20), primary_key=True, index=True)
    Model = Column(String(50), nullable=False)
    Suc_chua = Column(Integer, nullable=False)
    Ngay_bao_tri = Column(Date)
    Trang_thai_may_bay = Column(String(50), default="Sẵn sàng")
    Dung_tich_nhien_lieu = Column(Float)
    Ma_hang = Column(String(20), ForeignKey("Hang_HK.Ma_hang"), nullable=False)
    
    hang_hk = relationship("HangHK", back_populates="may_bays")
    chuyen_bays = relationship("ChuyenBay", back_populates="may_bay")

class ChuyenBay(Base):
    __tablename__ = "CHUYEN_BAY"
    ID_Chuyen_Bay = Column(Integer, primary_key=True, index=True, autoincrement=True)
    So_hieu_chuyen_bay = Column(String(20), index=True)
    Gio_di = Column(DateTime, nullable=False)
    Gio_den = Column(DateTime, nullable=False)
    Trang_thai = Column(String(50))
    So_hieu_may_bay = Column(String(20), ForeignKey("May_Bay.So_hieu"), nullable=False)
    Ma_SB_di = Column(String(20), ForeignKey("San_Bay.Ma_SB"), nullable=False)
    Ma_SB_den = Column(String(20), ForeignKey("San_Bay.Ma_SB"), nullable=False)
    
    may_bay = relationship("MayBay", back_populates="chuyen_bays")
    sb_di = relationship("SanBay", foreign_keys=[Ma_SB_di])
    sb_den = relationship("SanBay", foreign_keys=[Ma_SB_den])
    ve_may_bays = relationship("VeMayBay", back_populates="chuyen_bay")

class HanhKhach(Base):
    __tablename__ = "HANH_KHACH"
    ID_Hanh_Khach = Column(Integer, primary_key=True, index=True, autoincrement=True)
    Ho_ten = Column(String(100), nullable=False)
    So_giay_to = Column(String(50), nullable=False, unique=True)
    Ngay_sinh = Column(Date)
    Quoc_tich = Column(String(50))
    So_dien_thoai = Column(String(20))
    
    ves = relationship("VeMayBay", back_populates="hanh_khach")

class QuanTriVien(Base):
    __tablename__ = "QUAN_TRI_VIEN"
    Ten_dang_nhap = Column(String(50), primary_key=True, index=True)
    Mat_khau_hash = Column(String(255), nullable=False)
    Ho_ten = Column(String(100))
    Vai_tro = Column(String(50), default="Quản trị viên")
    Ngay_tao = Column(DateTime, default=datetime.utcnow)

class KhachHang(Base):
    """Tài khoản khách hàng (đăng nhập để đặt vé & quản lý vé của mình)."""
    __tablename__ = "KHACH_HANG"
    ID_Khach_Hang = Column(Integer, primary_key=True, index=True, autoincrement=True)
    Email = Column(String(120), nullable=False, unique=True, index=True)
    Mat_khau_hash = Column(String(255), nullable=False)
    Ho_ten = Column(String(100), nullable=False)
    So_dien_thoai = Column(String(20))
    Ngay_tao = Column(DateTime, default=datetime.utcnow)

    ves = relationship("VeMayBay", back_populates="khach_hang")

class VeMayBay(Base):
    __tablename__ = "VE_MAY_BAY"
    Ma_ve = Column(String(20), primary_key=True, index=True)
    ID_Hanh_Khach = Column(Integer, ForeignKey("HANH_KHACH.ID_Hanh_Khach"), nullable=False)
    ID_Chuyen_Bay = Column(Integer, ForeignKey("CHUYEN_BAY.ID_Chuyen_Bay"), nullable=False)
    ID_Khach_Hang = Column(Integer, ForeignKey("KHACH_HANG.ID_Khach_Hang"), nullable=True)
    Gia_ve = Column(DECIMAL(10, 2), nullable=False)
    Hang_ghe = Column(String(50), nullable=False)
    Ngay_dat = Column(DateTime, default=datetime.utcnow)
    Trang_thai = Column(String(50), default="Đã thanh toán")

    hanh_khach = relationship("HanhKhach", back_populates="ves")
    chuyen_bay = relationship("ChuyenBay", back_populates="ve_may_bays")
    khach_hang = relationship("KhachHang", back_populates="ves")
