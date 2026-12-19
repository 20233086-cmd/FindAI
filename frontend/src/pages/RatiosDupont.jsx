import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, Badge, NeedSelection } from '../components/State';
import { Card, ChartCard, TableCard } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';
import { TEN_NHOM, nhomChiSo, phanTram, soVN, theoDonVi } from '../utils/format';
import { nhan } from '../utils/ratios';

const TT = { tinh_duoc: ['good', 'Tính được'], uoc_tinh: ['warn', 'Ước tính'], khong_xac_dinh: ['bad', 'Không xác định'] };

export default function RatiosDupont() {
  const { thamSo } = useApp();
  const dep = [thamSo?.ma_dn, thamSo?.ky];
  const ratios = useAsync(() => api.catalog.ratios(thamSo), dep, !!thamSo);
  const dupont = useAsync(() => api.analysis.dupont(thamSo), dep, !!thamSo);
  if (!thamSo) return <NeedSelection />;
  const cols = [
    { key: 'ten_chi_so', label: 'Chỉ số', render: (v) => nhan(v) },
    { key: 'gia_tri', label: 'Giá trị', align: 'right', render: (v, r) => theoDonVi(v, r.don_vi) },
    { key: 'trang_thai', label: 'Trạng thái', render: (v) => <Badge tone={TT[v]?.[0]}>{TT[v]?.[1] || v}</Badge> },
    { key: 'ma_cong_thuc', label: 'Công thức', render: (v) => <span className="mono">{v}</span> },
    { key: 'ghi_chu', label: 'Ghi chú', render: (v) => <span className="small muted">{v || ''}</span> },
  ];
  return (
    <>
      <PageHead title="Chỉ số tài chính & phân tích DuPont" desc="Mọi chỉ số tính bằng công thức xác định; chỉ số dùng giả định được gắn nhãn Ước tính." />
      <Async res={dupont} emptyText="Chưa đủ dữ liệu DuPont.">
        {(d) => {
          const data = d.nhan_to.map((n) => ({ ten: n.ten, dong_gop: n.dong_gop_vao_roe == null ? 0 : n.dong_gop_vao_roe * 100 }));
          return (
            <div className="grid g2">
              <Card title="Phân rã ROE (DuPont 3 nhân tố)" subtitle={`ROE ${phanTram(d.roe)}${d.roe_truoc != null ? ` · năm trước ${phanTram(d.roe_truoc)}` : ''}`}>
                <DataTable rowKey={(r) => r.ma} rows={d.nhan_to} columns={[
                  { key: 'ten', label: 'Nhân tố' },
                  { key: 'gia_tri', label: 'Năm này', align: 'right', render: (v, r) => (r.ma === 'bien_loi_nhuan' ? phanTram(v) : soVN(v)) },
                  { key: 'gia_tri_truoc', label: 'Năm trước', align: 'right', render: (v, r) => (r.ma === 'bien_loi_nhuan' ? phanTram(v) : soVN(v)) },
                  { key: 'thay_doi_tuong_doi', label: 'Thay đổi', align: 'right', render: (v) => phanTram(v) },
                ]} />
                {d.dong_luc_chinh && <p><Badge tone="info">Động lực chính</Badge> <strong>{d.dong_luc_chinh.ten}</strong>. {d.dong_luc_chinh.nhan_xet}</p>}
                {d.ghi_chu && <p className="muted small">{d.ghi_chu}</p>}
              </Card>
              <ChartCard title="Đóng góp vào thay đổi ROE (điểm %)" subtitle="Tổng các cột ≈ ROE năm nay − ROE năm trước">
                <ResponsiveContainer>
                  <BarChart data={data}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="ten" /><YAxis /><Tooltip formatter={(v) => `${soVN(v)} điểm %`} /><Bar dataKey="dong_gop" fill="#1de1ce" /></BarChart>
                </ResponsiveContainer>
              </ChartCard>
            </div>
          );
        }}
      </Async>
      <Async res={ratios} isEmpty={(d) => d.length === 0} emptyText="Chưa có chỉ số cho kỳ này. Hãy chạy pipeline.">
        {(rows) => Object.entries(TEN_NHOM).map(([k, ten]) => {
          const r = rows.filter((x) => nhomChiSo(x.ten_chi_so) === k);
          return r.length ? <TableCard key={k} title={ten}><DataTable columns={cols} rows={r} rowKey={(x) => x.ten_chi_so} /></TableCard> : null;
        })}
      </Async>
    </>
  );
}
