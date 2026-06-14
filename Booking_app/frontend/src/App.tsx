import { useState, useEffect, useMemo, useRef } from 'react';
import axios from 'axios';
import './App.css';
import {
  PlaneTakeoff, PlaneLanding, Plane, Users, Calendar, CheckCircle, Check,
  ArrowRight, ArrowLeftRight, Luggage, ChevronDown, ChevronUp, Info,
  SearchX, ShieldCheck, CreditCard, UserRound, ChevronLeft, ChevronRight,
  ShoppingCart, X, Clock
} from 'lucide-react';
import { format, addDays, parseISO } from 'date-fns';

const API_BASE = 'http://localhost:8000/api';

// ===== Types (khớp với schemas.py của backend) =====
interface Airport {
  Ma_SB: string;
  Ten_SB: string;
  Thanh_pho: string;
}

interface Flight {
  ID_Chuyen_Bay: number;
  So_hieu_chuyen_bay: string;
  Gio_di: string;
  Gio_den: string;
  Thoi_gian_bay_phut: number;
  Ten_hang: string;
  Ma_hang: string;
  Model: string;
  Ma_SB_di: string;
  Ma_SB_den: string;
  Gia_ve: number;
  Hanh_ly_xach_tay: string;
  Hanh_ly_ky_gui: string;
}

interface PassengerForm {
  Ho_ten: string;
  So_giay_to: string;
  Ngay_sinh: string;
  Quoc_tich: string;
  So_dien_thoai: string;
}

interface Ticket {
  Ma_ve: string;
  Ho_ten: string;
  ID_Hanh_Khach: number;
  So_hieu_chuyen_bay: string;
  Chieu: string;
  Gia_ve: number;
}

interface BookingResult {
  Trang_thai: string;
  Tong_tien: number;
  Ve: Ticket[];
}

// Hạng ghế & giá theo chuyến (khớp endpoint /flights/{id}/fares)
interface Fare {
  Hang_ghe: string;
  Gia_ve: number;
  So_ghe_con_lai: number;
  Hanh_ly_xach_tay: string;
  Hanh_ly_ky_gui: string;
}
interface FlightFares {
  ID_Chuyen_Bay: number;
  So_hieu_chuyen_bay: string;
  Gio_di: string;
  Gio_den: string;
  Thoi_gian_bay_phut: number;
  Ten_hang: string;
  Ma_hang: string;
  Model: string;
  Ma_SB_di: string;
  Ma_SB_den: string;
  Fares: Fare[];
}

// Cấu hình hiển thị 3 hạng ghế (khớp SEAT_CLASSES & hệ số giá ở backend).
const SEAT_CLASSES = [
  { key: 'Phổ thông',          label: 'PHỔ THÔNG',          heSo: 1.0,  theme: 'pho-thong' },
  { key: 'Phổ thông đặc biệt', label: 'PHỔ THÔNG ĐẶC BIỆT', heSo: 1.68, theme: 'dac-biet' },
  { key: 'Thương gia',         label: 'THƯƠNG GIA',         heSo: 2.0,  theme: 'thuong-gia' },
];
const LOW_SEAT_THRESHOLD = 9;   // hiện badge "X ghế còn lại" khi còn ít

// Giá vé một chuyến theo hạng ghế (cùng công thức calc_price ở backend).
const priceFor = (flight: Flight, hangGhe: string) => {
  const cfg = SEAT_CLASSES.find(c => c.key === hangGhe);
  const base = 590_000 + flight.Thoi_gian_bay_phut * 8_000;
  return Math.round(base * (cfg?.heSo ?? 1) / 1000) * 1000;
};

type SortKey = 'departure' | 'arrival' | 'duration';

// Một hàng trong bảng lịch bay (gom các chuyến cùng số hiệu + cùng giờ đi/đến).
interface ScheduleRow {
  key: string;
  So_hieu_chuyen_bay: string;
  Ma_hang: string;
  Ten_hang: string;
  Model: string;
  Ma_SB_di: string;
  Ma_SB_den: string;
  depTime: string;          // HH:mm
  arrTime: string;          // HH:mm
  duration: number;         // phút
  Gia_ve: number;
  byDate: Record<string, Flight>;   // 'yyyy-MM-dd' -> chuyến bay cụ thể của ngày đó
}

const VN_DOW = ['CN', 'Th2', 'Th3', 'Th4', 'Th5', 'Th6', 'Th7'];

// Tuần hiển thị bắt đầu trước ngày chọn 3 ngày (để ngày chọn nằm giữa lưới 7 ngày).
const weekStartFor = (dateStr: string) =>
  format(addDays(parseISO(dateStr), -3), 'yyyy-MM-dd');

const STEPS = ['Tìm chuyến bay', 'Chọn chuyến', 'Thông tin', 'Thanh toán'];

const emptyPassenger = (): PassengerForm => ({
  Ho_ten: '', So_giay_to: '', Ngay_sinh: '', Quoc_tich: 'Việt Nam', So_dien_thoai: ''
});

const formatMoney = (amount: number) =>
  new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);

const formatDuration = (minutes: number) =>
  `${Math.floor(minutes / 60)}g ${String(minutes % 60).padStart(2, '0')}p`;

// Bỏ dấu tiếng Việt + lowercase để so khớp không phân biệt dấu/hoa thường
const normalize = (s: string) =>
  s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

// Màu badge hãng bay sinh ổn định từ mã hãng
const airlineColor = (code: string) => {
  let h = 0;
  for (const c of code) h = (h * 31 + c.charCodeAt(0)) % 360;
  return `linear-gradient(135deg, hsl(${h}, 65%, 36%), hsl(${(h + 45) % 360}, 62%, 50%))`;
};

