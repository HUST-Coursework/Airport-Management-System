import { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import axios from 'axios';
import '../App.css';
import './admin.css';
import {
  Plane, PlaneTakeoff, CalendarClock, Users, Plus, Pencil, Trash2, X,
  RefreshCw, Filter, Download, Search, ShieldAlert, ListChecks,
  ArrowRight, Info, Lock, LogOut, UserRound, KeyRound, ChevronLeft, ChevronRight,
} from 'lucide-react';
import { format } from 'date-fns';

const API_BASE = 'http://localhost:8000/api';
const ADMIN = API_BASE + '/admin';
const TOKEN_KEY = 'vnair_admin_token';
const USER_KEY = 'vnair_admin_user';

// Axios riêng cho Admin: tự gắn Bearer token, tự đăng xuất khi token hết hạn (401).
const adminApi = axios.create();
adminApi.interceptors.request.use(cfg => {
  const t = localStorage.getItem(TOKEN_KEY);
  if (t) cfg.headers.Authorization = `Bearer ${t}`;
  return cfg;
});
adminApi.interceptors.response.use(
  res => res,
  err => {
    const isLogin = (err.config?.url || '').endsWith('/login');
    if (err.response?.status === 401 && !isLogin && localStorage.getItem(TOKEN_KEY)) {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
      window.dispatchEvent(new Event('admin-unauthorized'));
    }
    return Promise.reject(err);
  },
);

interface AdminUser { Ten_dang_nhap: string; Ho_ten: string | null; Vai_tro: string | null; }
interface LoginResponse extends AdminUser { token: string; }

interface Paginated<T> { items: T[]; total: number; page: number; limit: number; pages: number; }
const PAGE_SIZE = 10;

// ===== Types (khớp schemas.py phần Admin) =====
interface Airline { Ma_hang: string; Ten_hang: string; }
interface Airport { Ma_SB: string; Ten_SB: string; Thanh_pho: string; }

interface Aircraft {
  So_hieu: string;
  Model: string;
  Suc_chua: number;
  Trang_thai_may_bay: string | null;
  Ngay_bao_tri: string | null;
  Dung_tich_nhien_lieu: number | null;
  Ma_hang: string;
  Ten_hang: string | null;
  So_chuyen_bay: number;
}

interface FlightAdmin {
  ID_Chuyen_Bay: number;
  So_hieu_chuyen_bay: string | null;
  Gio_di: string;
  Gio_den: string;
  Trang_thai: string | null;
  So_hieu_may_bay: string;
  Model: string | null;
  Ten_hang: string | null;
  Ma_SB_di: string;
  Ma_SB_den: string;
  So_ve_da_ban: number;
}

interface ManifestPassenger {
  Ma_ve: string;
  Ho_ten: string;
  So_giay_to: string;
  Ngay_sinh: string | null;
  Quoc_tich: string | null;
  So_dien_thoai: string | null;
  Hang_ghe: string;
  Gia_ve: number;
  Trang_thai: string | null;
}

interface Manifest {
  ID_Chuyen_Bay: number;
  So_hieu_chuyen_bay: string | null;
  Tuyen: string;
  Gio_di: string;
  Gio_den: string;
  So_khach: number;
  Hanh_khach: ManifestPassenger[];
}

const AIRCRAFT_STATUSES = ['Sẵn sàng', 'Bảo trì', 'Ngừng khai thác'];
const FLIGHT_STATUSES = ['Scheduled', 'Đúng giờ', 'Delayed', 'Hủy'];

// ===== Helpers =====
const formatMoney = (n: number) =>
  new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(n);

const fmtDateTime = (iso: string) => format(new Date(iso), 'HH:mm · dd/MM/yyyy');
const fmtDate = (iso: string | null) => (iso ? format(new Date(iso), 'dd/MM/yyyy') : '—');

const normalize = (s: string) =>
  s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

// Giá vé tiêu chuẩn suy ra từ thời lượng bay (khớp công thức calc_price ở backend)
const previewFare = (gioDi: string, gioDen: string) => {
  const mins = Math.max(
    Math.floor((new Date(gioDen).getTime() - new Date(gioDi).getTime()) / 60000), 0);
  const base = 590_000 + mins * 8_000;
  const round = (x: number) => Math.round(x / 1000) * 1000;
  return { Economy: round(base), Business: round(base * 2.5), mins };
};

const statusClass = (s: string | null) => {
  const v = normalize(s || '');
  if (v.includes('san sang') || v.includes('dung gio') || v.includes('scheduled')) return 'ok';
  if (v.includes('huy') || v.includes('cancel') || v.includes('ngung')) return 'danger';
  return 'warn';
};

const apiError = (err: unknown, fallback: string) => {
  const e = err as { response?: { data?: { detail?: string } } };
  return e.response?.data?.detail || fallback;
};

// ===== Combo: ô chọn có tìm kiếm (dùng cho sân bay & máy bay) =====
interface ComboItem { value: string; label: string; sub?: string; }

function Combo({ label, items, value, placeholder, onChange, disabled }: {
  label: string;
  items: ComboItem[];
  value: string;
  placeholder: string;
  onChange: (v: string) => void;
  disabled?: boolean;
}) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const selected = items.find(i => i.value === value) ?? null;

  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, []);

  const results = useMemo(() => {
    const q = normalize(query.trim());
    if (!q) return items.slice(0, 50);
    return items
      .filter(i => normalize(i.value + ' ' + i.label + ' ' + (i.sub || '')).includes(q))
      .slice(0, 30);
  }, [items, query]);

  return (
    <div className="form-group combo" ref={wrapRef}>
      <label>{label}</label>
      <input
        className="form-control"
        placeholder={placeholder}
        disabled={disabled}
        value={open ? query : selected ? selected.label : ''}
        onFocus={() => { setOpen(true); setQuery(''); }}
        onChange={e => setQuery(e.target.value)}
      />
      {open && !disabled && (
        <div className="combo-dropdown">
          {results.length === 0
            ? <div className="combo-empty">Không có kết quả cho "{query}"</div>
            : results.map(i => (
              <div
                key={i.value}
                className={'combo-item' + (i.value === value ? ' active' : '')}
                onMouseDown={e => { e.preventDefault(); onChange(i.value); setOpen(false); }}
              >
                <span className="combo-code">{i.value}</span>
                <span className="combo-label">{i.label}</span>
                {i.sub && <span className="combo-sub">{i.sub}</span>}
              </div>
            ))}
        </div>
      )}
    </div>
  );
}

