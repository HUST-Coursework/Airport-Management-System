import { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import axios from 'axios';
import './App.css';
import {
  PlaneTakeoff, PlaneLanding, Plane, Users, Calendar, CheckCircle, Check,
  ArrowRight, ArrowLeftRight, Luggage, ChevronDown, ChevronUp, Info,
  SearchX, ShieldCheck, CreditCard, UserRound, ChevronLeft, ChevronRight,
  Clock, X, ShoppingCart, LogIn, LogOut, Ticket as TicketIcon, Trash2,
  Mail, Home, XCircle, KeyRound, Phone,
} from 'lucide-react';
import { format, addDays, parseISO } from 'date-fns';

const API_BASE = (import.meta.env.VITE_API_BASE as string) || 'http://localhost:8000/api';

// ===== Xác thực khách hàng: axios riêng tự gắn token + tự đăng xuất khi 401 =====
const CUST_TOKEN_KEY = 'vnair_customer_token';
const CUST_USER_KEY = 'vnair_customer';
const CART_KEY = 'vnair_cart';

const customerApi = axios.create();
customerApi.interceptors.request.use(cfg => {
  const t = localStorage.getItem(CUST_TOKEN_KEY);
  if (t) cfg.headers.Authorization = `Bearer ${t}`;
  return cfg;
});
customerApi.interceptors.response.use(
  res => res,
  err => {
    const url = err.config?.url || '';
    const isAuth = url.endsWith('/login') || url.endsWith('/register');
    if (err.response?.status === 401 && !isAuth && localStorage.getItem(CUST_TOKEN_KEY)) {
      localStorage.removeItem(CUST_TOKEN_KEY);
      localStorage.removeItem(CUST_USER_KEY);
      window.dispatchEvent(new Event('customer-unauthorized'));
    }
    return Promise.reject(err);
  },
);

const apiError = (err: unknown, fallback: string) => {
  const e = err as { response?: { data?: { detail?: string } } };
  return e.response?.data?.detail || fallback;
};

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
  Ghe_di?: string;          // ghế đã chọn cho chiều đi
  Ghe_ve?: string;          // ghế đã chọn cho chiều về
  Hang_di?: string;         // hạng của ghế chiều đi (suy ra từ ghế)
  Hang_ve?: string;         // hạng của ghế chiều về
  Tien_di?: number;         // giá vé chiều đi theo hạng ghế đã chọn
  Tien_ve?: number;         // giá vé chiều về
}

// Sơ đồ ghế (khớp endpoint /flights/{id}/seatmap)
interface SeatInfo {
  ViTriGhe: string;
  Hang_ghe: string;
  Hang: number;
  Cot: string;
  Gia_ve: number;
  Con_trong: boolean;
}
interface SeatMapData {
  ID_Chuyen_Bay: number | string;
  So_hieu_may_bay: string;
  So_hieu_chuyen_bay: string | null;
  Cols: string[];
  Seats: SeatInfo[];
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

// Tài khoản khách hàng
interface Customer {
  ID_Khach_Hang: number;
  Email: string;
  Ho_ten: string;
  So_dien_thoai: string | null;
}

// Một hành trình trong giỏ vé (1 chiều: inbound=null; khứ hồi: có inbound)
interface CartItem {
  id: string;
  tripType: 'oneway' | 'roundtrip';
  passengers: number;
  Hang_ghe: string;
  outbound: Flight;          // Gia_ve = giá/khách theo hạng đã chọn
  inbound: Flight | null;
  Hanh_khach: PassengerForm[];
}

// Vé trong "Vé của tôi"
interface MyTicket {
  Ma_ve: string;
  Ho_ten: string;
  So_hieu_chuyen_bay: string | null;
  Ma_SB_di: string;
  Ma_SB_den: string;
  Gio_di: string;
  Gio_den: string;
  Ten_hang: string | null;
  Hang_ghe: string;
  Gia_ve: number;
  Ngay_dat: string;
  Trang_thai: string;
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
  { key: 'Phổ thông',  label: 'PHỔ THÔNG',  heSo: 1.0, theme: 'pho-thong' },
  { key: 'Thương gia', label: 'THƯƠNG GIA', heSo: 2.0, theme: 'thuong-gia' },
  { key: 'Hạng nhất',  label: 'HẠNG NHẤT',  heSo: 2.8, theme: 'hang-nhat' },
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

const STEPS = ['Tìm chuyến bay', 'Chọn chuyến', 'Chọn chỗ ngồi', 'Thông tin hành khách'];

const emptyPassenger = (): PassengerForm => ({
  Ho_ten: '', So_giay_to: '', Ngay_sinh: '', Quoc_tich: 'Việt Nam', So_dien_thoai: '',
  Ghe_di: '', Ghe_ve: '', Hang_di: '', Hang_ve: '', Tien_di: 0, Tien_ve: 0
});

// CSS class theo hạng ghế (tô màu ghế trong sơ đồ)
const seatClassCss = (hang: string) =>
  hang === 'Hạng nhất' ? 'cls-hn' : hang === 'Thương gia' ? 'cls-tg' : 'cls-pt';

// Tổng tiền một hành trình trong giỏ = tổng giá ghế của từng hành khách (mỗi
// khách có thể khác hạng → khác giá), gồm cả chiều về nếu khứ hồi.
const itemTotal = (it: CartItem) =>
  it.Hanh_khach.reduce((s, p) => s + (p.Tien_di ?? 0) + (p.Tien_ve ?? 0), 0);
const cartTotal = (cart: CartItem[]) => cart.reduce((s, it) => s + itemTotal(it), 0);

const loadCart = (): CartItem[] => {
  try { return JSON.parse(localStorage.getItem(CART_KEY) || '[]'); }
  catch { return []; }
};
const saveCart = (cart: CartItem[]) => localStorage.setItem(CART_KEY, JSON.stringify(cart));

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
  const [picked, setPicked] = useState('');   // hạng được bấm để tham khảo (tuỳ chọn)