// ===== Ô chọn sân bay thông minh: gõ tên thành phố / tên sân bay / mã IATA =====
function AirportSelect({ label, icon, airports, value, exclude, placeholder, onChange }: {
  label: string;
  icon: React.ReactNode;
  airports: Airport[];
  value: string;
  exclude?: string;
  placeholder: string;
  onChange: (code: string) => void;
}) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const wrapRef = useRef<HTMLDivElement>(null);

  const selected = airports.find(a => a.Ma_SB === value) ?? null;

  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, []);

  // Xếp hạng kết quả: mã IATA khớp chính xác > bắt đầu bằng > thành phố > tên sân bay
  const results = useMemo(() => {
    const list = airports.filter(a => a.Ma_SB !== exclude);
    const q = normalize(query.trim());
    if (!q) return list.slice(0, 60);
    return list
      .map(a => {
        const code = normalize(a.Ma_SB);
        const city = normalize(a.Thanh_pho);
        const name = normalize(a.Ten_SB);
        let score = -1;
        if (code === q) score = 100;
        else if (code.startsWith(q)) score = 90;
        else if (city.startsWith(q)) score = 80;
        else if (name.startsWith(q)) score = 70;
        else if (city.includes(q)) score = 60;
        else if (name.includes(q)) score = 50;
        return { a, score };
      })
      .filter(x => x.score >= 0)
      .sort((x, y) => y.score - x.score || x.a.Thanh_pho.localeCompare(y.a.Thanh_pho))
      .map(x => x.a)
      .slice(0, 8);
  }, [airports, query, exclude]);

  const choose = (a: Airport) => {
    onChange(a.Ma_SB);
    setQuery('');
    setOpen(false);
  };

  return (
    <div className="col form-group airport-select" ref={wrapRef}>
      <label>{icon} {label}</label>
      <input
        className="form-control"
        placeholder={placeholder}
        value={open ? query : selected ? `${selected.Thanh_pho} (${selected.Ma_SB})` : ''}
        onFocus={() => { setOpen(true); setQuery(''); setHighlight(0); }}
        onChange={e => { setQuery(e.target.value); setHighlight(0); }}
        onKeyDown={e => {
          if (!open) return;
          if (e.key === 'ArrowDown') {
            e.preventDefault();
            setHighlight(h => Math.min(h + 1, results.length - 1));
          } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            setHighlight(h => Math.max(h - 1, 0));
          } else if (e.key === 'Enter') {
            e.preventDefault();
            if (results[highlight]) choose(results[highlight]);
          } else if (e.key === 'Escape') {
            setOpen(false);
          }
        }}
      />
      {open && (
        <div className="as-dropdown">
          {results.length === 0
            ? <div className="as-empty">Không tìm thấy sân bay phù hợp với "{query}"</div>
            : results.map((a, i) => (
              <div
                key={a.Ma_SB}
                className={'as-item' + (i === highlight ? ' active' : '')}
                onMouseDown={e => { e.preventDefault(); choose(a); }}
                onMouseEnter={() => setHighlight(i)}
              >
                <span className="as-code">{a.Ma_SB}</span>
                <span className="as-city">{a.Thanh_pho}</span>
                <span className="as-name">{a.Ten_SB}</span>
              </div>
            ))}
        </div>
      )}
    </div>
  );
}

