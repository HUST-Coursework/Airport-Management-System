from pydantic import BaseModel, ConfigDict, Field
from typing import List, Optional
from datetime import datetime, date


# ----- Bước 1: Danh sách sân bay -----
class SanBayBase(BaseModel):
    Ma_SB: str
    Ten_SB: str
    Thanh_pho: str

    model_config = ConfigDict(from_attributes=True)


# ----- Bước 2: Kết quả tìm chuyến bay -----
class FlightSearchResult(BaseModel):
    ID_Chuyen_Bay: str
    So_hieu_chuyen_bay: str
    Gio_di: datetime
    Gio_den: datetime
    Thoi_gian_bay_phut: int          # tổng thời gian bay (phút)
    Ten_hang: str
    Ma_hang: str
    Model: str                       # dòng máy bay
    Ma_SB_di: str
    Ma_SB_den: str
    Gia_ve: float                    # giá 1 vé theo hạng ghế đã chọn
    Hanh_ly_xach_tay: str            # quy định hành lý miễn phí
    Hanh_ly_ky_gui: str

    model_config = ConfigDict(from_attributes=True)


# ----- Chọn hạng ghế của 1 chuyến (giống thẻ giá VNA) -----
class FareOption(BaseModel):
    Hang_ghe: str
    Gia_ve: float
    So_ghe_con_lai: int
    Hanh_ly_xach_tay: str
    Hanh_ly_ky_gui: str


class FlightFares(BaseModel):
    ID_Chuyen_Bay: str
    So_hieu_chuyen_bay: str
    Gio_di: datetime
    Gio_den: datetime
    Thoi_gian_bay_phut: int
    Ten_hang: str
    Ma_hang: str
    Model: str
    Ma_SB_di: str
    Ma_SB_den: str
    Fares: List[FareOption]


# =====================================================================
# TÀI KHOẢN KHÁCH HÀNG (đăng nhập, giỏ vé, quản lý vé)
# =====================================================================
class CustomerRegister(BaseModel):
    Email: str = Field(min_length=3, max_length=120)
    Mat_khau: str = Field(min_length=6, max_length=128)
    Ho_ten: str = Field(min_length=1, max_length=100)
    So_dien_thoai: Optional[str] = None


class CustomerLogin(BaseModel):
    Email: str = Field(min_length=3)
    Mat_khau: str = Field(min_length=1)


class CustomerOut(BaseModel):
    ID_Khach_Hang: str
    Email: str
    Ho_ten: str
    So_dien_thoai: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CustomerAuthResponse(BaseModel):
    token: str
    Khach_hang: CustomerOut


# ----- "Vé của tôi": một vé trong lịch sử đặt của khách -----
class MyTicket(BaseModel):
    Ma_ve: str
    Ho_ten: str                       # tên hành khách trên vé
    So_hieu_chuyen_bay: Optional[str] = None
    Ma_SB_di: str
    Ma_SB_den: str
    Gio_di: datetime
    Gio_den: datetime
    Ten_hang: Optional[str] = None
    Hang_ghe: str
    Gia_ve: float
    Ngay_dat: datetime
    Trang_thai: str

    model_config = ConfigDict(from_attributes=True)


# ----- Sơ đồ ghế (chọn chỗ ngồi) -----
class SeatInfo(BaseModel):
    ViTriGhe: str
    Hang_ghe: str          # tên hiển thị (Phổ thông / Thương gia / Hạng nhất)
    Hang: int              # số hàng ghế, vd 10
    Cot: str               # chữ cột, vd 'A'
    Gia_ve: float          # giá vé theo hạng của ghế này trên chuyến
    Con_trong: bool        # còn trống (chưa bán & chưa bị giữ chỗ)


class SeatMap(BaseModel):
    ID_Chuyen_Bay: str
    So_hieu_may_bay: str
    So_hieu_chuyen_bay: Optional[str] = None
    Cols: List[str]        # thứ tự cột, vd ['A','B','C','D','E','F']
    Seats: List[SeatInfo]


# ----- Bước 3 & 4: Đặt vé -----
class PassengerInfo(BaseModel):
    Ho_ten: str = Field(min_length=1)
    So_giay_to: str = Field(min_length=1)
    Ngay_sinh: date
    Quoc_tich: str
    So_dien_thoai: str
    Ghe_di: Optional[str] = None    # ghế chọn cho chiều đi (None = tự gán)
    Ghe_ve: Optional[str] = None    # ghế chọn cho chiều về (None = tự gán)


class BookingRequest(BaseModel):
    ID_Chuyen_Bay_di: str
    ID_Chuyen_Bay_ve: Optional[str] = None   # khứ hồi thì có, một chiều thì None
    # Hạng ghế CHỈ là mặc định khi hành khách không tự chọn ghế (tự gán).
    # Hạng thực của mỗi vé được suy ra từ ghế (GHE_MAY_BAY.HangGhe).
    Hang_ghe: Optional[str] = None
    Hanh_khach: List[PassengerInfo] = Field(min_length=1)


class TicketInfo(BaseModel):
    Ma_ve: str                       # mã đặt chỗ PNR
    Ho_ten: str
    ID_Hanh_Khach: str
    So_hieu_chuyen_bay: str
    Chieu: str                       # "Chiều đi" / "Chiều về"
    Gia_ve: float

    model_config = ConfigDict(from_attributes=True)