  // Sang bước chọn ghế: dùng hạng đã bấm (nếu có), else hạng rẻ nhất còn chỗ.
  const proceed = () => {
    if (!data) return;
    const avail = data.Fares.filter(f => f.So_ghe_con_lai > 0);
    const chosen = data.Fares.find(f => f.Hang_ghe === picked) ?? avail[0] ?? data.Fares[0];
    if (chosen) onPick(flight, chosen.Hang_ghe, chosen.Gia_ve);
  };

  return (
    <div className="fare-overlay" onMouseDown={onClose}>
      <div className="fare-modal" onMouseDown={e => e.stopPropagation()}>
        <div className="fare-topbar">
          <button className="fare-close" onClick={onClose} title="Đóng"><X size={20} /></button>
        </div>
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
                <div className="fare-dur-inline"><Clock size={13} /> {formatDuration(flight.Thoi_gian_bay_phut)}</div>
              </div>
              <div className="fare-tb">
                <div className="fare-time">{format(new Date(flight.Gio_den), 'HH:mm')}</div>
                <div className="fare-ap">{flight.Ma_SB_den}</div>
              </div>
            </div>
            <div className="fare-flight-meta">
              <div>
                <span className="airline-badge" style={{ background: airlineColor(flight.Ma_hang) }}>{flight.Ma_hang}</span>
                {flight.Ma_hang}{flight.So_hieu_chuyen_bay} · Khai thác bởi {flight.Ten_hang}
              </div>
              <div className="fare-model"><Plane size={14} /> {flight.Model} · {format(new Date(flight.Gio_di), 'EEEE dd/MM/yyyy')}</div>
            </div>
          </div>

          <div className="fare-hint">
            <Info size={14} /> Giá tham khảo theo hạng — bạn sẽ chọn ghế và hạng cụ thể cho từng khách ở bước sau.
          </div>

          {/* Các hạng ghế (chỉ để tham khảo) */}
          <div className="fare-classes">
            {!data && !error && <div className="fare-loading"><span className="spinner" /> Đang tải giá...</div>}
            {error && <div className="error-message" style={{ margin: '1rem' }}>{error}</div>}
            {data && data.Fares.map(fare => {
              const con = fare.So_ghe_con_lai;
              const hetCho = con <= 0;
              const isPicked = picked === fare.Hang_ghe;
              return (
                <button
                  key={fare.Hang_ghe}
                  className={`fare-class ${cfgOf(fare.Hang_ghe)?.theme ?? ''}` + (hetCho ? ' het-cho' : '') + (isPicked ? ' picked' : '')}
                  disabled={hetCho}
                  onClick={() => setPicked(fare.Hang_ghe)}
                  title={`Hành lý: ${fare.Hanh_ly_xach_tay} + ${fare.Hanh_ly_ky_gui}`}
                >
                  {hetCho
                    ? <span className="fare-badge sold-out">Hết chỗ</span>
                    : con <= LOW_SEAT_THRESHOLD && <span className="fare-badge">{con} ghế còn lại</span>}
                  {isPicked && <span className="fare-pick-tick"><Check size={14} /></span>}
                  <div className="fare-class-name">{cfgOf(fare.Hang_ghe)?.label ?? fare.Hang_ghe}</div>
                  <div className="fare-tu">từ</div>
                  <div className="fare-price">{fare.Gia_ve.toLocaleString('vi-VN')}</div>
                  <div className="fare-vnd">VND</div>
                </button>
              );
            })}
          </div>

          {data && (
            <button className="btn btn-primary fare-continue" onClick={proceed}>
              Tiếp tục chọn chỗ ngồi <ArrowRight size={18} />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

// ===== Modal Sơ đồ ghế — chọn chỗ ngồi (giống sơ đồ khoang máy bay) =====
function SeatMapModal({ flightId, title, subtitle, blocked, current, onClose, onPick }: {
  flightId: number | string;
  title: string;            // tên hành khách
  subtitle: string;         // chặng + chuyến
  blocked: string[];        // ghế đã được hành khách khác trong cùng đơn chọn
  current?: string;         // ghế hiện đang chọn của hành khách này
  onClose: () => void;
  onPick: (seat: string, hang: string, gia: number) => void;
}) {
  const [data, setData] = useState<SeatMapData | null>(null);
  const [error, setError] = useState('');
  const [sel, setSel] = useState<string | undefined>(current || undefined);

  useEffect(() => {
    setData(null); setError('');
    axios.get<SeatMapData>(`${API_BASE}/flights/${flightId}/seatmap`)
      .then(r => setData(r.data))
      .catch(() => setError('Không tải được sơ đồ ghế. Hãy kiểm tra Backend.'));
  }, [flightId]);

  const cols = data?.Cols ?? [];
  const aisleIdx = Math.floor(cols.length / 2) - 1;   // chèn lối đi sau cột giữa

  // Gom ghế theo hàng (số hàng tăng dần)
  const rows = useMemo(() => {
    if (!data) return [] as [number, Record<string, SeatInfo>][];
    const byRow = new Map<number, Record<string, SeatInfo>>();
    for (const s of data.Seats) {
      if (!byRow.has(s.Hang)) byRow.set(s.Hang, {});
      byRow.get(s.Hang)![s.Cot] = s;
    }
    return [...byRow.entries()].sort((a, b) => a[0] - b[0]);
  }, [data]);

  // Bảng giá theo hạng (lấy từ chính sơ đồ ghế), sắp theo giá tăng dần
  const classPrices = useMemo(() => {
    const m = new Map<string, number>();
    for (const s of data?.Seats ?? []) if (!m.has(s.Hang_ghe)) m.set(s.Hang_ghe, s.Gia_ve);
    return [...m.entries()].sort((a, b) => a[1] - b[1]);
  }, [data]);

  const selSeat = data?.Seats.find(s => s.ViTriGhe === sel);

  const stateOf = (s: SeatInfo) => {
    if (s.ViTriGhe === sel) return 'selected';
    if (!s.Con_trong || blocked.includes(s.ViTriGhe)) return 'taken';
    return 'free';   // mọi hạng đều chọn được — hạng & giá theo chính ghế đó
  };

  return (
    <div className="fare-overlay" onMouseDown={onClose}>
      <div className="seatmap-modal" onMouseDown={e => e.stopPropagation()}>
        <button className="fare-close" onClick={onClose} title="Đóng"><X size={20} /></button>
        <div className="seatmap-head">
          <h3>Chọn chỗ ngồi · {title}</h3>
          <div className="seatmap-sub">{subtitle}</div>
        </div>

        <div className="seatmap-legend">
          {classPrices.map(([hang, gia]) => (
            <span key={hang}><i className={'seat-dot ' + seatClassCss(hang)} /> {hang} · {formatMoney(gia)}</span>
          ))}
          <span><i className="seat-dot taken" /> Đã có người</span>
        </div>

        {!data && !error && <div className="fare-loading"><span className="spinner" /> Đang tải sơ đồ ghế...</div>}
        {error && <div className="error-message" style={{ margin: '1rem' }}>{error}</div>}

        {data && (
          <>
            <div className="seatmap-cabin">
              <div className="seatmap-nose"><Plane size={15} /> Đầu máy bay</div>
              <div className="seatmap-row seatmap-colhead">
                <span className="seat-rownum" />
                {cols.map((c, idx) => (
                  <span key={c} className={'seat-col-label' + (idx === aisleIdx ? ' aisle' : '')}>{c}</span>
                ))}
              </div>
              {rows.map(([rowNo, seats]) => (
                <div className="seatmap-row" key={rowNo}>
                  <span className="seat-rownum">{rowNo}</span>
                  {cols.map((c, idx) => {
                    const s = seats[c];
                    const cls = 'seat-cell' + (idx === aisleIdx ? ' aisle' : '');
                    if (!s) return <span key={c} className={cls + ' empty'} />;
                    const st = stateOf(s);
                    const colorCls = st === 'free' ? ' ' + seatClassCss(s.Hang_ghe) : '';
                    return (
                      <button
                        key={c}
                        className={`${cls} seat ${st}${colorCls}`}
                        title={`${s.ViTriGhe} · ${s.Hang_ghe} · ${formatMoney(s.Gia_ve)}${st === 'taken' ? ' · đã có người' : ''}`}
                        disabled={st === 'taken'}
                        onClick={() => setSel(s.ViTriGhe)}
                      >
                        {st === 'selected' ? <Check size={14} /> : c}
                      </button>
                    );
                  })}
                </div>
              ))}
            </div>

            <div className="seatmap-foot">
              <div className="seatmap-pick">
                {selSeat
                  ? <>Ghế <strong>{selSeat.ViTriGhe}</strong> · {selSeat.Hang_ghe} · <strong>{formatMoney(selSeat.Gia_ve)}</strong></>
                  : 'Chưa chọn ghế'}
              </div>
              <button className="btn btn-primary" disabled={!selSeat}
                onClick={() => selSeat && onPick(selSeat.ViTriGhe, selSeat.Hang_ghe, selSeat.Gia_ve)}>
                <Check size={16} /> Xác nhận ghế
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

// ===== Modal Đăng nhập / Đăng ký khách hàng =====
function AuthView({ onBack, onAuthed, hint }: {
  onBack: () => void;
  onAuthed: (c: Customer) => void;
  hint?: string;
}) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [form, setForm] = useState({ Email: '', Mat_khau: '', Ho_ten: '', So_dien_thoai: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const set = (k: string, v: string) => setForm(f => ({ ...f, [k]: v }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(''); setLoading(true);
    try {
      const path = mode === 'login' ? '/customer/login' : '/customer/register';
      const body = mode === 'login'
        ? { Email: form.Email, Mat_khau: form.Mat_khau }
        : form;
      const res = await customerApi.post(API_BASE + path, body);
      localStorage.setItem(CUST_TOKEN_KEY, res.data.token);
      localStorage.setItem(CUST_USER_KEY, JSON.stringify(res.data.Khach_hang));
      onAuthed(res.data.Khach_hang);
    } catch (err) {
      setError(apiError(err, mode === 'login' ? 'Đăng nhập thất bại' : 'Đăng ký thất bại'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card card">
        <button className="btn btn-secondary auth-back" onClick={onBack}>
          <ChevronLeft size={16} /> Quay lại
        </button>
        <div className="auth-brand"><Plane size={26} /> VNAir Booking</div>
        {hint && <div className="auth-hint-banner"><Info size={15} /> {hint}</div>}
        <div className="auth-tabs">
          <button className={mode === 'login' ? 'auth-tab active' : 'auth-tab'}
            onClick={() => { setMode('login'); setError(''); }}>Đăng nhập</button>
          <button className={mode === 'register' ? 'auth-tab active' : 'auth-tab'}
            onClick={() => { setMode('register'); setError(''); }}>Đăng ký</button>
        </div>
        <form onSubmit={submit} className="auth-form">
          {error && <div className="error-message">{error}</div>}
          {mode === 'register' && (
            <div className="form-group">
              <label><UserRound size={15} /> Họ và tên</label>
              <input className="form-control" required value={form.Ho_ten}
                onChange={e => set('Ho_ten', e.target.value)} placeholder="VD: Nguyễn Văn A" />
            </div>
          )}
          <div className="form-group">
            <label><Mail size={15} /> Email</label>
            <input type="email" className="form-control" required value={form.Email}
              onChange={e => set('Email', e.target.value)} placeholder="email@vidu.com" autoFocus />
          </div>
          {mode === 'register' && (
            <div className="form-group">
              <label><Phone size={15} /> Số điện thoại</label>
              <input className="form-control" value={form.So_dien_thoai}
                onChange={e => set('So_dien_thoai', e.target.value)} placeholder="(tuỳ chọn)" />
            </div>
          )}
          <div className="form-group">
            <label><KeyRound size={15} /> Mật khẩu</label>
            <input type="password" className="form-control" required minLength={mode === 'register' ? 6 : 1}
              value={form.Mat_khau} onChange={e => set('Mat_khau', e.target.value)}
              placeholder={mode === 'register' ? 'Tối thiểu 6 ký tự' : '••••••••'} />
          </div>
          <button type="submit" className="btn btn-primary" style={{ width: '100%' }} disabled={loading}>
            {loading ? <><span className="spinner" /> Đang xử lý...</>
              : mode === 'login' ? <><LogIn size={16} /> Đăng nhập</> : <><Check size={16} /> Tạo tài khoản</>}
          </button>
        </form>
        <p className="hint" style={{ marginTop: '0.8rem' }}>
          <Info size={14} /> {mode === 'login'
            ? 'Chưa có tài khoản? Bấm "Đăng ký" ở trên.'
            : 'Đăng ký để lưu và quản lý vé đã đặt.'}
        </p>
      </div>
    </div>
  );
}

// ===== "Vé của tôi": xem & huỷ vé đã đặt =====
function TicketsView({ onBack }: { onBack: () => void }) {
  const [tickets, setTickets] = useState<MyTicket[] | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');

  const reload = useCallback(() => {
    customerApi.get<MyTicket[]>(API_BASE + '/customer/me/tickets')
      .then(r => setTickets(r.data))
      .catch(err => setError(apiError(err, 'Không tải được danh sách vé.')));
  }, []);
  useEffect(() => { reload(); }, [reload]);

  const isCancelled = (s: string) => s.startsWith('Đã hủy') || s.startsWith('Đã huỷ');

  const cancel = async (t: MyTicket) => {
    if (!window.confirm(`Huỷ vé ${t.Ma_ve} (${t.Ma_SB_di} → ${t.Ma_SB_den})?`)) return;
    setBusy(t.Ma_ve); setError('');
    try {
      await customerApi.patch(`${API_BASE}/customer/me/tickets/${t.Ma_ve}/cancel`);
      reload();
    } catch (err) {
      setError(apiError(err, 'Huỷ vé thất bại'));
    } finally { setBusy(''); }
  };

  return (
    <div className="card">
      <div className="results-header">
        <button className="btn btn-secondary" onClick={onBack}>← Về trang đặt vé</button>
        <h2 className="leg-title"><TicketIcon size={22} style={{ verticalAlign: '-4px' }} /> Vé của tôi</h2>
      </div>
      {error && <div className="error-message">{error}</div>}
      {!tickets ? (
        <div className="muted" style={{ padding: '1rem' }}><span className="spinner" /> Đang tải...</div>
      ) : tickets.length === 0 ? (
        <div className="empty-state"><TicketIcon size={40} />
          <div>Bạn chưa có vé nào. Hãy đặt vé để xem ở đây.</div>
        </div>
      ) : (
        <div className="myticket-list">
          {tickets.map(t => {
            const airlineCode = t.So_hieu_chuyen_bay?.replace(/\d/g, '') || '';
            return (
            <div key={t.Ma_ve} className={'myticket' + (isCancelled(t.Trang_thai) ? ' cancelled' : '')}>
              <div className="myticket-pnr">
                <span className="label">PNR</span>
                <span className="pnr">{t.Ma_ve}</span>
                {airlineCode && (
                  <span className="myticket-airline-badge" style={{ background: airlineColor(airlineCode) }}>
                    {airlineCode}
                  </span>
                )}
              </div>
              <div className="myticket-body">
                <div className="myticket-times-row">
                  <div className="myticket-time-block">
                    <div className="myticket-bigtime">{format(new Date(t.Gio_di), 'HH:mm')}</div>
                    <div className="myticket-ap">{t.Ma_SB_di}</div>
                  </div>
                  <div className="myticket-mid">
                    <span className="myticket-flightno">{t.So_hieu_chuyen_bay}</span>
                    <div className="myticket-track">
                      <div className="myticket-track-line" />
                      <Plane size={13} className="myticket-plane-icon" />
                    </div>
                    <span className="myticket-class-chip">{t.Hang_ghe}</span>
                  </div>
                  <div className="myticket-time-block">
                    <div className="myticket-bigtime">{format(new Date(t.Gio_den), 'HH:mm')}</div>
                    <div className="myticket-ap">{t.Ma_SB_den}</div>
                  </div>
                </div>
                <div className="myticket-info-row">
                  <span className="myticket-info-chip"><Calendar size={12} /> {format(new Date(t.Gio_di), 'EEEE, dd/MM/yyyy')}</span>
                  <span className="myticket-info-chip"><UserRound size={12} /> {t.Ho_ten}</span>
                  {t.Ten_hang && <span className="myticket-info-chip">{t.Ten_hang}</span>}
                  <span className="myticket-info-chip muted">Đặt ngày {format(new Date(t.Ngay_dat), 'dd/MM/yyyy')}</span>
                </div>
              </div>
              <div className="myticket-right">
                <div className="myticket-price">{formatMoney(t.Gia_ve)}</div>
                <span className={'ticket-status' + (isCancelled(t.Trang_thai) ? ' bad' : ' ok')}>{t.Trang_thai}</span>
                {!isCancelled(t.Trang_thai) && (
                  <button className="btn-cancel-ticket" disabled={busy === t.Ma_ve}
                    onClick={() => cancel(t)}>
                    {busy === t.Ma_ve ? <span className="spinner" /> : <><XCircle size={14} /> Huỷ vé</>}
                  </button>
                )}
              </div>
            </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function App() {
  const today = new Date().toISOString().split('T')[0];

  const [step, setStep] = useState(1);
  const [airports, setAirports] = useState<Airport[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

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
  // Đang chọn ghế cho hành khách nào / chiều nào
  const [seatPick, setSeatPick] = useState<{ idx: number; leg: 'di' | 've' } | null>(null);

  // ===== Kết quả đặt vé (sau khi thanh toán giỏ) =====
  const [bookingResult, setBookingResult] = useState<BookingResult | null>(null);

  // ===== Tài khoản, giỏ vé, điều hướng =====
  const [view, setView] = useState<'flow' | 'cart' | 'tickets' | 'login'>('flow');
  const [prevView, setPrevView] = useState<'flow' | 'cart' | 'tickets'>('flow');  // quay lại sau đăng nhập
  const [customer, setCustomer] = useState<Customer | null>(() => {
    const raw = localStorage.getItem(CUST_USER_KEY);
    return localStorage.getItem(CUST_TOKEN_KEY) && raw ? JSON.parse(raw) as Customer : null;
  });
  const [pendingCheckout, setPendingCheckout] = useState(false);  // bấm thanh toán khi chưa đăng nhập

  // Mở trang đăng nhập, nhớ view hiện tại để quay lại
  const openLogin = () => {
    setPrevView(view === 'login' ? 'flow' : view);
    setView('login');
  };
  const [cart, setCart] = useState<CartItem[]>(() => loadCart());
  const [notice, setNotice] = useState('');

  // Lưu giỏ vào localStorage mỗi khi thay đổi
  useEffect(() => { saveCart(cart); }, [cart]);

  // Tự đăng xuất khi token hết hạn (axios interceptor phát sự kiện)
  useEffect(() => {
    const onUnauth = () => { setCustomer(null); setError('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.'); };
    window.addEventListener('customer-unauthorized', onUnauth);
    return () => window.removeEventListener('customer-unauthorized', onUnauth);
  }, []);

  const logout = () => {
    localStorage.removeItem(CUST_TOKEN_KEY);
    localStorage.removeItem(CUST_USER_KEY);
    setCustomer(null);
    setView('flow');
    setNotice('Đã đăng xuất.');
  };

  const flashNotice = (msg: string) => { setNotice(msg); setTimeout(() => setNotice(''), 4000); };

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
    // Giữ thông tin khách nhưng XOÁ ghế/hạng/giá đã chọn (vì chuyến có thể đã đổi).
    setPassengerForms(prev =>
      Array.from({ length: search.passengers }, (_, i) =>
        ({ ...(prev[i] ?? emptyPassenger()), Ghe_di: '', Ghe_ve: '', Hang_di: '', Hang_ve: '', Tien_di: 0, Tien_ve: 0 })));
    setStep(3);
  };

  // ===== Bước 3 (Chọn chỗ ngồi) → Bước 4 (Thông tin hành khách) =====
  const proceedFromSeats = () => {
    const needReturn = !!selectedReturn;
    const pax = passengerForms.slice(0, search.passengers);
    if (pax.some(p => !p.Ghe_di || (needReturn && !p.Ghe_ve))) {
      setError('Vui lòng chọn chỗ ngồi cho tất cả hành khách (cả chiều về nếu khứ hồi).');
      return;
    }
    setError('');
    setStep(4);
  };

  // ===== Bước 4 → Thêm hành trình vào giỏ vé =====
  const handlePassengerSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOutbound) return;
    const ids = passengerForms.map(p => p.So_giay_to.trim());
    if (new Set(ids).size !== ids.length) {
      setError('Hai hành khách không được trùng Số giấy tờ (CCCD/Passport)');
      return;
    }
    // Bắt buộc chọn ghế cho mọi hành khách (cả chiều về nếu khứ hồi)
    const needReturn = !!selectedReturn;
    if (passengerForms.some(p => !p.Ghe_di || (needReturn && !p.Ghe_ve))) {
      setError('Vui lòng chọn chỗ ngồi cho tất cả hành khách (cả chiều về nếu khứ hồi).');
      return;
    }
    const segCheck = (sel: (p: PassengerForm) => string | undefined) => {
      const seats = passengerForms.map(sel).filter(Boolean) as string[];
      return new Set(seats).size === seats.length;
    };
    if (!segCheck(p => p.Ghe_di) || (needReturn && !segCheck(p => p.Ghe_ve))) {
      setError('Hai hành khách không được chọn trùng một ghế.');
      return;
    }
    setError('');
    const item: CartItem = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      tripType: search.tripType,
      passengers: search.passengers,
      Hang_ghe: selectedClass,
      outbound: selectedOutbound,
      inbound: selectedReturn,
      Hanh_khach: passengerForms.map(p => ({ ...p })),
    };
    setCart(prev => [...prev, item]);
    // Đặt lại lựa chọn để có thể tìm & thêm hành trình khác
    setSelectedOutbound(null);
    setSelectedReturn(null);
    setSelectedClass('');
    setPassengerForms([emptyPassenger()]);
    setStep(1);
    setView('cart');
    flashNotice('Đã thêm hành trình vào giỏ vé.');
  };

  const removeFromCart = (id: string) => setCart(prev => prev.filter(it => it.id !== id));

  const onAuthed = (c: Customer) => {
    setCustomer(c);
    flashNotice(`Xin chào, ${c.Ho_ten}!`);
    if (pendingCheckout) { setPendingCheckout(false); setView('cart'); cartCheckout(); }
    else setView(prevView);
  };

  // ===== Thanh toán toàn bộ giỏ (mỗi hành trình là 1 giao dịch /book) =====
  const cartCheckout = async () => {
    if (cart.length === 0) return;
    if (!customer) { setPendingCheckout(true); setPrevView('cart'); setView('login'); return; }
    setLoading(true);
    setError('');
    try {
      const allTickets: Ticket[] = [];
      let total = 0;
      for (const it of cart) {
        const res = await customerApi.post<BookingResult>(API_BASE + '/book', {
          ID_Chuyen_Bay_di: it.outbound.ID_Chuyen_Bay,
          ID_Chuyen_Bay_ve: it.inbound?.ID_Chuyen_Bay ?? null,
          Hang_ghe: it.Hang_ghe,
          Hanh_khach: it.Hanh_khach,
        });
        allTickets.push(...res.data.Ve);
        total += res.data.Tong_tien;
      }
      setBookingResult({ Trang_thai: 'Đã thanh toán', Tong_tien: total, Ve: allTickets });
      setCart([]);
      setStep(5);
      setView('flow');
    } catch (err) {
      setError(apiError(err, 'Thanh toán thất bại. Một phần giao dịch có thể chưa hoàn tất — hãy kiểm tra "Vé của tôi".'));
    } finally {
      setLoading(false);
    }
  };

  const totalPrice = cartTotal(cart);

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

  const cartCount = cart.length;

  return (
    <>
      <header className="hero">
        <nav className="topbar">
          <button className="topbar-brand" onClick={() => { setView('flow'); }}>
            <Home size={16} /> Trang chủ
          </button>
          <div className="topbar-actions">
            <button className={'topbar-btn' + (view === 'cart' ? ' active' : '')} onClick={() => setView('cart')}>
              <ShoppingCart size={16} /> Giỏ vé
              {cartCount > 0 && <span className="cart-badge">{cartCount}</span>}
            </button>
            {customer ? (
              <>
                <button className={'topbar-btn' + (view === 'tickets' ? ' active' : '')} onClick={() => setView('tickets')}>
                  <TicketIcon size={16} /> Vé của tôi
                </button>
                <span className="topbar-user"><UserRound size={15} /> {customer.Ho_ten}</span>
                <button className="topbar-btn" onClick={logout}><LogOut size={16} /> Đăng xuất</button>
              </>
            ) : (
              <button className="topbar-btn primary" onClick={openLogin}>
                <LogIn size={16} /> Đăng nhập
              </button>
            )}
          </div>
        </nav>
        <div className="hero-content">
          <h1><span className="hero-logo"><Plane size={26} /></span> VNAir Booking</h1>
          <p className="hero-tagline">Đặt vé máy bay trực tuyến — nhanh chóng, tiện lợi &amp; an toàn</p>
          <div className="hero-badges">
            <span><PlaneTakeoff size={15} /> Bay thẳng toàn quốc</span>
            <span><Calendar size={15} /> Lịch bay linh hoạt</span>
            <span><ShieldCheck size={15} /> Thanh toán an toàn</span>
          </div>
        </div>
      </header>

      <div className="app-container">
        {notice && <div className="success-message">{notice}</div>}
        {view === 'flow' && step < 5 && (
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

        {/* ============ Thẻ chọn hạng ghế (mở khi bấm 1 ngày) ============ */}
        {fareFlight && (
          <FareModal flight={fareFlight} onClose={() => setFareFlight(null)} onPick={selectFlight} />
        )}

        {/* ============ Sơ đồ ghế — chọn chỗ ngồi ============ */}
        {seatPick && (() => {
          const flight = seatPick.leg === 'di' ? selectedOutbound : selectedReturn;
          if (!flight) return null;
          const cur = seatPick.leg === 'di'
            ? passengerForms[seatPick.idx]?.Ghe_di
            : passengerForms[seatPick.idx]?.Ghe_ve;
          const blocked = passengerForms
            .filter((_, j) => j !== seatPick.idx)
            .map(p => seatPick.leg === 'di' ? p.Ghe_di : p.Ghe_ve)
            .filter(Boolean) as string[];
          return (
            <SeatMapModal
              flightId={flight.ID_Chuyen_Bay}
              title={passengerForms[seatPick.idx]?.Ho_ten?.trim() || `Hành khách ${seatPick.idx + 1}`}
              subtitle={`${seatPick.leg === 'di' ? 'Chiều đi' : 'Chiều về'} · ${flight.Ma_SB_di} → ${flight.Ma_SB_den} · ${flight.Ma_hang}${flight.So_hieu_chuyen_bay}`}
              blocked={blocked}
              current={cur}
              onClose={() => setSeatPick(null)}
              onPick={(seat, hang, gia) => {
                const di = seatPick.leg === 'di';
                setPassengerForms(fs => fs.map((f, j) => j === seatPick.idx
                  ? (di
                      ? { ...f, Ghe_di: seat, Hang_di: hang, Tien_di: gia }
                      : { ...f, Ghe_ve: seat, Hang_ve: hang, Tien_ve: gia })
                  : f));
                setSeatPick(null);
              }}
            />
          );
        })()}

        {/* ============ Bước 1: Tìm kiếm ============ */}
        {view === 'flow' && step === 1 && (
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
        {view === 'flow' && step === 2 && (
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
        {/* ============ Bước 3: Chọn chỗ ngồi ============ */}
        {view === 'flow' && step === 3 && selectedOutbound && (
          <div className="card">
            <h2>Chọn chỗ ngồi</h2>
            <div className="seatpick-list">
              {Array.from({ length: search.passengers }, (_, i) => {
                const p = passengerForms[i] ?? emptyPassenger();
                const done = !!p.Ghe_di && (!selectedReturn || !!p.Ghe_ve);
                return (
                  <div className={'seatpick-pax' + (done ? ' done' : '')} key={i}>
                    <div className="seatpick-pax-head">
                      <span className="pax-avatar">{i + 1}</span>
                      <div className="pax-title">Hành khách {i + 1}</div>
                      <span className={'pax-status ' + (done ? 'ok' : 'pending')}>
                        {done ? <><Check size={13} /> Đã chọn ghế</> : 'Chưa chọn ghế'}
                      </span>
                    </div>
                    <div className="seat-pick-row">
                      <button type="button" className={'seat-pick-btn' + (p.Ghe_di ? ' chosen' : '')}
                        onClick={() => setSeatPick({ idx: i, leg: 'di' })}>
                        <PlaneTakeoff size={15} />
                        {p.Ghe_di
                          ? <span>Đi · <strong>{p.Ghe_di}</strong> · {p.Hang_di} · {formatMoney(p.Tien_di ?? 0)}</span>
                          : <span>Chọn ghế chiều đi</span>}
                      </button>
                      {selectedReturn && (
                        <button type="button" className={'seat-pick-btn' + (p.Ghe_ve ? ' chosen' : '')}
                          onClick={() => setSeatPick({ idx: i, leg: 've' })}>
                          <PlaneLanding size={15} />
                          {p.Ghe_ve
                            ? <span>Về · <strong>{p.Ghe_ve}</strong> · {p.Hang_ve} · {formatMoney(p.Tien_ve ?? 0)}</span>
                            : <span>Chọn ghế chiều về</span>}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="row" style={{ marginTop: '1rem' }}>
              <button type="button" className="btn btn-secondary col" onClick={() => setStep(2)}>Quay lại</button>
              <button type="button" className="btn btn-primary col" onClick={proceedFromSeats}>
                Tiếp tục <ArrowRight size={16} />
              </button>
            </div>
          </div>
        )}

        {/* ============ Bước 4: Thông tin hành khách ============ */}
        {view === 'flow' && step === 4 && (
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
                  <div className="seat-summary-line">
                    <PlaneTakeoff size={14} /> Đi: <strong>{p.Ghe_di || '—'}</strong>
                    {p.Hang_di && <> · {p.Hang_di} · {formatMoney(p.Tien_di ?? 0)}</>}
                    {selectedReturn && <> · <PlaneLanding size={14} /> Về: <strong>{p.Ghe_ve || '—'}</strong>
                      {p.Hang_ve && <> · {p.Hang_ve} · {formatMoney(p.Tien_ve ?? 0)}</>}</>}
                    <button type="button" className="seat-edit-link" onClick={() => setStep(3)}>Đổi ghế</button>
                  </div>
                </fieldset>
              ))}
              <div className="row" style={{ marginTop: '1rem' }}>
                <button type="button" className="btn btn-secondary col" onClick={() => setStep(3)}>Quay lại</button>
                <button type="submit" className="btn btn-primary col"><ShoppingCart size={16} /> Thêm vào giỏ vé</button>
              </div>
            </form>
          </div>
        )}

        {/* ============ Giỏ vé (gom nhiều hành trình) ============ */}
        {view === 'cart' && (
          <div className="card">
            <div className="results-header">
              <button className="btn btn-secondary" onClick={() => { setView('flow'); setStep(1); }}>← Tiếp tục tìm chuyến</button>
              <h2 className="leg-title"><ShoppingCart size={22} style={{ verticalAlign: '-4px' }} /> Giỏ vé ({cart.length})</h2>
            </div>

            {cart.length === 0 ? (
              <div className="empty-state"><ShoppingCart size={40} />
                <div>Giỏ vé đang trống. Hãy tìm chuyến bay và thêm hành trình vào giỏ.</div>
                <button className="btn btn-primary" style={{ width: 'auto', marginTop: '1rem' }}
                  onClick={() => { setView('flow'); setStep(1); }}>Tìm chuyến bay</button>
              </div>
            ) : (
              <div className="checkout-grid">
                <div className="cart-items">
                  {cart.map(it => (
                    <div className="cart-item" key={it.id}>
                      <div className="cart-item-head">
                        <span className="cart-class">{it.Hang_ghe}</span>
                        <span className="cart-pax"><Users size={13} /> {it.passengers} khách</span>
                        <button className="cart-remove" title="Xoá khỏi giỏ" onClick={() => removeFromCart(it.id)}>
                          <Trash2 size={15} />
                        </button>
                      </div>
                      {[{ label: 'Chiều đi', f: it.outbound },
                        ...(it.inbound ? [{ label: 'Chiều về', f: it.inbound }] : [])
                      ].map(({ label, f }) => (
                        <div className="cart-leg" key={f.ID_Chuyen_Bay}>
                          <div className="cart-leg-route">
                            <strong>{f.Ma_SB_di}</strong> <ArrowRight size={13} /> <strong>{f.Ma_SB_den}</strong>
                            <span className="cart-flightno">{f.Ten_hang} {f.Ma_hang}{f.So_hieu_chuyen_bay}</span>
                            <span className="cart-leg-label">{label}</span>
                          </div>
                          <div className="cart-leg-time">
                            {format(new Date(f.Gio_di), 'HH:mm dd/MM')} – {format(new Date(f.Gio_den), 'HH:mm')}
                            {' · '}{formatDuration(f.Thoi_gian_bay_phut)}
                          </div>
                        </div>
                      ))}
                      <div className="cart-pax-list">
                        {it.Hanh_khach.map((p, i) => (
                          <span key={i} className="cart-pax-chip"><UserRound size={12} /> {p.Ho_ten || `Khách ${i + 1}`}
                            {p.Ghe_di && <em className="cart-seat"> · {p.Ghe_di}{p.Ghe_ve ? `/${p.Ghe_ve}` : ''} · {p.Hang_di}{p.Hang_ve && p.Hang_ve !== p.Hang_di ? `/${p.Hang_ve}` : ''}</em>}
                          </span>
                        ))}
                      </div>
                      <div className="cart-item-total">
                        <span>Tạm tính</span><strong>{formatMoney(itemTotal(it))}</strong>
                      </div>
                    </div>
                  ))}
                </div>

                <aside className="card price-card">
                  <h3><CreditCard size={17} style={{ verticalAlign: '-3px' }} /> Thanh toán</h3>
                  {cart.map(it => (
                    <div className="summary-item" key={it.id}>
                      <span>{it.outbound.Ma_SB_di} → {it.outbound.Ma_SB_den}{it.inbound ? ' (khứ hồi)' : ''} × {it.passengers}</span>
                      <span>{formatMoney(itemTotal(it))}</span>
                    </div>
                  ))}
                  <div className="summary-item total-line">
                    <span>Tổng cộng</span>
                    <span style={{ color: 'var(--primary)' }}>{formatMoney(totalPrice)}</span>
                  </div>
                  {!customer && (
                    <p className="hint" style={{ margin: '0.6rem 0' }}>
                      <Info size={14} /> Bạn cần <strong>đăng nhập</strong> để thanh toán. Vé sẽ được lưu vào tài khoản.
                    </p>
                  )}
                  <button className="btn btn-primary" style={{ marginTop: '0.4rem' }}
                    onClick={cartCheckout} disabled={loading}>
                    {loading ? <><span className="spinner" /> Đang xử lý...</>
                      : customer ? <>Thanh toán tất cả</> : <><LogIn size={16} /> Đăng nhập & thanh toán</>}
                  </button>
                  <div className="secure-note">
                    <ShieldCheck size={14} /> Mỗi hành trình là một Transaction MySQL độc lập
                  </div>
                </aside>
              </div>
            )}
          </div>
        )}

        {/* ============ Vé của tôi ============ */}
        {view === 'tickets' && customer && <TicketsView onBack={() => setView('flow')} />}

        {/* ============ Trang đăng nhập / đăng ký (view riêng) ============ */}
        {view === 'login' && (
          <AuthView
            onBack={() => { setPendingCheckout(false); setView(prevView); }}
            onAuthed={onAuthed}
            hint={pendingCheckout ? 'Đăng nhập để thanh toán giỏ vé — vé sẽ được lưu vào tài khoản của bạn.' : undefined}
          />
        )}

        {/* ============ Bước 5: Thành công — vé boarding pass ============ */}
        {view === 'flow' && step === 5 && bookingResult && (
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
                    <div className="ticket-meta">{formatMoney(t.Gia_ve)}</div>
                  </div>
                  <div className="ticket-stub">
                    <span className="label">PNR</span>
                    <span className="pnr">{t.Ma_ve}</span>
                  </div>
                </div>
              ))}
            </div>

            <div style={{ marginTop: '2rem', display: 'flex', gap: '0.6rem', justifyContent: 'center' }}>
              <button className="btn btn-primary" style={{ width: 'auto' }}
                onClick={() => { setBookingResult(null); setStep(1); setView('flow'); }}>
                Đặt vé mới
              </button>
              <button className="btn btn-secondary" style={{ width: 'auto' }}
                onClick={() => { setBookingResult(null); setView('tickets'); }}>
                <TicketIcon size={16} /> Xem vé của tôi
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  );
}

export default App;