// ===== Thẻ chọn hạng ghế của một chuyến (giống thẻ giá VNA) =====
function FareModal({ flight, onClose, onPick }: {
  flight: Flight;
  onClose: () => void;
  onPick: (flight: Flight, hangGhe: string, giaVe: number) => void;
}) {
  const [data, setData] = useState<FlightFares | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    axios.get<FlightFares>(`${API_BASE}/flights/${flight.ID_Chuyen_Bay}/fares`)
      .then(r => setData(r.data))
      .catch(() => setError('Không tải được bảng giá hạng ghế. Hãy kiểm tra Backend.'));
  }, [flight.ID_Chuyen_Bay]);

  const cfgOf = (hang: string) => SEAT_CLASSES.find(c => c.key === hang);

  return (
    <div className="fare-overlay" onMouseDown={onClose}>
      <div className="fare-modal" onMouseDown={e => e.stopPropagation()}>
        <button className="fare-close" onClick={onClose} title="Đóng"><X size={20} /></button>
        <div className="fare-card">
          {/* Thông tin chuyến bay */}
          <div className="fare-flight">
            <div className="fare-flight-times">
              <div className="fare-tb">
                <div className="fare-time">{format(new Date(flight.Gio_di), 'HH:mm')}</div>
                <div className="fare-ap">{flight.Ma_SB_di}</div>
              </div>
              <div className="fare-mid">
                <span className="direct-pill">Bay thẳng</span>
                <div className="fare-track" />
              </div>
              <div className="fare-tb">
                <div className="fare-time">{format(new Date(flight.Gio_den), 'HH:mm')}</div>
                <div className="fare-ap">{flight.Ma_SB_den}</div>
              </div>
            </div>
            <div className="fare-flight-meta">
              <div><Clock size={15} /> Thời gian bay {formatDuration(flight.Thoi_gian_bay_phut)}</div>
              <div>
                <span className="airline-badge" style={{ background: airlineColor(flight.Ma_hang) }}>{flight.Ma_hang}</span>
                {flight.Ma_hang}{flight.So_hieu_chuyen_bay} · Khai thác bởi {flight.Ten_hang}
              </div>
              <div className="fare-model"><Plane size={14} /> {flight.Model} · {format(new Date(flight.Gio_di), 'EEEE dd/MM/yyyy')}</div>
            </div>
          </div>

          {/* Các hạng ghế */}
          <div className="fare-classes">
            {!data && !error && <div className="fare-loading"><span className="spinner" /> Đang tải giá...</div>}
            {error && <div className="error-message" style={{ margin: '1rem' }}>{error}</div>}
            {data && data.Fares.map(fare => {
              const con = fare.So_ghe_con_lai;
              const hetCho = con <= 0;
              return (
                <button
                  key={fare.Hang_ghe}
                  className={`fare-class ${cfgOf(fare.Hang_ghe)?.theme ?? ''}` + (hetCho ? ' het-cho' : '')}
                  disabled={hetCho}
                  onClick={() => onPick(flight, fare.Hang_ghe, fare.Gia_ve)}
                  title={`Hành lý: ${fare.Hanh_ly_xach_tay} + ${fare.Hanh_ly_ky_gui}`}
                >
                  {hetCho
                    ? <span className="fare-badge sold-out">Hết chỗ</span>
                    : con <= LOW_SEAT_THRESHOLD && <span className="fare-badge">{con} ghế còn lại</span>}
                  <div className="fare-class-name">{cfgOf(fare.Hang_ghe)?.label ?? fare.Hang_ghe}</div>
                  <div className="fare-tu">từ</div>
                  <div className="fare-price">{fare.Gia_ve.toLocaleString('vi-VN')}</div>
                  <div className="fare-vnd">VND</div>
                  <ChevronDown size={18} className="fare-chevron" />
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

function App() {
  const today = new Date().toISOString().split('T')[0];

  const [step, setStep] = useState(1);
  const [airports, setAirports] = useState<Airport[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);

  // ===== Bước 1: Tìm kiếm (KHÔNG còn chọn hạng ghế ở đây) =====
  const [search, setSearch] = useState({
    tripType: 'oneway' as 'oneway' | 'roundtrip',
    departure: '',
    arrival: '',
    departDate: '',
    returnDate: '',
    passengers: 1,
  });

  // ===== Bước 2: Lịch bay theo tuần =====
  const [outboundSchedule, setOutboundSchedule] = useState<Flight[]>([]);
  const [returnSchedule, setReturnSchedule] = useState<Flight[]>([]);
  const [outboundWeekStart, setOutboundWeekStart] = useState('');
  const [returnWeekStart, setReturnWeekStart] = useState('');
  const [leg, setLeg] = useState<'outbound' | 'return'>('outbound');
  const [selectedOutbound, setSelectedOutbound] = useState<Flight | null>(null);
  const [selectedReturn, setSelectedReturn] = useState<Flight | null>(null);
  const [expandedKey, setExpandedKey] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<SortKey>('departure');

  // Hạng ghế chọn ở thẻ giá (chung cho cả hành trình) + chuyến đang mở thẻ giá
  const [selectedClass, setSelectedClass] = useState('');
  const [fareFlight, setFareFlight] = useState<Flight | null>(null);

  // ===== Bước 3: Hành khách =====
  const [passengerForms, setPassengerForms] = useState<PassengerForm[]>([emptyPassenger()]);

  // ===== Bước 5: Kết quả đặt vé =====
  const [bookingResult, setBookingResult] = useState<BookingResult | null>(null);

  useEffect(() => {
    axios.get<Airport[]>(API_BASE + '/airports')
      .then(res => setAirports(res.data))
      .catch(() => setError('Không tải được danh sách sân bay. Hãy kiểm tra Backend (cổng 8000) và MySQL.'));
  }, []);

  const airportLabel = (code: string) => {
    const a = airports.find(x => x.Ma_SB === code);
    return a ? `${a.Thanh_pho} (${a.Ma_SB})` : code;
  };
  const airportCity = (code: string) => airports.find(x => x.Ma_SB === code)?.Thanh_pho ?? code;

  // Gọi API lấy lịch bay 7 ngày của một tuần (1 chiều).
  // Không truyền seat_class → backend trả giá "từ" (hạng Phổ thông).
  const fetchSchedule = (dep: string, arr: string, weekStart: string) =>
    axios.get<Flight[]>(API_BASE + '/flights/schedule', {
      params: { departure_airport: dep, arrival_airport: arr, week_start: weekStart },
    }).then(r => r.data);

  // Dữ liệu chiều đang xem; chiều về chỉ giữ chuyến khởi hành sau khi chuyến đi hạ cánh.
  const currentWeekStart = leg === 'outbound' ? outboundWeekStart : returnWeekStart;
  const currentSchedule = useMemo(() => {
    if (leg === 'outbound') return outboundSchedule;
    return returnSchedule.filter(f =>
      !selectedOutbound || new Date(f.Gio_di) > new Date(selectedOutbound.Gio_den));
  }, [leg, outboundSchedule, returnSchedule, selectedOutbound]);

  // 7 ngày của tuần đang xem ('yyyy-MM-dd')
  const weekDays = useMemo(() => {
    if (!currentWeekStart) return [];
    return Array.from({ length: 7 }, (_, i) => format(addDays(parseISO(currentWeekStart), i), 'yyyy-MM-dd'));
  }, [currentWeekStart]);

  // Gom chuyến thành các hàng lịch bay, rồi sắp xếp theo tiêu chí đang chọn
  const scheduleRows = useMemo<ScheduleRow[]>(() => {
    const map = new Map<string, ScheduleRow>();
    for (const f of currentSchedule) {
      const dep = format(new Date(f.Gio_di), 'HH:mm');
      const arr = format(new Date(f.Gio_den), 'HH:mm');
      const key = `${f.Ma_hang}${f.So_hieu_chuyen_bay}|${dep}|${arr}`;
      let row = map.get(key);
      if (!row) {
        row = {
          key, So_hieu_chuyen_bay: f.So_hieu_chuyen_bay, Ma_hang: f.Ma_hang,
          Ten_hang: f.Ten_hang, Model: f.Model, Ma_SB_di: f.Ma_SB_di, Ma_SB_den: f.Ma_SB_den,
          depTime: dep, arrTime: arr, duration: f.Thoi_gian_bay_phut, Gia_ve: f.Gia_ve, byDate: {},
        };
        map.set(key, row);
      }
      row.byDate[format(new Date(f.Gio_di), 'yyyy-MM-dd')] = f;
    }
    const toMin = (t: string) => { const [h, m] = t.split(':').map(Number); return h * 60 + m; };
    return [...map.values()].sort((a, b) => {
      if (sortBy === 'arrival') return toMin(a.arrTime) - toMin(b.arrTime);
      if (sortBy === 'duration') return a.duration - b.duration;
      return toMin(a.depTime) - toMin(b.depTime);
    });
  }, [currentSchedule, sortBy]);

  // Tự động lùi bước nếu xóa hết chuyến bay trong giỏ
  useEffect(() => {
    if (step > 2 && !selectedOutbound) {
      setStep(2);
    }
  }, [selectedOutbound, step]);

  // Cột ngày được tô sáng = ngày người dùng đã chọn ở Bước 1
  const highlightDate = leg === 'outbound' ? search.departDate : search.returnDate;
  const monthLabel = weekDays.length
    ? `Tháng ${format(parseISO(weekDays[3]), 'M')}/${format(parseISO(weekDays[3]), 'yyyy')}`
    : '';

  // ===== Bước 1 → 2: Tra cứu lịch bay =====
  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!search.departure || !search.arrival) {
      setError('Hãy chọn Điểm đi và Điểm đến từ danh sách gợi ý');
      return;
    }
    if (search.departure === search.arrival) {
      setError('Điểm đi và điểm đến không được trùng nhau');
      return;
    }
    if (search.tripType === 'roundtrip' && search.returnDate < search.departDate) {
      setError('Ngày về phải bằng hoặc sau Ngày đi');
      return;
    }
    setError('');
    setLoading(true);
    try {
      const owk = weekStartFor(search.departDate);
      const rwk = search.tripType === 'roundtrip' ? weekStartFor(search.returnDate) : '';
      const [out, ret] = await Promise.all([
        fetchSchedule(search.departure, search.arrival, owk),
        search.tripType === 'roundtrip'
          ? fetchSchedule(search.arrival, search.departure, rwk)
          : Promise.resolve([] as Flight[]),
      ]);
      setOutboundSchedule(out);
      setReturnSchedule(ret);
      setOutboundWeekStart(owk);
      setReturnWeekStart(rwk);
      setSelectedOutbound(null);
      setSelectedReturn(null);
      setSelectedClass('');
      setFareFlight(null);
      setLeg('outbound');
      setExpandedKey(null);
      setSortBy('departure');
      setStep(2);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Lỗi khi tra cứu lịch bay. Hãy kiểm tra kết nối Backend.');
    } finally {
      setLoading(false);
    }
  };

  // Chuyển tuần (trước/sau) cho chiều đang xem
  const shiftWeek = async (delta: number) => {
    if (!currentWeekStart) return;
    setLoading(true);
    setError('');
    try {
      const wk = format(addDays(parseISO(currentWeekStart), delta * 7), 'yyyy-MM-dd');
      if (leg === 'outbound') {
        setOutboundSchedule(await fetchSchedule(search.departure, search.arrival, wk));
        setOutboundWeekStart(wk);
      } else {
        setReturnSchedule(await fetchSchedule(search.arrival, search.departure, wk));
        setReturnWeekStart(wk);
      }
      setExpandedKey(null);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Lỗi khi đổi tuần.');
    } finally {
      setLoading(false);
    }
  };

  // ===== Bước 2 → 3: Chọn 1 chuyến + HẠNG GHẾ (từ thẻ giá) =====
  // Hạng ghế dùng chung cho cả hành trình; lưu luôn giá theo hạng vào chuyến,
  // và cập nhật lại giá chiều còn lại theo hạng vừa chọn.
  const selectFlight = (flight: Flight, hangGhe: string, giaVe: number) => {
    setError('');
    setSelectedClass(hangGhe);
    setFareFlight(null);
    if (leg === 'outbound') {
      setSelectedOutbound({ ...flight, Gia_ve: giaVe });
      setSelectedReturn(prev => prev ? { ...prev, Gia_ve: priceFor(prev, hangGhe) } : prev);
      if (search.tripType === 'roundtrip') {
        setLeg('return');
        setExpandedKey(null);
        return; // tiếp tục chọn chuyến về
      }
    } else {
      if (search.tripType === 'roundtrip' && !selectedOutbound) {
        setError('Hãy chọn chuyến đi trước'); return;
      }
      setSelectedReturn({ ...flight, Gia_ve: giaVe });
      setSelectedOutbound(prev => prev ? { ...prev, Gia_ve: priceFor(prev, hangGhe) } : prev);
    }
    setPassengerForms(prev =>
      Array.from({ length: search.passengers }, (_, i) => prev[i] ?? emptyPassenger()));
    setStep(3);
  };

  // ===== Bước 3 → 4 =====
  const handlePassengerSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const ids = passengerForms.map(p => p.So_giay_to.trim());
    if (new Set(ids).size !== ids.length) {
      setError('Hai hành khách không được trùng Số giấy tờ (CCCD/Passport)');
      return;
    }
    setError('');
    setStep(4);
  };

  // ===== Bước 4 → 5: Thanh toán (transaction phía backend) =====
  const handleBooking = async () => {
    if (!selectedOutbound) return;
    setLoading(true);
    setError('');
    try {
      const res = await axios.post<BookingResult>(API_BASE + '/book', {
        ID_Chuyen_Bay_di: selectedOutbound.ID_Chuyen_Bay,
        ID_Chuyen_Bay_ve: selectedReturn?.ID_Chuyen_Bay ?? null,
        Hang_ghe: selectedClass,
        Hanh_khach: passengerForms,
      });
      setBookingResult(res.data);
      setStep(5);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Đặt vé thất bại. Giao dịch đã được hoàn tác.');
    } finally {
      setLoading(false);
    }
  };

  const totalPrice =
    ((selectedOutbound?.Gia_ve ?? 0) + (selectedReturn?.Gia_ve ?? 0)) * search.passengers;

  // ===== Một hàng lịch bay: giờ đi/đến + hãng + lưới 7 ngày (mỗi ngày 1 ô) =====
  const renderScheduleRow = (row: ScheduleRow) => (
    <div key={row.key} className="sched-row-wrap">
      <div className="sched-row">
        <div className="sched-dep">
          <div className="sched-dur-note">Thời gian bay: {formatDuration(row.duration)}</div>
          <div className="sched-time">{row.depTime}</div>
          <div className="sched-airport">{row.Ma_SB_di}</div>
        </div>
        <div className="sched-mid">
          <div className="sched-track" />
          <span className="direct-pill">Bay thẳng</span>
        </div>
        <div className="sched-arr">
          <div className="sched-time">{row.arrTime}</div>
          <div className="sched-airport">{row.Ma_SB_den}</div>
        </div>
        <div className="sched-airline">
          <span className="airline-badge" style={{ background: airlineColor(row.Ma_hang) }}>{row.Ma_hang}</span>
          <div className="sched-airline-info">
            <div className="sched-flight-no">{row.Ma_hang}{row.So_hieu_chuyen_bay}</div>
            <div className="sched-airline-name">{row.Ten_hang}</div>
            <div className="sched-fare">từ {formatMoney(row.Gia_ve)}</div>
            <button className="link-btn" onClick={() => setExpandedKey(expandedKey === row.key ? null : row.key)}>
              {expandedKey === row.key
                ? <>Ẩn chi tiết <ChevronUp size={13} /></>
                : <>Xem chi tiết hành trình <ChevronDown size={13} /></>}
            </button>
          </div>
        </div>
        <div className="sched-days">
          {weekDays.map(d => {
            const f = row.byDate[d];
            return (
              <div key={d} className={'sched-day-cell' + (d === highlightDate ? ' hl' : '')}>
                {f
                  ? <button
                      className="day-plane"
                      title={`Chọn hạng ghế cho chuyến ${row.Ma_hang}${row.So_hieu_chuyen_bay} ngày ${format(parseISO(d), 'dd/MM')}`}
                      onClick={() => setFareFlight(f)}
                    ><Plane size={17} /></button>
                  : <span className="day-dash">–</span>}
              </div>
            );
          })}
        </div>
      </div>
      {expandedKey === row.key && (
        <div className="flight-detail">
          <div><Plane size={16} /> <strong>Dòng máy bay:</strong> {row.Model}</div>
          <div><Luggage size={16} /> <strong>Giá vé:</strong> từ {formatMoney(row.Gia_ve)} / khách (hạng Phổ thông)</div>
          <div><Calendar size={16} /> {airportLabel(row.Ma_SB_di)} → {airportLabel(row.Ma_SB_den)}</div>
        </div>
      )}
    </div>
  );

  return (
    <>
      <header className="hero">
        <button className="cart-btn" onClick={() => setCartOpen(true)} title="Xem giỏ hàng">
          <ShoppingCart size={22} />
          {((selectedOutbound ? 1 : 0) + (selectedReturn ? 1 : 0)) > 0 && (
            <span className="cart-badge">
              {(selectedOutbound ? 1 : 0) + (selectedReturn ? 1 : 0)}
            </span>
          )}
        </button>
        <h1><Plane size={30} /> VNAir Booking</h1>
        <p>Đặt vé máy bay nhanh chóng · Kết nối trực tiếp MySQL</p>
      </header>

      <div className="app-container">
        {step < 5 && (
          <div className="stepper">
            {STEPS.map((label, i) => {
              const n = i + 1;
              return (
                <div key={n} style={{ display: 'contents' }}>
                  {i > 0 && <div className={'step-connector' + (step > n - 1 ? ' filled' : '')} />}
                  <div className={'step ' + (step === n ? 'active' : step > n ? 'done' : '')}>
                    <span className="step-number">{step > n ? <Check size={15} /> : n}</span>
                    <span className="step-label">{label}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {error && <div className="error-message">{error}</div>}

        {/* ============ Giỏ hàng (Cart Drawer) ============ */}
        {cartOpen && (
          <div className="drawer-overlay" onMouseDown={() => setCartOpen(false)}>
            <div className="drawer" onMouseDown={e => e.stopPropagation()}>
              <div className="drawer-head">
                <h3><ShoppingCart size={22} /> Giỏ hàng chuyến bay</h3>
                <button style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-light)' }} onClick={() => setCartOpen(false)}>
                  <X size={24} />
                </button>
              </div>
              <div className="drawer-body">
                {!selectedOutbound && !selectedReturn ? (
                  <div className="empty-state">
                    <ShoppingCart size={48} style={{ opacity: 0.3, marginBottom: '1rem' }} />
                    <h3 style={{ margin: '0 0 0.5rem' }}>Giỏ hàng trống</h3>
                    <p>Bạn chưa chọn chuyến bay nào.</p>
                    <button className="btn btn-primary" style={{ marginTop: '1rem' }} onClick={() => setCartOpen(false)}>
                      Bắt đầu tìm kiếm
                    </button>
                  </div>
                ) : (
                  <>
                    {selectedOutbound && (
                      <div className="flight-card" style={{ flexDirection: 'column', borderRadius: '12px', padding: '1.2rem', gap: '0.8rem', border: '1.5px solid var(--primary-border)' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span className="direct-pill">Chiều đi</span>
                          <button style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--danger)', padding: 0 }} onClick={() => { setSelectedOutbound(null); if (leg === 'return') setLeg('outbound'); }} title="Xóa khỏi giỏ hàng">
                            <X size={18} />
                          </button>
                        </div>
                        <div style={{ fontWeight: 'bold', fontSize: '1.05rem' }}>
                          {airportCity(selectedOutbound.Ma_SB_di)} <ArrowRight size={14} style={{ margin: '0 0.3rem' }} /> {airportCity(selectedOutbound.Ma_SB_den)}
                        </div>
                        <div style={{ color: 'var(--text-light)', fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                          <Calendar size={14} /> {format(new Date(selectedOutbound.Gio_di), 'HH:mm - dd/MM/yyyy')}
                        </div>
                        <div style={{ color: 'var(--text-light)', fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                          <PlaneTakeoff size={14} /> {selectedOutbound.Ten_hang} ({selectedOutbound.So_hieu_chuyen_bay})
                        </div>
                        <div style={{ marginTop: '0.5rem', textAlign: 'right', fontWeight: '800', color: 'var(--primary)', fontSize: '1.1rem' }}>
                          {formatMoney(selectedOutbound.Gia_ve)}
                          <span style={{ fontSize: '0.8rem', color: 'var(--text-light)', fontWeight: 'normal' }}> / khách</span>
                        </div>
                      </div>
                    )}

                    {selectedReturn && (
                      <div className="flight-card" style={{ flexDirection: 'column', borderRadius: '12px', padding: '1.2rem', gap: '0.8rem', border: '1.5px solid var(--primary-border)' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span className="direct-pill" style={{ background: 'var(--primary-soft)', color: 'var(--primary-dark)' }}>Chiều về</span>
                          <button style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--danger)', padding: 0 }} onClick={() => setSelectedReturn(null)} title="Xóa khỏi giỏ hàng">
                            <X size={18} />
                          </button>
                        </div>
                        <div style={{ fontWeight: 'bold', fontSize: '1.05rem' }}>
                          {airportCity(selectedReturn.Ma_SB_di)} <ArrowRight size={14} style={{ margin: '0 0.3rem' }} /> {airportCity(selectedReturn.Ma_SB_den)}
                        </div>
                        <div style={{ color: 'var(--text-light)', fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                          <Calendar size={14} /> {format(new Date(selectedReturn.Gio_di), 'HH:mm - dd/MM/yyyy')}
                        </div>
                        <div style={{ color: 'var(--text-light)', fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                          <PlaneTakeoff size={14} /> {selectedReturn.Ten_hang} ({selectedReturn.So_hieu_chuyen_bay})
                        </div>
                        <div style={{ marginTop: '0.5rem', textAlign: 'right', fontWeight: '800', color: 'var(--primary)', fontSize: '1.1rem' }}>
                          {formatMoney(selectedReturn.Gia_ve)}
                          <span style={{ fontSize: '0.8rem', color: 'var(--text-light)', fontWeight: 'normal' }}> / khách</span>
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
              
              {(selectedOutbound || selectedReturn) && (
                <div className="drawer-footer">
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem', fontSize: '0.95rem' }}>
                    <span style={{ color: 'var(--text-light)' }}>Hành khách:</span>
                    <strong>{search.passengers} người</strong>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '1.2rem', fontSize: '0.95rem' }}>
                    <span style={{ color: 'var(--text-light)' }}>Hạng ghế:</span>
                    <strong>{selectedClass || '—'}</strong>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
                    <span style={{ fontWeight: '600', fontSize: '1.1rem' }}>Tổng tạm tính:</span>
                    <span style={{ fontWeight: '800', color: 'var(--primary)', fontSize: '1.4rem' }}>
                      {formatMoney(totalPrice)}
                    </span>
                  </div>
                  <button 
                    className="btn btn-primary" 
                    style={{ width: '100%', padding: '1rem' }} 
                    onClick={() => { 
                      setCartOpen(false); 
                      if (step < 3) setStep(3); 
                    }}
                  >
                    Tiếp tục thủ tục <ArrowRight size={18} />
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ============ Thẻ chọn hạng ghế (mở khi bấm 1 ngày) ============ */}
        {fareFlight && (
          <FareModal flight={fareFlight} onClose={() => setFareFlight(null)} onPick={selectFlight} />
        )}

        {/* ============ Bước 1: Tìm kiếm ============ */}
        {step === 1 && (
          <div className="card">
            <h2>Tìm kiếm chuyến bay</h2>
            <div className="trip-type">
              <label className={search.tripType === 'oneway' ? 'chip selected' : 'chip'}>
                <input
                  type="radio" name="tripType" value="oneway"
                  checked={search.tripType === 'oneway'}
                  onChange={() => setSearch({ ...search, tripType: 'oneway', returnDate: '' })}
                />
                <ArrowRight size={16} /> Một chiều
              </label>
              <label className={search.tripType === 'roundtrip' ? 'chip selected' : 'chip'}>
                <input
                  type="radio" name="tripType" value="roundtrip"
                  checked={search.tripType === 'roundtrip'}
                  onChange={() => setSearch({ ...search, tripType: 'roundtrip' })}
                />
                <ArrowLeftRight size={16} /> Khứ hồi
              </label>
            </div>

            <form onSubmit={handleSearch}>
              <div className="row">
                <AirportSelect
                  label="Điểm đi"
                  icon={<PlaneTakeoff size={16} />}
                  airports={airports}
                  value={search.departure}
                  exclude={search.arrival}
                  placeholder="Gõ thành phố, tên sân bay hoặc mã (VD: SEA)"
                  onChange={code => setSearch({ ...search, departure: code })}
                />
                <div className="swap-col">
                  <button
                    type="button" className="swap-btn" title="Đảo chiều đi / đến"
                    onClick={() => setSearch({ ...search, departure: search.arrival, arrival: search.departure })}
                  >
                    <ArrowLeftRight size={18} />
                  </button>
                </div>
                <AirportSelect
                  label="Điểm đến"
                  icon={<PlaneLanding size={16} />}
                  airports={airports}
                  value={search.arrival}
                  exclude={search.departure}
                  placeholder="Gõ thành phố, tên sân bay hoặc mã (VD: ANC)"
                  onChange={code => setSearch({ ...search, arrival: code })}
                />
              </div>

              <div className="row">
                <div className="col form-group">
                  <label><Calendar size={16} /> Ngày đi</label>
                  <input
                    type="date" className="form-control" required
                    value={search.departDate}
                    onChange={e => setSearch({
                      ...search,
                      departDate: e.target.value,
                      returnDate: search.returnDate && search.returnDate < e.target.value
                        ? e.target.value : search.returnDate,
                    })}
                  />
                </div>
                {search.tripType === 'roundtrip' && (
                  <div className="col form-group">
                    <label><Calendar size={16} /> Ngày về</label>
                    <input
                      type="date" className="form-control" required
                      min={search.departDate || undefined}
                      value={search.returnDate}
                      onChange={e => setSearch({ ...search, returnDate: e.target.value })}
                    />
                  </div>
                )}
                <div className="col form-group">
                  <label><Users size={16} /> Hành khách</label>
                  <input
                    type="number" className="form-control" min="1" max="9" required
                    value={search.passengers}
                    onChange={e => setSearch({ ...search, passengers: Math.max(1, parseInt(e.target.value) || 1) })}
                  />
                </div>
              </div>

              <p className="hint">
                <Info size={15} /> Chọn <strong>hạng ghế</strong> (Phổ thông / Đặc biệt / Thương gia) sau khi chọn chuyến.
                {' '}Dữ liệu mẫu có chuyến ngày <strong>01/01/2015</strong> và trong <strong>14 ngày tới</strong>. Thử tuyến ANC → SEA.
              </p>

              <button type="submit" className="btn btn-primary" disabled={loading}>
                {loading ? <><span className="spinner" /> Đang tìm...</> : 'Tìm chuyến bay'}
              </button>
            </form>
          </div>
        )}

        {/* ============ Bước 2: Tra cứu lịch bay (timetable theo tuần) ============ */}
        {step === 2 && (
          <div className="schedule-view card">
            <div className="results-header">
              <button
                className="btn btn-secondary"
                onClick={() => {
                  if (leg === 'return') { setLeg('outbound'); setExpandedKey(null); }
                  else setStep(1);
                }}
              >
                {leg === 'return' ? '← Chọn lại chuyến đi' : '← Đổi tìm kiếm'}
              </button>
              <h2 className="leg-title">Tra cứu lịch bay</h2>
            </div>

            {/* Chặng bay */}
            <div className="leg-chips">
              <span className="leg-chips-label">Chặng bay</span>
              {search.tripType === 'roundtrip' ? (
                <>
                  <button
                    className={leg === 'outbound' ? 'route-chip active' : 'route-chip'}
                    onClick={() => { setLeg('outbound'); setExpandedKey(null); }}
                  >
                    {airportCity(search.departure)} <ArrowRight size={14} /> {airportCity(search.arrival)}
                  </button>
                  <button
                    className={leg === 'return' ? 'route-chip active' : 'route-chip'}
                    onClick={() => { setLeg('return'); setExpandedKey(null); }}
                  >
                    {airportCity(search.arrival)} <ArrowRight size={14} /> {airportCity(search.departure)}
                  </button>
                </>
              ) : (
                <span className="route-chip active">
                  {airportCity(search.departure)} <ArrowRight size={14} /> {airportCity(search.arrival)}
                </span>
              )}
            </div>

            {selectedOutbound && leg === 'return' && (
              <div className="success-message">
                Đã chọn chuyến đi: {selectedOutbound.Ten_hang} {selectedOutbound.Ma_hang}{selectedOutbound.So_hieu_chuyen_bay}
                {' '}({format(new Date(selectedOutbound.Gio_di), 'HH:mm dd/MM')}) — {formatMoney(selectedOutbound.Gia_ve)}.
                {' '}Hãy chọn ngày bay cho chuyến về.
              </div>
            )}

            {/* Sắp xếp + chuyển tuần */}
            <div className="schedule-toolbar">
              <div className="sort-tabs">
                <span className="sort-label">Sắp xếp theo</span>
                <button className={sortBy === 'departure' ? 'sort-tab active' : 'sort-tab'} onClick={() => setSortBy('departure')}>Thời gian khởi hành</button>
                <button className={sortBy === 'arrival' ? 'sort-tab active' : 'sort-tab'} onClick={() => setSortBy('arrival')}>Thời gian đến</button>
                <button className={sortBy === 'duration' ? 'sort-tab active' : 'sort-tab'} onClick={() => setSortBy('duration')}>Thời gian bay</button>
              </div>
              <div className="week-nav">
                <button className="week-btn" onClick={() => shiftWeek(-1)} disabled={loading}><ChevronLeft size={16} /> Tuần trước</button>
                <button className="week-btn" onClick={() => shiftWeek(1)} disabled={loading}>Tuần sau <ChevronRight size={16} /></button>
              </div>
            </div>

            {/* Bảng lịch bay */}
            <div className="schedule-table">
              <div className="sched-head">
                <div className="sched-head-cell">Thời gian khởi hành</div>
                <div className="sched-head-cell" />
                <div className="sched-head-cell">Thời gian đến</div>
                <div className="sched-head-cell">Hãng hàng không</div>
                <div className="sched-head-days">
                  <div className="sched-month">{monthLabel}</div>
                  <div className="sched-day-headers">
                    {weekDays.map(d => {
                      const dt = parseISO(d);
                      return (
                        <div key={d} className={'sched-day-head' + (d === highlightDate ? ' hl' : '')}>
                          <span className="dnum">{format(dt, 'd')}</span>
                          <span className="ddow">{VN_DOW[dt.getDay()]}</span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>

              {loading ? (
                <div className="sched-empty"><span className="spinner" /> Đang tải lịch bay...</div>
              ) : scheduleRows.length === 0 ? (
                <div className="sched-empty">
                  <SearchX size={34} />
                  <span>Không có chuyến bay nào cho tuyến này trong tuần đang xem. Hãy thử <strong>Tuần sau</strong> hoặc tuyến khác.</span>
                </div>
              ) : (
                scheduleRows.map(renderScheduleRow)
              )}
            </div>

            <p className="hint" style={{ marginTop: '0.9rem' }}>
              <Info size={15} /> Bấm vào biểu tượng <Plane size={13} style={{ verticalAlign: '-1px' }} /> ở cột ngày để chọn chuyến bay của ngày đó.
            </p>
          </div>
        )}

        {/* ============ Bước 3: Thông tin hành khách ============ */}
        {step === 3 && (
          <div className="card">
            <h2>Thông tin hành khách ({passengerForms.length})</h2>
            <form onSubmit={handlePassengerSubmit}>
              {passengerForms.map((p, i) => (
                <fieldset key={i} className="passenger-fieldset">
                  <legend>Hành khách {i + 1}</legend>
                  <div className="form-group">
                    <label>Họ và Tên</label>
                    <input
                      type="text" className="form-control" required placeholder="VD: NGUYEN VAN A"
                      value={p.Ho_ten}
                      onChange={e => setPassengerForms(fs =>
                        fs.map((f, j) => j === i ? { ...f, Ho_ten: e.target.value.toUpperCase() } : f))}
                    />
                  </div>
                  <div className="row">
                    <div className="col form-group">
                      <label>Số CCCD/Passport</label>
                      <input
                        type="text" className="form-control" required maxLength={50}
                        value={p.So_giay_to}
                        onChange={e => setPassengerForms(fs =>
                          fs.map((f, j) => j === i ? { ...f, So_giay_to: e.target.value } : f))}
                      />
                    </div>
                    <div className="col form-group">
                      <label>Ngày sinh</label>
                      <input
                        type="date" className="form-control" required max={today}
                        value={p.Ngay_sinh}
                        onChange={e => setPassengerForms(fs =>
                          fs.map((f, j) => j === i ? { ...f, Ngay_sinh: e.target.value } : f))}
                      />
                    </div>
                  </div>
                  <div className="row">
                    <div className="col form-group">
                      <label>Quốc tịch</label>
                      <input
                        type="text" className="form-control" required
                        value={p.Quoc_tich}
                        onChange={e => setPassengerForms(fs =>
                          fs.map((f, j) => j === i ? { ...f, Quoc_tich: e.target.value } : f))}
                      />
                    </div>
                    <div className="col form-group">
                      <label>Số điện thoại</label>
                      <input
                        type="tel" className="form-control" required pattern="[0-9+ ]{8,15}"
                        value={p.So_dien_thoai}
                        onChange={e => setPassengerForms(fs =>
                          fs.map((f, j) => j === i ? { ...f, So_dien_thoai: e.target.value } : f))}
                      />
                    </div>
                  </div>
                </fieldset>
              ))}
              <div className="row" style={{ marginTop: '1rem' }}>
                <button type="button" className="btn btn-secondary col" onClick={() => setStep(2)}>Quay lại</button>
                <button type="submit" className="btn btn-primary col">Tiếp tục <ArrowRight size={16} /></button>
              </div>
            </form>
          </div>
        )}

        {/* ============ Bước 4: Xác nhận & Thanh toán (2 cột) ============ */}
        {step === 4 && selectedOutbound && (
          <div className="checkout-grid">
            <div className="card">
              <h2>Xác nhận thông tin</h2>

              <h3 className="section-title"><Plane size={17} /> Chuyến bay</h3>
              {[{ label: 'Chiều đi', f: selectedOutbound },
                ...(selectedReturn ? [{ label: 'Chiều về', f: selectedReturn }] : [])
              ].map(({ label, f }) => (
                <div key={f.ID_Chuyen_Bay}>
                  <div className="summary-item">
                    <span>
                      <strong>{label}:</strong> {f.Ten_hang} ({f.Ma_hang}{f.So_hieu_chuyen_bay}) — {f.Model}
                    </span>
                    <span>{format(new Date(f.Gio_di), 'dd/MM/yyyy')}</span>
                  </div>
                  <div className="summary-item">
                    <span>{airportLabel(f.Ma_SB_di)} <ArrowRight size={12} /> {airportLabel(f.Ma_SB_den)}</span>
                    <span>
                      {format(new Date(f.Gio_di), 'HH:mm')} - {format(new Date(f.Gio_den), 'HH:mm')}
                      {' '}({formatDuration(f.Thoi_gian_bay_phut)})
                    </span>
                  </div>
                </div>
              ))}

              <h3 className="section-title"><UserRound size={17} /> Hành khách ({passengerForms.length}) — {selectedClass}</h3>
              {passengerForms.map((p, i) => (
                <div className="summary-item" key={i}>
                  <span><strong>{p.Ho_ten}</strong></span>
                  <span>Giấy tờ: {p.So_giay_to} — SĐT: {p.So_dien_thoai}</span>
                </div>
              ))}

              <div style={{ marginTop: '1.5rem' }}>
                <button className="btn btn-secondary" onClick={() => setStep(3)}>← Sửa thông tin</button>
              </div>
            </div>

            <aside className="card price-card">
              <h3><CreditCard size={17} style={{ verticalAlign: '-3px' }} /> Chi tiết giá</h3>
              <div className="summary-item">
                <span>Chiều đi × {passengerForms.length} khách</span>
                <span>{formatMoney(selectedOutbound.Gia_ve * passengerForms.length)}</span>
              </div>
              {selectedReturn && (
                <div className="summary-item">
                  <span>Chiều về × {passengerForms.length} khách</span>
                  <span>{formatMoney(selectedReturn.Gia_ve * passengerForms.length)}</span>
                </div>
              )}
              <div className="summary-item total-line">
                <span>Tổng tiền</span>
                <span style={{ color: 'var(--primary)' }}>{formatMoney(totalPrice)}</span>
              </div>
              <button
                className="btn btn-primary" style={{ marginTop: '0.9rem' }}
                onClick={handleBooking} disabled={loading}
              >
                {loading ? <><span className="spinner" /> Đang xử lý...</> : 'Xác nhận Thanh toán'}
              </button>
              <div className="secure-note">
                <ShieldCheck size={14} /> Giao dịch được bảo vệ bằng Transaction MySQL
              </div>
            </aside>
          </div>
        )}

        {/* ============ Bước 5: Thành công — vé boarding pass ============ */}
        {step === 5 && bookingResult && (
          <div className="card success-head">
            <div className="success-icon">
              <CheckCircle size={42} color="var(--success)" />
            </div>
            <h2>Đặt vé thành công!</h2>
            <p style={{ color: 'var(--text-light)' }}>
              Trạng thái: <strong style={{ color: 'var(--success)' }}>{bookingResult.Trang_thai}</strong>
              {' '}· Tổng tiền: <strong>{formatMoney(bookingResult.Tong_tien)}</strong>
              {' '}· {bookingResult.Ve.length} vé đã được lưu vào hệ thống
            </p>

            <div className="tickets-grid">
              {bookingResult.Ve.map(t => (
                <div className="ticket" key={t.Ma_ve}>
                  <div className="ticket-main">
                    <div className="ticket-route">
                      <Plane size={15} color="var(--primary)" />
                      Chuyến {t.So_hieu_chuyen_bay}
                      <span className="direct-pill">{t.Chieu}</span>
                    </div>
                    <div className="ticket-name">{t.Ho_ten}</div>
                    <div className="ticket-meta">{selectedClass} · {formatMoney(t.Gia_ve)}</div>
                  </div>
                  <div className="ticket-stub">
                    <span className="label">PNR</span>
                    <span className="pnr">{t.Ma_ve}</span>
                  </div>
                </div>
              ))}
            </div>

            <div style={{ marginTop: '2rem' }}>
              <button className="btn btn-primary" style={{ width: 'auto' }} onClick={() => window.location.reload()}>
                Đặt vé mới
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  );
}

export default App;