// ===== Form Máy bay (tạo / sửa) =====
const emptyAircraft = () => ({
  So_hieu: '', Model: '', Suc_chua: 150, Ma_hang: '',
  Trang_thai_may_bay: 'Sẵn sàng', Ngay_bao_tri: '', Dung_tich_nhien_lieu: '',
});

function AircraftForm({ airlines, editing, onClose, onSaved }: {
  airlines: Airline[];
  editing: Aircraft | null;
  onClose: () => void;
  onSaved: (msg: string) => void;
}) {
  const [form, setForm] = useState(() => editing ? {
    So_hieu: editing.So_hieu,
    Model: editing.Model,
    Suc_chua: editing.Suc_chua,
    Ma_hang: editing.Ma_hang,
    Trang_thai_may_bay: editing.Trang_thai_may_bay || 'Sẵn sàng',
    Ngay_bao_tri: editing.Ngay_bao_tri || '',
    Dung_tich_nhien_lieu: editing.Dung_tich_nhien_lieu?.toString() || '',
  } : emptyAircraft());
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.Ma_hang) { setError('Hãy chọn hãng hàng không'); return; }
    setError(''); setSaving(true);
    const body = {
      Model: form.Model,
      Suc_chua: Number(form.Suc_chua),
      Ma_hang: form.Ma_hang,
      Trang_thai_may_bay: form.Trang_thai_may_bay,
      Ngay_bao_tri: form.Ngay_bao_tri || null,
      Dung_tich_nhien_lieu: form.Dung_tich_nhien_lieu ? Number(form.Dung_tich_nhien_lieu) : null,
    };
    try {
      if (editing) {
        await adminApi.put(`${ADMIN}/aircraft/${editing.So_hieu}`, body);
        onSaved(`Đã cập nhật máy bay ${editing.So_hieu}`);
      } else {
        await adminApi.post(`${ADMIN}/aircraft`, { ...body, So_hieu: form.So_hieu });
        onSaved(`Đã thêm máy bay ${form.So_hieu}`);
      }
    } catch (err) {
      setError(apiError(err, 'Lưu máy bay thất bại'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal title={editing ? `Sửa máy bay ${editing.So_hieu}` : 'Thêm máy bay mới'} onClose={onClose}>
      <form onSubmit={submit}>
        {error && <div className="error-message">{error}</div>}
        <div className="row">
          <div className="col form-group">
            <label>Số hiệu (Tail Number)</label>
            <input className="form-control" required disabled={!!editing}
              value={form.So_hieu}
              onChange={e => setForm({ ...form, So_hieu: e.target.value.toUpperCase() })} />
          </div>
          <div className="col form-group">
            <label>Hãng hàng không</label>
            <select className="form-control" required value={form.Ma_hang}
              onChange={e => setForm({ ...form, Ma_hang: e.target.value })}>
              <option value="">— Chọn hãng —</option>
              {airlines.map(a => <option key={a.Ma_hang} value={a.Ma_hang}>{a.Ten_hang}</option>)}
            </select>
          </div>
        </div>
        <div className="row">
          <div className="col form-group">
            <label>Dòng máy bay (Model)</label>
            <input className="form-control" required value={form.Model}
              onChange={e => setForm({ ...form, Model: e.target.value })} />
          </div>
          <div className="col form-group">
            <label>Sức chứa (ghế)</label>
            <input type="number" className="form-control" required min={1}
              value={form.Suc_chua}
              onChange={e => setForm({ ...form, Suc_chua: Number(e.target.value) })} />
          </div>
        </div>
        <div className="row">
          <div className="col form-group">
            <label>Trạng thái</label>
            <select className="form-control" value={form.Trang_thai_may_bay}
              onChange={e => setForm({ ...form, Trang_thai_may_bay: e.target.value })}>
              {AIRCRAFT_STATUSES.map(s => <option key={s}>{s}</option>)}
            </select>
          </div>
          <div className="col form-group">
            <label>Ngày bảo trì gần nhất</label>
            <input type="date" className="form-control" value={form.Ngay_bao_tri}
              onChange={e => setForm({ ...form, Ngay_bao_tri: e.target.value })} />
          </div>
        </div>
        <p className="hint"><Info size={14} /> Đặc tả ghi “sức chứa chia Economy/Business”, nhưng bảng MAY_BAY chỉ có một cột <strong>Suc_chua</strong> tổng — nên dùng một con số tổng.</p>
        <div className="row" style={{ marginTop: '0.5rem' }}>
          <button type="button" className="btn btn-secondary col" onClick={onClose}>Hủy</button>
          <button type="submit" className="btn btn-primary col" disabled={saving}>
            {saving ? <><span className="spinner" /> Đang lưu...</> : 'Lưu máy bay'}
          </button>
        </div>
      </form>
    </Modal>
  );
}

// ===== Form Chuyến bay (tạo / sửa) =====
function FlightForm({ aircraft, airports, editing, onClose, onSaved }: {
  aircraft: Aircraft[];
  airports: Airport[];
  editing: FlightAdmin | null;
  onClose: () => void;
  onSaved: (msg: string) => void;
}) {
  const toLocal = (iso: string) => format(new Date(iso), "yyyy-MM-dd'T'HH:mm");
  const [form, setForm] = useState(() => editing ? {
    So_hieu_chuyen_bay: editing.So_hieu_chuyen_bay || '',
    So_hieu_may_bay: editing.So_hieu_may_bay,
    Ma_SB_di: editing.Ma_SB_di,
    Ma_SB_den: editing.Ma_SB_den,
    Gio_di: toLocal(editing.Gio_di),
    Gio_den: toLocal(editing.Gio_den),
  } : {
    So_hieu_chuyen_bay: '', So_hieu_may_bay: '', Ma_SB_di: '', Ma_SB_den: '',
    Gio_di: '', Gio_den: '',
  });
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  // Chỉ hiện máy bay khả dụng cho chuyến mới; khi sửa, vẫn cho giữ máy bay hiện tại
  const aircraftItems: ComboItem[] = useMemo(() =>
    aircraft
      .filter(a => a.Trang_thai_may_bay === 'Sẵn sàng' || a.So_hieu === editing?.So_hieu_may_bay)
      .map(a => ({ value: a.So_hieu, label: `${a.So_hieu} — ${a.Model}`, sub: a.Ten_hang || '' })),
    [aircraft, editing]);

  const airportItems: ComboItem[] = useMemo(() =>
    airports.map(a => ({ value: a.Ma_SB, label: `${a.Thanh_pho} (${a.Ma_SB})`, sub: a.Ten_SB })),
    [airports]);

  const fare = form.Gio_di && form.Gio_den && new Date(form.Gio_den) > new Date(form.Gio_di)
    ? previewFare(form.Gio_di, form.Gio_den) : null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.So_hieu_may_bay) { setError('Hãy chọn máy bay'); return; }
    if (!form.Ma_SB_di || !form.Ma_SB_den) { setError('Hãy chọn điểm đi và điểm đến'); return; }
    if (form.Ma_SB_di === form.Ma_SB_den) { setError('Điểm đi và điểm đến không được trùng nhau'); return; }
    setError(''); setSaving(true);
    const body = {
      So_hieu_chuyen_bay: form.So_hieu_chuyen_bay,
      So_hieu_may_bay: form.So_hieu_may_bay,
      Ma_SB_di: form.Ma_SB_di,
      Ma_SB_den: form.Ma_SB_den,
      Gio_di: form.Gio_di,
      Gio_den: form.Gio_den,
    };
    try {
      if (editing) {
        await adminApi.put(`${ADMIN}/flights/${editing.ID_Chuyen_Bay}`, body);
        onSaved(`Đã cập nhật chuyến bay #${editing.ID_Chuyen_Bay}`);
      } else {
        await adminApi.post(`${ADMIN}/flights`, body);
        onSaved(`Đã tạo chuyến bay ${form.So_hieu_chuyen_bay}`);
      }
    } catch (err) {
      setError(apiError(err, 'Lưu chuyến bay thất bại'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal title={editing ? `Sửa chuyến bay #${editing.ID_Chuyen_Bay}` : 'Tạo chuyến bay mới'} onClose={onClose} wide>
      <form onSubmit={submit}>
        {error && <div className="error-message">{error}</div>}
        <div className="row">
          <div className="col form-group">
            <label>Số hiệu chuyến bay</label>
            <input className="form-control" required placeholder="VD: 1234"
              value={form.So_hieu_chuyen_bay}
              onChange={e => setForm({ ...form, So_hieu_chuyen_bay: e.target.value.toUpperCase() })} />
          </div>
          <div className="col">
            <Combo label="Máy bay (chỉ hiện khả dụng)" items={aircraftItems}
              value={form.So_hieu_may_bay} placeholder="Gõ số hiệu hoặc model"
              onChange={v => setForm({ ...form, So_hieu_may_bay: v })} />
          </div>
        </div>
        <div className="row">
          <div className="col">
            <Combo label="Điểm đi" items={airportItems} value={form.Ma_SB_di}
              placeholder="Gõ thành phố / mã sân bay"
              onChange={v => setForm({ ...form, Ma_SB_di: v })} />
          </div>
          <div className="col">
            <Combo label="Điểm đến" items={airportItems} value={form.Ma_SB_den}
              placeholder="Gõ thành phố / mã sân bay"
              onChange={v => setForm({ ...form, Ma_SB_den: v })} />
          </div>
        </div>
        <div className="row">
          <div className="col form-group">
            <label>Giờ khởi hành</label>
            <input type="datetime-local" className="form-control" required
              value={form.Gio_di}
              onChange={e => setForm({ ...form, Gio_di: e.target.value })} />
          </div>
          <div className="col form-group">
            <label>Giờ hạ cánh dự kiến</label>
            <input type="datetime-local" className="form-control" required
              min={form.Gio_di || undefined}
              value={form.Gio_den}
              onChange={e => setForm({ ...form, Gio_den: e.target.value })} />
          </div>
        </div>
        {fare && (
          <div className="fare-preview">
            <span><Info size={14} /> Giá vé tiêu chuẩn (tự suy ra từ {Math.floor(fare.mins / 60)}g{String(fare.mins % 60).padStart(2, '0')} bay):</span>
            <strong>Economy {formatMoney(fare.Economy)}</strong>
            <strong>Business {formatMoney(fare.Business)}</strong>
          </div>
        )}
        <div className="row" style={{ marginTop: '0.5rem' }}>
          <button type="button" className="btn btn-secondary col" onClick={onClose}>Hủy</button>
          <button type="submit" className="btn btn-primary col" disabled={saving}>
            {saving ? <><span className="spinner" /> Đang lưu...</> : (editing ? 'Lưu thay đổi' : 'Tạo chuyến bay')}
          </button>
        </div>
      </form>
    </Modal>
  );
}

// ===== Modal chung =====
function Modal({ title, onClose, children, wide }: {
  title: string; onClose: () => void; children: React.ReactNode; wide?: boolean;
}) {
  return (
    <div className="modal-overlay" onMouseDown={onClose}>
      <div className={'modal-box' + (wide ? ' wide' : '')} onMouseDown={e => e.stopPropagation()}>
        <div className="modal-head">
          <h3>{title}</h3>
          <button className="icon-btn" onClick={onClose}><X size={18} /></button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

// ===== Manifest (danh sách hành khách) =====
function ManifestModal({ flight, onClose }: { flight: FlightAdmin; onClose: () => void; }) {
  const [data, setData] = useState<Manifest | null>(null);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');

  useEffect(() => {
    adminApi.get<Manifest>(`${ADMIN}/flights/${flight.ID_Chuyen_Bay}/manifest`)
      .then(res => setData(res.data))
      .catch(err => setError(apiError(err, 'Không tải được danh sách hành khách')));
  }, [flight.ID_Chuyen_Bay]);

  const filtered = useMemo(() => {
    if (!data) return [];
    const k = normalize(q.trim());
    if (!k) return data.Hanh_khach;
    return data.Hanh_khach.filter(p =>
      normalize(`${p.Ho_ten} ${p.So_giay_to} ${p.Ma_ve} ${p.Quoc_tich || ''}`).includes(k));
  }, [data, q]);

  const exportCsv = () => {
    if (!data) return;
    const head = ['Ma_ve', 'Ho_ten', 'So_giay_to', 'Ngay_sinh', 'Quoc_tich', 'So_dien_thoai', 'Hang_ghe', 'Gia_ve', 'Trang_thai'];
    const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const rows = data.Hanh_khach.map(p =>
      [p.Ma_ve, p.Ho_ten, p.So_giay_to, p.Ngay_sinh, p.Quoc_tich, p.So_dien_thoai, p.Hang_ghe, p.Gia_ve, p.Trang_thai]
        .map(esc).join(','));
    const csv = '﻿' + [head.join(','), ...rows].join('\r\n'); // BOM để Excel đọc tiếng Việt
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `manifest_${flight.So_hieu_chuyen_bay || flight.ID_Chuyen_Bay}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <Modal
      title={`Danh sách hành khách · Chuyến ${flight.So_hieu_chuyen_bay || flight.ID_Chuyen_Bay}`}
      onClose={onClose} wide
    >
      {error && <div className="error-message">{error}</div>}
      {!data ? <div className="muted"><span className="spinner" /> Đang tải...</div> : (
        <>
          <div className="manifest-bar">
            <div className="manifest-route">
              <PlaneTakeoff size={15} /> {data.Tuyen} · {fmtDateTime(data.Gio_di)} ·
              <strong> {data.So_khach} khách</strong>
            </div>
            <div className="manifest-actions">
              <div className="search-box">
                <Search size={14} />
                <input placeholder="Tìm tên / giấy tờ / mã vé" value={q}
                  onChange={e => setQ(e.target.value)} />
              </div>
              <button className="btn btn-secondary" onClick={exportCsv} disabled={data.So_khach === 0}>
                <Download size={15} /> Xuất CSV
              </button>
            </div>
          </div>
          {data.So_khach === 0 ? (
            <div className="empty-state card"><Users size={40} />
              <div>Chưa có hành khách nào mua vé cho chuyến này.</div>
            </div>
          ) : (
            <div className="table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Mã vé (PNR)</th><th>Họ tên</th><th>Giấy tờ</th><th>Ngày sinh</th>
                    <th>Quốc tịch</th><th>Hạng ghế</th><th>Giá vé</th><th>Trạng thái</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map(p => (
                    <tr key={p.Ma_ve}>
                      <td className="mono">{p.Ma_ve}</td>
                      <td><strong>{p.Ho_ten}</strong></td>
                      <td className="mono">{p.So_giay_to}</td>
                      <td>{fmtDate(p.Ngay_sinh)}</td>
                      <td>{p.Quoc_tich || '—'}</td>
                      <td>{p.Hang_ghe}</td>
                      <td>{formatMoney(p.Gia_ve)}</td>
                      <td><span className={'badge ' + statusClass(p.Trang_thai)}>{p.Trang_thai || '—'}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filtered.length === 0 && <div className="muted" style={{ padding: '1rem' }}>Không khớp từ khóa.</div>}
            </div>
          )}
        </>
      )}
    </Modal>
  );
}

// ===== Bộ điều hướng phân trang =====
function Pagination({ page, pages, total, limit, onPage }: {
  page: number; pages: number; total: number; limit: number; onPage: (p: number) => void;
}) {
  if (total === 0) return null;
  const from = (page - 1) * limit + 1;
  const to = Math.min(page * limit, total);

  // Cửa sổ tối đa 2 số trang quanh trang hiện tại
  const start = Math.max(1, page - 2);
  const end = Math.min(pages, page + 2);
  const nums: number[] = [];
  for (let i = start; i <= end; i++) nums.push(i);

  return (
    <div className="pagination">
      <span className="page-info">Hiển thị <strong>{from}–{to}</strong> / {total}</span>
      <div className="page-btns">
        <button className="page-btn" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft size={15} /> Trước
        </button>
        {start > 1 && <>
          <button className="page-btn" onClick={() => onPage(1)}>1</button>
          {start > 2 && <span className="page-ellipsis">…</span>}
        </>}
        {nums.map(n => (
          <button key={n} className={'page-btn' + (n === page ? ' active' : '')} onClick={() => onPage(n)}>{n}</button>
        ))}
        {end < pages && <>
          {end < pages - 1 && <span className="page-ellipsis">…</span>}
          <button className="page-btn" onClick={() => onPage(pages)}>{pages}</button>
        </>}
        <button className="page-btn" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Sau <ChevronRight size={15} />
        </button>
      </div>
    </div>
  );
}

// ===== Màn hình đăng nhập =====
function AdminLogin({ onLoggedIn }: { onLoggedIn: (user: AdminUser) => void }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(''); setLoading(true);
    try {
      const res = await adminApi.post<LoginResponse>(`${ADMIN}/login`, {
        Ten_dang_nhap: username,
        Mat_khau: password,
      });
      const { token, ...user } = res.data;
      localStorage.setItem(TOKEN_KEY, token);
      localStorage.setItem(USER_KEY, JSON.stringify(user));
      onLoggedIn(user);
    } catch (err) {
      setError(apiError(err, 'Đăng nhập thất bại'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <header className="hero admin-hero">
        <h1><ShieldAlert size={28} /> VNAir Admin</h1>
        <p>Khu vực Quản trị · Yêu cầu đăng nhập</p>
      </header>

      {/* Popup đăng nhập (không đóng được — bắt buộc đăng nhập mới vào) */}
      <div className="modal-overlay login-overlay">
        <div className="modal-box login-modal">
          <div className="modal-body">
            <div className="login-icon"><Lock size={26} /></div>
            <h2 style={{ textAlign: 'center', margin: '0 0 0.2rem' }}>Đăng nhập Quản trị</h2>
            <p className="muted" style={{ textAlign: 'center', marginTop: 0 }}>
              Vui lòng đăng nhập để quản lý lịch trình & máy bay.
            </p>
            <form onSubmit={submit}>
              {error && <div className="error-message">{error}</div>}
              <div className="form-group">
                <label><UserRound size={15} /> Tên đăng nhập</label>
                <input className="form-control" required autoFocus value={username}
                  onChange={e => setUsername(e.target.value)} placeholder="admin" />
              </div>
              <div className="form-group">
                <label><KeyRound size={15} /> Mật khẩu</label>
                <input type="password" className="form-control" required value={password}
                  onChange={e => setPassword(e.target.value)} placeholder="••••••••" />
              </div>
              <button type="submit" className="btn btn-primary" disabled={loading} style={{ width: '100%' }}>
                {loading ? <><span className="spinner" /> Đang đăng nhập...</> : <>Đăng nhập</>}
              </button>
            </form>
            <p className="hint" style={{ marginTop: '1rem' }}>
              <Info size={14} /> Tài khoản mặc định: <strong>admin</strong> / <strong>admin123</strong> (đổi mật khẩu trong bảng QUAN_TRI_VIEN).
            </p>
          </div>
        </div>
      </div>
    </>
  );
}

// ===== App Quản trị (bọc xác thực) =====
export default function AdminApp() {
  const [user, setUser] = useState<AdminUser | null>(() => {
    const raw = localStorage.getItem(USER_KEY);
    return localStorage.getItem(TOKEN_KEY) && raw ? JSON.parse(raw) as AdminUser : null;
  });

  useEffect(() => {
    const onUnauth = () => setUser(null);
    window.addEventListener('admin-unauthorized', onUnauth);
    return () => window.removeEventListener('admin-unauthorized', onUnauth);
  }, []);

  const logout = () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    setUser(null);
  };

  if (!user) return <AdminLogin onLoggedIn={setUser} />;
  return <Dashboard user={user} onLogout={logout} />;
}

// ===== Dashboard (sau khi đăng nhập) =====
type Tab = 'aircraft' | 'flights';

function Dashboard({ user, onLogout }: { user: AdminUser; onLogout: () => void }) {
  const [tab, setTab] = useState<Tab>('flights');
  const [airlines, setAirlines] = useState<Airline[]>([]);
  const [airports, setAirports] = useState<Airport[]>([]);
  const [aircraft, setAircraft] = useState<Aircraft[]>([]);
  const [flights, setFlights] = useState<FlightAdmin[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(false);

  // Bộ lọc
  const [acAirline, setAcAirline] = useState('');
  const [acAvailable, setAcAvailable] = useState(false);
  const [flAirline, setFlAirline] = useState('');
  const [flUpcoming, setFlUpcoming] = useState(true);
  const [flFrom, setFlFrom] = useState('');
  const [flDep, setFlDep] = useState('');   // sân bay đi
  const [flArr, setFlArr] = useState('');   // sân bay đến
  const [flSearchInput, setFlSearchInput] = useState('');  // ô gõ (chưa debounce)
  const [flSearch, setFlSearch] = useState('');             // từ khóa đã debounce → gửi API

  // Phân trang
  const [acPage, setAcPage] = useState(1);
  const [acMeta, setAcMeta] = useState({ total: 0, pages: 1 });
  const [flPage, setFlPage] = useState(1);
  const [flMeta, setFlMeta] = useState({ total: 0, pages: 1 });

  // Modal state
  const [aircraftForm, setAircraftForm] = useState<{ editing: Aircraft | null } | null>(null);
  const [flightForm, setFlightForm] = useState<{ editing: FlightAdmin | null } | null>(null);
  const [manifestFor, setManifestFor] = useState<FlightAdmin | null>(null);

  const flash = (msg: string) => { setNotice(msg); setTimeout(() => setNotice(''), 4000); };

  const loadAircraft = useCallback(async () => {
    setLoading(true);
    try {
      const params: Record<string, string | number | boolean> = { page: acPage, limit: PAGE_SIZE };
      if (acAirline) params.airline = acAirline;
      if (acAvailable) params.available_only = true;
      const res = await adminApi.get<Paginated<Aircraft>>(`${ADMIN}/aircraft`, { params });
      setAircraft(res.data.items);
      setAcMeta({ total: res.data.total, pages: res.data.pages });
      setError('');
    } catch (err) {
      setError(apiError(err, 'Không tải được danh sách máy bay. Kiểm tra Backend (cổng 8000) & MySQL.'));
    } finally { setLoading(false); }
  }, [acAirline, acAvailable, acPage]);

  const loadFlights = useCallback(async () => {
    setLoading(true);
    try {
      const params: Record<string, string | number | boolean> = { page: flPage, limit: PAGE_SIZE };
      if (flAirline) params.airline = flAirline;
      if (flUpcoming) params.upcoming_only = true;
      if (flFrom) params.from_date = flFrom;
      if (flDep) params.dep = flDep;
      if (flArr) params.arr = flArr;
      if (flSearch) params.search = flSearch;
      const res = await adminApi.get<Paginated<FlightAdmin>>(`${ADMIN}/flights`, { params });
      setFlights(res.data.items);
      setFlMeta({ total: res.data.total, pages: res.data.pages });
      setError('');
    } catch (err) {
      setError(apiError(err, 'Không tải được lịch chuyến bay. Kiểm tra Backend (cổng 8000) & MySQL.'));
    } finally { setLoading(false); }
  }, [flAirline, flUpcoming, flFrom, flDep, flArr, flSearch, flPage]);

  // Debounce ô tìm kiếm chuyến bay → đổi flSearch sau 350ms, reset về trang 1
  useEffect(() => {
    const id = setTimeout(() => {
      setFlSearch(flSearchInput.trim());
      setFlPage(1);
    }, 350);
    return () => clearTimeout(id);
  }, [flSearchInput]);

  useEffect(() => {
    adminApi.get<Airline[]>(`${ADMIN}/airlines`).then(r => setAirlines(r.data)).catch(() => {});
    adminApi.get<Airport[]>(`${API_BASE}/airports`).then(r => setAirports(r.data)).catch(() => {});
  }, []);

  useEffect(() => { if (tab === 'aircraft') loadAircraft(); }, [tab, loadAircraft]);
  useEffect(() => { if (tab === 'flights') loadFlights(); }, [tab, loadFlights]);

  const deleteAircraft = async (a: Aircraft) => {
    if (!window.confirm(`Xóa máy bay ${a.So_hieu}?`)) return;
    try {
      await adminApi.delete(`${ADMIN}/aircraft/${a.So_hieu}`);
      flash(`Đã xóa máy bay ${a.So_hieu}`);
      // Nếu vừa xóa bản ghi cuối của trang (>1) thì lùi 1 trang, ngược lại tải lại.
      if (aircraft.length === 1 && acPage > 1) setAcPage(p => p - 1);
      else loadAircraft();
    } catch (err) { setError(apiError(err, 'Không thể xóa máy bay')); }
  };

  const changeAircraftStatus = async (a: Aircraft, status: string) => {
    try {
      await adminApi.put(`${ADMIN}/aircraft/${a.So_hieu}`, { Trang_thai_may_bay: status });
      flash(`Máy bay ${a.So_hieu} → ${status}`);
      loadAircraft();
    } catch (err) { setError(apiError(err, 'Không đổi được trạng thái')); }
  };

  const deleteFlight = async (f: FlightAdmin) => {
    if (!window.confirm(`Xóa chuyến bay #${f.ID_Chuyen_Bay}?`)) return;
    try {
      await adminApi.delete(`${ADMIN}/flights/${f.ID_Chuyen_Bay}`);
      flash(`Đã xóa chuyến bay #${f.ID_Chuyen_Bay}`);
      if (flights.length === 1 && flPage > 1) setFlPage(p => p - 1);
      else loadFlights();
    } catch (err) { setError(apiError(err, 'Không thể xóa chuyến bay')); }
  };

  const changeFlightStatus = async (f: FlightAdmin, status: string) => {
    try {
      await adminApi.patch(`${ADMIN}/flights/${f.ID_Chuyen_Bay}/status`, { Trang_thai: status });
      flash(`Chuyến #${f.ID_Chuyen_Bay} → ${status}`);
      loadFlights();
    } catch (err) { setError(apiError(err, 'Không đổi được trạng thái')); }
  };

  return (
    <>
      <header className="hero admin-hero">
        <div className="admin-userbar">
          <span className="admin-userchip">
            <UserRound size={15} /> {user.Ho_ten || user.Ten_dang_nhap}
            {user.Vai_tro && <em>· {user.Vai_tro}</em>}
          </span>
          <button className="logout-btn" onClick={onLogout}><LogOut size={15} /> Đăng xuất</button>
        </div>
        <h1><ShieldAlert size={28} /> VNAir Admin</h1>
        <p>Quản lý Lịch trình & Máy bay · Kết nối trực tiếp MySQL</p>
      </header>

      <div className="app-container admin-container">
        <div className="admin-tabs">
          <button className={tab === 'flights' ? 'tab active' : 'tab'} onClick={() => setTab('flights')}>
            <CalendarClock size={16} /> Lịch chuyến bay
          </button>
          <button className={tab === 'aircraft' ? 'tab active' : 'tab'} onClick={() => setTab('aircraft')}>
            <Plane size={16} /> Danh mục máy bay
          </button>
        </div>

        {notice && <div className="success-message">{notice}</div>}
        {error && <div className="error-message">{error}</div>}

        {/* ====== TAB: Lịch chuyến bay ====== */}
        {tab === 'flights' && (
          <div className="card">
            <div className="filterbar">
              <div className="filterbar-top">
                <div className="search-box grow">
                  <Search size={15} />
                  <input placeholder="Tìm số hiệu / tuyến / máy bay / hãng"
                    value={flSearchInput} onChange={e => setFlSearchInput(e.target.value)} />
                  {flSearchInput && (
                    <button className="search-clear" title="Xóa"
                      onClick={() => setFlSearchInput('')}><X size={14} /></button>
                  )}
                </div>
                <button className="icon-btn" onClick={loadFlights} title="Tải lại"><RefreshCw size={15} /></button>
                <button className="btn btn-primary sm" onClick={() => setFlightForm({ editing: null })}>
                  <Plus size={16} /> Tạo chuyến bay
                </button>
              </div>

              <div className="filterbar-fields">
                <div className="fld">
                  <label>Hãng</label>
                  <select className="form-control sm" value={flAirline}
                    onChange={e => { setFlAirline(e.target.value); setFlPage(1); }}>
                    <option value="">Tất cả hãng</option>
                    {airlines.map(a => <option key={a.Ma_hang} value={a.Ma_hang}>{a.Ten_hang}</option>)}
                  </select>
                </div>

                <div className="fld route-fld">
                  <label>Tuyến bay</label>
                  <div className="route-pair">
                    <select className="form-control sm" value={flDep} title="Sân bay đi"
                      onChange={e => { setFlDep(e.target.value); setFlPage(1); }}>
                      <option value="">Đi: tất cả</option>
                      {airports.map(a => <option key={a.Ma_SB} value={a.Ma_SB}>{a.Ma_SB} · {a.Thanh_pho}</option>)}
                    </select>
                    <ArrowRight size={15} className="route-arrow" />
                    <select className="form-control sm" value={flArr} title="Sân bay đến"
                      onChange={e => { setFlArr(e.target.value); setFlPage(1); }}>
                      <option value="">Đến: tất cả</option>
                      {airports.map(a => <option key={a.Ma_SB} value={a.Ma_SB}>{a.Ma_SB} · {a.Thanh_pho}</option>)}
                    </select>
                  </div>
                </div>

                <div className="fld">
                  <label>Từ ngày</label>
                  <input type="date" className="form-control sm" value={flFrom}
                    onChange={e => { setFlFrom(e.target.value); setFlPage(1); }} />
                </div>

                <div className="fld">
                  <label>&nbsp;</label>
                  <label className={flUpcoming ? 'chip selected' : 'chip'}>
                    <input type="checkbox" checked={flUpcoming}
                      onChange={() => { setFlUpcoming(v => !v); setFlPage(1); }} />
                    Chỉ chuyến sắp tới
                  </label>
                </div>

                {(flAirline || flDep || flArr || flFrom || flSearchInput) && (
                  <div className="fld">
                    <label>&nbsp;</label>
                    <button className="btn-reset" onClick={() => {
                      setFlAirline(''); setFlDep(''); setFlArr(''); setFlFrom('');
                      setFlSearchInput(''); setFlPage(1);
                    }}><X size={14} /> Xóa lọc</button>
                  </div>
                )}
              </div>
            </div>

            <p className="result-count">{loading ? 'Đang tải...' : <>Có <strong>{flMeta.total}</strong> chuyến bay{flSearch && <> khớp “{flSearch}”</>}</>}</p>

            <div className="table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Số hiệu</th><th>Hãng / Máy bay</th><th>Hành trình</th>
                    <th>Khởi hành</th><th>Hạ cánh</th><th>Vé</th><th>Trạng thái</th><th></th>
                  </tr>
                </thead>
                <tbody>
                  {flights.map(f => (
                    <tr key={f.ID_Chuyen_Bay}>
                      <td className="mono"><strong>{f.So_hieu_chuyen_bay || `#${f.ID_Chuyen_Bay}`}</strong></td>
                      <td>{f.Ten_hang}<div className="sub">{f.So_hieu_may_bay} · {f.Model}</div></td>
                      <td className="nowrap">{f.Ma_SB_di} <ArrowRight size={12} /> {f.Ma_SB_den}</td>
                      <td className="nowrap">{fmtDateTime(f.Gio_di)}</td>
                      <td className="nowrap">{fmtDateTime(f.Gio_den)}</td>
                      <td>{f.So_ve_da_ban > 0
                        ? <span className="badge ok">{f.So_ve_da_ban}</span>
                        : <span className="badge">0</span>}</td>
                      <td>
                        <select className={'status-select ' + statusClass(f.Trang_thai)}
                          value={f.Trang_thai || ''}
                          onChange={e => changeFlightStatus(f, e.target.value)}>
                          {!FLIGHT_STATUSES.includes(f.Trang_thai || '') && f.Trang_thai &&
                            <option value={f.Trang_thai}>{f.Trang_thai}</option>}
                          {FLIGHT_STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
                        </select>
                      </td>
                      <td className="actions">
                        <button className="icon-btn" title="Danh sách hành khách"
                          onClick={() => setManifestFor(f)}><ListChecks size={16} /></button>
                        <button className="icon-btn" title="Sửa"
                          onClick={() => setFlightForm({ editing: f })}><Pencil size={15} /></button>
                        <button className="icon-btn danger" title="Xóa"
                          onClick={() => deleteFlight(f)} disabled={f.So_ve_da_ban > 0}><Trash2 size={15} /></button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!loading && flights.length === 0 &&
                <div className="muted" style={{ padding: '1.2rem' }}>Không có chuyến bay nào khớp bộ lọc.</div>}
            </div>

            <Pagination page={flPage} pages={flMeta.pages} total={flMeta.total} limit={PAGE_SIZE} onPage={setFlPage} />
          </div>
        )}

        {/* ====== TAB: Máy bay ====== */}
        {tab === 'aircraft' && (
          <div className="card">
            <div className="toolbar">
              <div className="toolbar-filters">
                <span className="filter-label"><Filter size={14} /> Lọc:</span>
                <select className="form-control sm" value={acAirline}
                  onChange={e => { setAcAirline(e.target.value); setAcPage(1); }}>
                  <option value="">Tất cả hãng</option>
                  {airlines.map(a => <option key={a.Ma_hang} value={a.Ma_hang}>{a.Ten_hang}</option>)}
                </select>
                <label className={acAvailable ? 'chip selected' : 'chip'}>
                  <input type="checkbox" checked={acAvailable}
                    onChange={() => { setAcAvailable(v => !v); setAcPage(1); }} />
                  Chỉ máy bay khả dụng
                </label>
                <button className="icon-btn" onClick={loadAircraft} title="Tải lại"><RefreshCw size={15} /></button>
              </div>
              <button className="btn btn-primary sm" onClick={() => setAircraftForm({ editing: null })}>
                <Plus size={16} /> Thêm máy bay
              </button>
            </div>

            <p className="result-count">{loading ? 'Đang tải...' : <>Có <strong>{acMeta.total}</strong> máy bay</>}</p>

            <div className="table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Số hiệu</th><th>Model</th><th>Hãng</th><th>Sức chứa</th>
                    <th>Bảo trì</th><th>Số chuyến</th><th>Trạng thái</th><th></th>
                  </tr>
                </thead>
                <tbody>
                  {aircraft.map(a => (
                    <tr key={a.So_hieu}>
                      <td className="mono"><strong>{a.So_hieu}</strong></td>
                      <td>{a.Model}</td>
                      <td>{a.Ten_hang}</td>
                      <td>{a.Suc_chua}</td>
                      <td>{fmtDate(a.Ngay_bao_tri)}</td>
                      <td>{a.So_chuyen_bay > 0
                        ? <span className="badge warn">{a.So_chuyen_bay}</span>
                        : <span className="badge">0</span>}</td>
                      <td>
                        <select className={'status-select ' + statusClass(a.Trang_thai_may_bay)}
                          value={a.Trang_thai_may_bay || ''}
                          onChange={e => changeAircraftStatus(a, e.target.value)}>
                          {!AIRCRAFT_STATUSES.includes(a.Trang_thai_may_bay || '') && a.Trang_thai_may_bay &&
                            <option value={a.Trang_thai_may_bay}>{a.Trang_thai_may_bay}</option>}
                          {AIRCRAFT_STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
                        </select>
                      </td>
                      <td className="actions">
                        <button className="icon-btn" title="Sửa"
                          onClick={() => setAircraftForm({ editing: a })}><Pencil size={15} /></button>
                        <button className="icon-btn danger" title={a.So_chuyen_bay > 0 ? 'Đang có chuyến bay, không thể xóa' : 'Xóa'}
                          onClick={() => deleteAircraft(a)} disabled={a.So_chuyen_bay > 0}><Trash2 size={15} /></button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!loading && aircraft.length === 0 &&
                <div className="muted" style={{ padding: '1.2rem' }}>Không có máy bay nào khớp bộ lọc.</div>}
            </div>

            <Pagination page={acPage} pages={acMeta.pages} total={acMeta.total} limit={PAGE_SIZE} onPage={setAcPage} />
          </div>
        )}
      </div>

      {aircraftForm && (
        <AircraftForm airlines={airlines} editing={aircraftForm.editing}
          onClose={() => setAircraftForm(null)}
          onSaved={msg => { setAircraftForm(null); flash(msg); loadAircraft(); }} />
      )}
      {flightForm && (
        <FlightForm aircraft={aircraft} airports={airports} editing={flightForm.editing}
          onClose={() => setFlightForm(null)}
          onSaved={msg => { setFlightForm(null); flash(msg); loadFlights(); if (tab === 'aircraft') loadAircraft(); }} />
      )}
      {manifestFor && <ManifestModal flight={manifestFor} onClose={() => setManifestFor(null)} />}
    </>
  );
}
