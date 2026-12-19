import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, NeedSelection } from '../components/State';
import { ChartCard, TableCard } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';
import { phanTram, soVN, tyDong } from '../utils/format';

const LOAI = [['BS', 'Cân đối kế toán'], ['IS', 'Kết quả kinh doanh'], ['CF', 'Lưu chuyển tiền tệ']];

export default function Analysis() {
  const { thamSo } = useApp();
  const [bc, setBc] = useState('BS');
  const p = thamSo && { ...thamSo, bao_cao: bc };
  const trend = useAsync(() => api.analysis.trend(p), [thamSo?.ma_dn, thamSo?.ky, bc], !!thamSo);
  const st = useAsync(() => api.analysis.structure(p), [thamSo?.ma_dn, thamSo?.ky, bc], !!thamSo);
  if (!thamSo) return <NeedSelection />;
  return (
    <>
      <PageHead title="Phân tích ngang & dọc" desc="Ngang: so với năm trước (YoY). Dọc: tỷ trọng trên tổng tài sản (BS) hoặc doanh thu thuần (IS, CF)." />
      <div className="tabs">{LOAI.map(([k, t]) => <button key={k} className={`tab ${bc === k ? 'on' : ''}`} onClick={() => setBc(k)}>{t}</button>)}</div>
      <Async res={st} isEmpty={(d) => !d.dong?.length} emptyText="Chưa có dữ liệu cấu trúc.">
        {(d) => (
          <>
            <ChartCard title="Cơ cấu (10 khoản lớn nhất)" subtitle={`Cơ sở: ${d.co_so.ten} = ${tyDong(d.co_so.gia_tri)}`} height={320}>
              <ResponsiveContainer>
                <BarChart data={[...d.dong].filter((r) => r.ty_trong != null).sort((a, b) => Math.abs(b.ty_trong) - Math.abs(a.ty_trong)).slice(0, 10).map((r) => ({ ten: r.ten_chi_tieu.slice(0, 28), v: r.ty_trong * 100 }))} layout="vertical" margin={{ left: 120 }}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis type="number" unit="%" /><YAxis type="category" dataKey="ten" width={120} /><Tooltip formatter={(v) => `${soVN(v)}%`} /><Bar dataKey="v" fill="#329bff" />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
            <TableCard title="Phân tích dọc (tỷ trọng)">
              <DataTable rowKey={(r, i) => `${r.ma_so}-${i}`} rows={d.dong} columns={[
                { key: 'ma_so', label: 'Mã' }, { key: 'ten_chi_tieu', label: 'Chỉ tiêu' },
                { key: 'gia_tri', label: 'Giá trị', align: 'right', render: (v) => tyDong(v) },
                { key: 'ty_trong', label: 'Tỷ trọng', align: 'right', render: (v) => phanTram(v) }]} />
            </TableCard>
          </>
        )}
      </Async>
      <Async res={trend} isEmpty={(d) => d.length === 0} emptyText="Chưa có năm trước để so sánh.">
        {(rows) => (
          <TableCard title={`Phân tích ngang (so với ${thamSo.ky - 1})`}>
            <DataTable rowKey={(r, i) => `${r.ma_so}-${i}`} rows={rows} columns={[
              { key: 'ma_so', label: 'Mã' }, { key: 'ten_chi_tieu', label: 'Chỉ tiêu' },
              { key: 'gia_tri', label: 'Năm nay', align: 'right', render: (v) => tyDong(v) },
              { key: 'gia_tri_truoc', label: 'Năm trước', align: 'right', render: (v) => tyDong(v) },
              { key: 'chenh_lech', label: 'Chênh lệch', align: 'right', render: (v) => tyDong(v) },
              { key: 'ty_le_thay_doi', label: 'YoY', align: 'right', render: (v) => <span style={{ color: v > 0 ? 'var(--green)' : v < 0 ? 'var(--red)' : '' }}>{phanTram(v)}</span> }]} />
          </TableCard>
        )}
      </Async>
    </>
  );
}
