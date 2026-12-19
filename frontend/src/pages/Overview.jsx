import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, Badge, NeedSelection } from '../components/State';
import { MetricCard, TableCard } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';
import { theoDonVi } from '../utils/format';
import { chiSoTheoTen } from '../utils/ratios';
import { Link } from 'react-router-dom';

const CHINH = ['roe', 'roa', 'ros', 'gross_margin', 'current_ratio', 'd_e', 'tang_truong_doanh_thu', 'cfo'];
const NHAN = ['ROE', 'ROA', 'ROS', 'Biên gộp', 'Thanh toán hiện hành', 'Nợ / Vốn chủ', 'Tăng trưởng doanh thu', 'Dòng tiền kinh doanh'];

export default function Overview() {
  const { thamSo, danhMuc, health, catalogState } = useApp();
  const ratios = useAsync(() => api.catalog.ratios(thamSo), [thamSo?.ma_dn, thamSo?.ky], !!thamSo);
  const hs = health.data;
  const dm = Object.entries(danhMuc).map(([ma_dn, nam]) => ({ ma_dn, nam: nam.join(', ') }));
  return (
    <>
      <section className="home-hero">
        <div className="hero-copy">
          <span className="hero-kicker">✦ AI FINANCIAL INTELLIGENCE</span>
          <h2>FinAI – Trợ lý tài chính<br/><span>doanh nghiệp thông minh.</span></h2>
          <p>Phân tích, dự báo và hỗ trợ ra quyết định dựa trên báo cáo tài chính đã xử lý. Theo dõi chỉ số, nhận diện rủi ro và truy xuất dữ liệu có nguồn gốc.</p>
          <Link className="hero-cta" to="/hoi-dap">Bắt đầu trò chuyện <span>↗</span></Link>
        </div>
        <span className="hero-glow" />
      </section>
      <PageHead title="Tổng quan doanh nghiệp" desc="Số liệu được lấy từ pipeline và công thức tài chính; AI không tự tạo hoặc tự tính số liệu." />
      <Async res={catalogState} isEmpty={(d) => Object.keys(d).length === 0} emptyText="Chưa có dữ liệu. Vào 'Nhập dữ liệu' để tải BCTC và chạy pipeline.">
        {() => (thamSo ? (
          <Async res={ratios} isEmpty={(d) => d.length === 0} emptyText="Chưa có chỉ số cho kỳ này.">
            {(rows) => {
              const m = chiSoTheoTen(rows);
              return (
                <div className="grid g4">
                  {CHINH.map((k, i) => (
                    <MetricCard key={k} label={NHAN[i]} value={m[k] ? theoDonVi(m[k].gia_tri, m[k].don_vi) : '—'}
                      hint={m[k]?.trang_thai === 'uoc_tinh' ? 'Ước tính' : m[k]?.trang_thai === 'khong_xac_dinh' ? 'Không xác định' : ''} />
                  ))}
                </div>
              );
            }}
          </Async>
        ) : <NeedSelection />)}
      </Async>
      <div className="grid g2">
        <TableCard title="Danh mục dữ liệu">
          <DataTable rows={dm} columns={[{ key: 'ma_dn', label: 'Doanh nghiệp' }, { key: 'nam', label: 'Các năm có dữ liệu' }]} empty="Danh mục trống." />
        </TableCard>
        <TableCard title="Trạng thái hệ thống">
          {hs ? (
            <table className="tbl"><tbody>
              <tr><td>API</td><td><Badge tone={hs.trang_thai === 'ok' ? 'good' : 'warn'}>{hs.trang_thai === 'ok' ? 'Hoạt động' : 'Suy giảm'}</Badge></td></tr>
              <tr><td>LLM ({hs.llm?.mo_hinh})</td><td><Badge tone={hs.llm?.san_sang && hs.llm?.co_mo_hinh ? 'good' : 'bad'}>{hs.llm?.san_sang ? (hs.llm.co_mo_hinh ? 'Sẵn sàng' : 'Chưa có mô hình') : 'Không kết nối'}</Badge></td></tr>
              {hs.llm?.loi && <tr><td colSpan={2} className="muted small">{hs.llm.loi}</td></tr>}
              {Object.entries(hs.du_lieu || {}).map(([k, v]) => (
                <tr key={k}><td>Dữ liệu {k}</td><td><Badge tone={v ? 'good' : 'warn'}>{v ? 'Có' : 'Chưa có'}</Badge></td></tr>
              ))}
            </tbody></table>
          ) : <p className="muted pad">{health.error ? health.error.message : 'Đang kiểm tra…'}</p>}
        </TableCard>
      </div>
    </>
  );
}