class BookingResponse(BaseModel):
    Trang_thai: str
    Tong_tien: float
    Ve: List[TicketInfo]


# =====================================================================
# PHÂN HỆ QUẢN TRỊ (Admin / Airline App)
# Lưu ý: tên cột trong đặc tả Manager_info.md (Ma_MB, Suc_chua_Economy/
# Business, Ma_Hang_HK) là tên ý niệm. Schema MySQL thực tế dùng:
#   MAY_BAY(So_hieu PK, Model, Suc_chua, Trang_thai_may_bay, Ma_hang FK,
#           Ngay_bao_tri, Dung_tich_nhien_lieu)
# nên các schema dưới đây bám theo cột thật.
# =====================================================================

# ----- Đăng nhập Quản trị viên -----
class LoginRequest(BaseModel):
    Ten_dang_nhap: str = Field(min_length=1)
    Mat_khau: str = Field(min_length=1)


class LoginResponse(BaseModel):
    token: str
    Ten_dang_nhap: str
    Ho_ten: Optional[str] = None
    Vai_tro: Optional[str] = None


# ----- Hãng hàng không (đổ vào dropdown) -----
class AirlineOut(BaseModel):
    Ma_hang: str
    Ten_hang: str

    model_config = ConfigDict(from_attributes=True)


# ----- Quản lý Máy bay -----
class AircraftOut(BaseModel):
    So_hieu: str
    Model: str
    Suc_chua: int
    Trang_thai_may_bay: Optional[str] = None
    Ngay_bao_tri: Optional[date] = None
    Dung_tich_nhien_lieu: Optional[float] = None
    Ma_hang: str
    Ten_hang: Optional[str] = None
    So_chuyen_bay: int = 0   # số chuyến đang gán → biết có được phép xoá không

    model_config = ConfigDict(from_attributes=True)


class AircraftCreate(BaseModel):
    So_hieu: str = Field(min_length=1, max_length=20)
    Model: str = Field(min_length=1)
    Suc_chua: int = Field(gt=0)
    Ma_hang: str
    Trang_thai_may_bay: str = "Sẵn sàng"
    Ngay_bao_tri: Optional[date] = None
    Dung_tich_nhien_lieu: Optional[float] = Field(default=None, gt=0)


class AircraftUpdate(BaseModel):
    Model: Optional[str] = Field(default=None, min_length=1)
    Suc_chua: Optional[int] = Field(default=None, gt=0)
    Ma_hang: Optional[str] = None
    Trang_thai_may_bay: Optional[str] = None
    Ngay_bao_tri: Optional[date] = None
    Dung_tich_nhien_lieu: Optional[float] = Field(default=None, gt=0)


# ----- Bao bọc phân trang -----
class PaginatedAircraft(BaseModel):
    items: List[AircraftOut]
    total: int          # tổng số bản ghi (khớp bộ lọc)
    page: int           # trang hiện tại (1-based)
    limit: int          # số bản ghi mỗi trang
    pages: int          # tổng số trang


# ----- Lên lịch Chuyến bay -----
class FlightAdminOut(BaseModel):
    ID_Chuyen_Bay: str
    So_hieu_chuyen_bay: Optional[str] = None
    Gio_di: datetime
    Gio_den: datetime
    Trang_thai: Optional[str] = None
    So_hieu_may_bay: str
    Model: Optional[str] = None
    Ten_hang: Optional[str] = None
    Ma_SB_di: str
    Ma_SB_den: str
    So_ve_da_ban: int = 0

    model_config = ConfigDict(from_attributes=True)


class PaginatedFlights(BaseModel):
    items: List[FlightAdminOut]
    total: int
    page: int
    limit: int
    pages: int


class FlightCreate(BaseModel):
    So_hieu_chuyen_bay: str = Field(min_length=1)
    So_hieu_may_bay: str
    Ma_SB_di: str
    Ma_SB_den: str
    Gio_di: datetime
    Gio_den: datetime
    Trang_thai: str = "Scheduled"


class FlightUpdate(BaseModel):
    So_hieu_chuyen_bay: Optional[str] = Field(default=None, min_length=1)
    So_hieu_may_bay: Optional[str] = None
    Ma_SB_di: Optional[str] = None
    Ma_SB_den: Optional[str] = None
    Gio_di: Optional[datetime] = None
    Gio_den: Optional[datetime] = None


class FlightStatusUpdate(BaseModel):
    Trang_thai: str = Field(min_length=1)


# ----- Passenger Manifest -----
class ManifestPassenger(BaseModel):
    Ma_ve: str
    Ho_ten: str
    So_giay_to: str
    Ngay_sinh: Optional[date] = None
    Quoc_tich: Optional[str] = None
    So_dien_thoai: Optional[str] = None
    Hang_ghe: str
    Gia_ve: float
    Trang_thai: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ManifestOut(BaseModel):
    ID_Chuyen_Bay: str
    So_hieu_chuyen_bay: Optional[str] = None
    Tuyen: str
    Gio_di: datetime
    Gio_den: datetime
    So_khach: int
    Hanh_khach: List[ManifestPassenger]
