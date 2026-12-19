import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { Badge } from './State';

export const MENU = [
  ['/', 'Tổng quan', '⌂'], ['/chi-so', 'Chỉ số & DuPont', '▥'], ['/phan-tich', 'Phân tích ngang/dọc', '⌁'],
  ['/doi-sanh', 'Đối sánh ngành', '◫'], ['/rui-ro', 'Rủi ro & cảnh báo', '⚑'], ['/chat-luong', 'Chất lượng dữ liệu', '✓'],
  ['/kich-ban', 'Mô phỏng kịch bản', '◇'], ['/tom-tat', 'Tóm tắt điều hành', '▤'], ['/hoi-dap', 'Hỏi đáp AI', '✧'],
  ['/nhap-lieu', 'Nhập dữ liệu', '⇧'],
];

export default function Layout() {
  const a = useApp();
  const location = useLocation();
  const std = a.standards.find((s) => s.ma === a.chuanMuc);
  const hs = a.health.data;
  const current = MENU.find(([to]) => to === location.pathname)?.[1] || 'Tổng quan';
  return (
    <div className="shell">
      <aside className="side">
        <NavLink to="/" className="brand"><span className="logo">▥</span><span>Fin<span className="brand-accent">AI</span><small>FINANCIAL INTELLIGENCE</small></span></NavLink>
        <div className="side-caption">KHÔNG GIAN LÀM VIỆC</div>
        <nav>{MENU.map(([to, label, icon]) => (
          <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><span className="nav-icon">{icon}</span><span>{label}</span>{to === '/hoi-dap' && <i className="nav-dot" />}</NavLink>
        ))}</nav>
        <div className="side-bottom">
          <div className="assistant-mini"><span className="assistant-orb">✦</span><b>FinAI Assistant</b><p>Phân tích dữ liệu. Hiểu sâu doanh nghiệp.</p></div>
          <div className="side-status"><Badge tone={hs ? (hs.trang_thai === 'ok' ? 'good' : 'warn') : 'bad'}>{hs ? (hs.trang_thai === 'ok' ? 'API sẵn sàng' : 'API suy giảm') : 'Chưa kết nối API'}</Badge></div>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div><span className="top-kicker">FINANCIAL WORKSPACE</span><strong>{current}</strong></div>
          <div className="top-controls">
            <label className="top-select"><span>Doanh nghiệp</span><select value={a.maDn} onChange={(e) => a.setMaDn(e.target.value)}>{a.dsDn.length === 0 && <option value="">Chưa có dữ liệu</option>}{a.dsDn.map((d) => <option key={d}>{d}</option>)}</select></label>
            <label className="top-select year"><span>Kỳ báo cáo</span><select value={a.ky} onChange={(e) => a.setKy(Number(e.target.value))}>{a.dsKy.length === 0 && <option value="">—</option>}{a.dsKy.map((k) => <option key={k}>{k}</option>)}</select></label>
            <button className="theme-toggle" onClick={() => a.setTheme(a.theme === 'dark' ? 'light' : 'dark')} title="Đổi giao diện">{a.theme === 'dark' ? '☼' : '☾'}</button>
            <div className="user-avatar">F</div>
          </div>
        </header>
        <div className="content-wrap"><Outlet /></div>
        <footer className="app-footer"><span>© 2026 FinAI · Trợ lý phân tích tài chính doanh nghiệp</span><span>VAS · Dữ liệu có nguồn gốc · AI hỗ trợ quyết định</span></footer>
      </main>
    </div>
  );
}
