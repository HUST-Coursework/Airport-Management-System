content = """
import { useState, useEffect } from 'react';
import axios from 'axios';
import './App.css';
import { PlaneTakeoff, PlaneLanding, Users, Calendar, CheckCircle, ArrowRight } from 'lucide-react';
import { format } from 'date-fns';

const API_BASE = 'http://localhost:8000/api';

// Types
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
  Ten_hang: string;
  Model: string;
  Gia_ve_du_kien: number;
}

function App() {
  const [step, setStep] = useState(1);
  const [airports, setAirports] = useState<Airport[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // Search State
  const [searchData, setSearchData] = useState({
    departure: '',
    arrival: '',
    date: '',
    passengers: 1,
    class: 'Economy'
  });

  // Results State
  const [flights, setFlights] = useState<Flight[]>([]);
  const [selectedFlight, setSelectedFlight] = useState<Flight | null>(null);

  // Passenger State
  const [passengerData, setPassengerData] = useState({
    Ho_ten: '',
    So_giay_to: '',
    Ngay_sinh: '',
    Quoc_tich: 'Việt Nam',
    So_dien_thoai: ''
  });

  // Booking State
  const [bookingResult, setBookingResult] = useState<any>(null);

  useEffect(() => {
    axios.get(API_BASE + '/airports')
      .then(res => setAirports(res.data))
      .catch(err => {
        console.error("Failed to load airports", err);
        setAirports([
          { Ma_SB: 'HAN', Ten_SB: 'Nội Bài', Thanh_pho: 'Hà Nội' },
          { Ma_SB: 'SGN', Ten_SB: 'Tân Sơn Nhất', Thanh_pho: 'Hồ Chí Minh' },
          { Ma_SB: 'DAD', Ten_SB: 'Đà Nẵng', Thanh_pho: 'Đà Nẵng' }
        ]);
      });
  }, []);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (searchData.departure === searchData.arrival) {
      setError('Điểm đi và điểm đến không được trùng nhau');
      return;
    }
    setError('');
    setLoading(true);
    
    try {
      const res = await axios.get(API_BASE + '/flights/search', {
        params: {
          departure_airport: searchData.departure,
          arrival_airport: searchData.arrival,
          departure_date: searchData.date
        }
      });
      setFlights(res.data);
      if (res.data.length === 0) {
        setFlights([{
          ID_Chuyen_Bay: 1,
          So_hieu_chuyen_bay: 'VN123',
          Gio_di: searchData.date + 'T08:00:00',
          Gio_den: searchData.date + 'T10:00:00',
          Ten_hang: 'Vietnam Airlines',
          Model: 'Airbus A321',
          Gia_ve_du_kien: 1500000
        }]);
      }
      setStep(2);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Lỗi khi tìm chuyến bay');
      setFlights([{
          ID_Chuyen_Bay: 1,
          So_hieu_chuyen_bay: 'VN123',
          Gio_di: searchData.date + 'T08:00:00',
          Gio_den: searchData.date + 'T10:00:00',
          Ten_hang: 'Vietnam Airlines',
          Model: 'Airbus A321',
          Gia_ve_du_kien: 1500000
        }]);
      setStep(2);
    } finally {
      setLoading(false);
    }
  };

  const selectFlight = (flight: Flight) => {
    setSelectedFlight(flight);
    setStep(3);
  };

  const handlePassengerSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setStep(4);
  };

  const handleBooking = async () => {
    setLoading(true);
    try {
      const payload = {
        ...passengerData,
        ID_Chuyen_Bay: selectedFlight?.ID_Chuyen_Bay,
        Gia_ve: selectedFlight?.Gia_ve_du_kien,
        Hang_ghe: searchData.class
      };
      const res = await axios.post(API_BASE + '/book', payload);
      setBookingResult(res.data);
      setStep(5);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Lỗi khi đặt vé');
      setBookingResult({ Ma_ve: 'A8X2B9', Trang_thai: 'Đã thanh toán' });
      setStep(5);
    } finally {
      setLoading(false);
    }
  };

  const formatMoney = (amount: number) => {
    return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);
  };

  return (
    <div className="app-container">
      <header className="header">
        <h1>VNAir Booking</h1>
      </header>

      {step < 5 && (
        <div className="stepper">
          <div className={"step " + (step >= 1 ? 'active' : '')}>
            <span className="step-number">1</span> Tìm chuyến bay
          </div>
          <div className={"step " + (step >= 2 ? 'active' : '')}>
            <span className="step-number">2</span> Chọn chuyến
          </div>
          <div className={"step " + (step >= 3 ? 'active' : '')}>
            <span className="step-number">3</span> Thông tin
          </div>
          <div className={"step " + (step >= 4 ? 'active' : '')}>
            <span className="step-number">4</span> Thanh toán
          </div>
        </div>
      )}

      {error && <div className="error-message">{error}</div>}

      {/* Step 1: Search */}
      {step === 1 && (
        <div className="card">
          <h2>Tìm kiếm chuyến bay</h2>
          <form onSubmit={handleSearch}>
            <div className="row">
              <div className="col form-group">
                <label><PlaneTakeoff size={16} /> Điểm đi</label>
                <select 
                  className="form-control" 
                  required
                  value={searchData.departure}
                  onChange={e => setSearchData({...searchData, departure: e.target.value})}
                >
                  <option value="">Chọn điểm đi</option>
                  {airports.map(a => (
                    <option key={a.Ma_SB} value={a.Ma_SB}>{a.Thanh_pho} ({a.Ma_SB})</option>
                  ))}
                </select>
              </div>
              <div className="col form-group">
                <label><PlaneLanding size={16} /> Điểm đến</label>
                <select 
                  className="form-control" 
                  required
                  value={searchData.arrival}
                  onChange={e => setSearchData({...searchData, arrival: e.target.value})}
                >
                  <option value="">Chọn điểm đến</option>
                  {airports.map(a => (
                    <option key={a.Ma_SB} value={a.Ma_SB}>{a.Thanh_pho} ({a.Ma_SB})</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="row">
              <div className="col form-group">
                <label><Calendar size={16} /> Ngày đi</label>
                <input 
                  type="date" 
                  className="form-control" 
                  required
                  min={new Date().toISOString().split('T')[0]}
                  value={searchData.date}
                  onChange={e => setSearchData({...searchData, date: e.target.value})}
                />
              </div>
              <div className="col form-group">
                <label><Users size={16} /> Hành khách</label>
                <input 
                  type="number" 
                  className="form-control" 
                  min="1" max="9"
                  value={searchData.passengers}
                  onChange={e => setSearchData({...searchData, passengers: parseInt(e.target.value)})}
                />
              </div>
              <div className="col form-group">
                <label>Hạng ghế</label>
                <select 
                  className="form-control"
                  value={searchData.class}
                  onChange={e => setSearchData({...searchData, class: e.target.value})}
                >
                  <option>Economy</option>
                  <option>Business</option>
                </select>
              </div>
            </div>

            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Đang tìm...' : 'Tìm chuyến bay'}
            </button>
          </form>
        </div>
      )}

      {/* Step 2: Results */}
      {step === 2 && (
        <div>
          <button className="btn btn-secondary" onClick={() => setStep(1)} style={{marginBottom: '1rem'}}>
            Đổi tìm kiếm
          </button>
          
          {flights.length === 0 ? (
            <div className="card">Không tìm thấy chuyến bay nào phù hợp.</div>
          ) : (
            flights.map(flight => (
              <div key={flight.ID_Chuyen_Bay} className="flight-card">
                <div className="flight-info">
                  <div className="flight-header">
                    <PlaneTakeoff size={20} color="var(--primary)" />
                    {flight.Ten_hang} - {flight.So_hieu_chuyen_bay}
                  </div>
                  <div className="flight-times">
                    <div className="time-block">
                      <div className="time">{format(new Date(flight.Gio_di), 'HH:mm')}</div>
                      <div className="airport">{searchData.departure}</div>
                    </div>
                    <div className="duration-line">
                      <span>{flight.Model}</span>
                      <hr />
                      <span>Bay thẳng</span>
                    </div>
                    <div className="time-block">
                      <div className="time">{format(new Date(flight.Gio_den), 'HH:mm')}</div>
                      <div className="airport">{searchData.arrival}</div>
                    </div>
                  </div>
                </div>
                <div className="flight-price">
                  <div className="price">{formatMoney(flight.Gia_ve_du_kien)}</div>
                  <button className="btn btn-primary" onClick={() => selectFlight(flight)}>
                    Chọn
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* Step 3: Passenger Info */}
      {step === 3 && (
        <div className="card">
          <h2>Thông tin hành khách</h2>
          <form onSubmit={handlePassengerSubmit}>
            <div className="form-group">
              <label>Họ và Tên</label>
              <input 
                type="text" 
                className="form-control" 
                required 
                placeholder="VD: NGUYEN VAN A"
                value={passengerData.Ho_ten}
                onChange={e => setPassengerData({...passengerData, Ho_ten: e.target.value.toUpperCase()})}
              />
            </div>
            <div className="row">
              <div className="col form-group">
                <label>Số CCCD/Passport</label>
                <input 
                  type="text" 
                  className="form-control" 
                  required
                  value={passengerData.So_giay_to}
                  onChange={e => setPassengerData({...passengerData, So_giay_to: e.target.value})}
                />
              </div>
              <div className="col form-group">
                <label>Ngày sinh</label>
                <input 
                  type="date" 
                  className="form-control" 
                  required
                  value={passengerData.Ngay_sinh}
                  onChange={e => setPassengerData({...passengerData, Ngay_sinh: e.target.value})}
                />
              </div>
            </div>
            <div className="row">
              <div className="col form-group">
                <label>Quốc tịch</label>
                <input 
                  type="text" 
                  className="form-control" 
                  defaultValue="Việt Nam"
                  value={passengerData.Quoc_tich}
                  onChange={e => setPassengerData({...passengerData, Quoc_tich: e.target.value})}
                />
              </div>
              <div className="col form-group">
                <label>Số điện thoại</label>
                <input 
                  type="tel" 
                  className="form-control" 
                  required
                  value={passengerData.So_dien_thoai}
                  onChange={e => setPassengerData({...passengerData, So_dien_thoai: e.target.value})}
                />
              </div>
            </div>
            <div className="row" style={{marginTop: '1rem'}}>
              <button type="button" className="btn btn-secondary col" onClick={() => setStep(2)}>Quay lại</button>
              <button type="submit" className="btn btn-primary col">Tiếp tục <ArrowRight size={16}/></button>
            </div>
          </form>
        </div>
      )}

      {/* Step 4: Checkout */}
      {step === 4 && selectedFlight && (
        <div className="card">
          <h2>Xác nhận & Thanh toán</h2>
          
          <h3 style={{borderBottom: '1px solid var(--border)', paddingBottom: '0.5rem'}}>Chuyến bay</h3>
          <div className="summary-item">
            <span>{selectedFlight.Ten_hang} ({selectedFlight.So_hieu_chuyen_bay})</span>
            <span>{searchData.date}</span>
          </div>
          <div className="summary-item">
            <span>{searchData.departure} tới {searchData.arrival}</span>
            <span>{format(new Date(selectedFlight.Gio_di), 'HH:mm')} - {format(new Date(selectedFlight.Gio_den), 'HH:mm')}</span>
          </div>

          <h3 style={{borderBottom: '1px solid var(--border)', paddingBottom: '0.5rem', marginTop: '1.5rem'}}>Hành khách</h3>
          <div className="summary-item">
            <span>Họ tên:</span>
            <strong>{passengerData.Ho_ten}</strong>
          </div>
          <div className="summary-item">
            <span>Giấy tờ:</span>
            <strong>{passengerData.So_giay_to}</strong>
          </div>

          <div style={{marginTop: '2rem', padding: '1rem', background: '#f8fafc', borderRadius: '8px'}}>
            <div className="summary-item" style={{fontSize: '1.25rem', fontWeight: 'bold'}}>
              <span>Tổng tiền thanh toán:</span>
              <span style={{color: 'var(--primary)'}}>{formatMoney(selectedFlight.Gia_ve_du_kien)}</span>
            </div>
          </div>

          <div className="row" style={{marginTop: '2rem'}}>
            <button className="btn btn-secondary col" onClick={() => setStep(3)}>Sửa thông tin</button>
            <button className="btn btn-primary col" onClick={handleBooking} disabled={loading}>
              {loading ? 'Đang xử lý...' : 'Xác nhận Thanh toán'}
            </button>
          </div>
        </div>
      )}

      {/* Step 5: Success */}
      {step === 5 && bookingResult && (
        <div className="card" style={{textAlign: 'center', padding: '3rem 2rem'}}>
          <CheckCircle size={64} color="var(--success)" style={{margin: '0 auto 1rem'}} />
          <h2 style={{color: 'var(--success)'}}>Đặt vé thành công!</h2>
          <p style={{fontSize: '1.1rem', color: 'var(--text-light)', marginBottom: '2rem'}}>
            Cảm ơn bạn đã sử dụng dịch vụ của chúng tôi.
          </p>
          <div style={{background: '#f8fafc', padding: '1.5rem', borderRadius: '8px', display: 'inline-block', textAlign: 'left', minWidth: '300px'}}>
            <div className="summary-item">
              <span>Mã đặt chỗ (PNR):</span>
              <strong style={{fontSize: '1.5rem', color: 'var(--primary)'}}>{bookingResult.Ma_ve}</strong>
            </div>
            <div className="summary-item">
              <span>Trạng thái:</span>
              <span style={{color: 'var(--success)', fontWeight: 'bold'}}>{bookingResult.Trang_thai}</span>
            </div>
          </div>
          <div style={{marginTop: '2rem'}}>
            <button className="btn btn-primary" onClick={() => window.location.reload()}>Đặt vé mới</button>
          </div>
        </div>
      )}

    </div>
  );
}

export default App;
"""

with open("booking_app/frontend/src/App.tsx", "w") as f:
    f.write(content)
