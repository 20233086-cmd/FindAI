import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, Badge, NeedSelection } from '../components/State';
import { Card, MetricCard, TableCard } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';
import { soVN } from '../utils/format';

const VUNG = { an_toan: ['good', 'An toàn'], vung_xam: ['warn', 'Vùng xám'], nguy_co_cao: ['bad', 'Nguy cơ cao'] };
const MUC = { HIGH: ['bad', 'Cao'], MEDIUM: ['warn', 'Trung bình'], INFO: ['info', 'Thông tin'] };

export default function Risk() {
  const { thamSo } = useApp();
  const dep = [thamSo?.ma_dn, thamSo?.ky];
  const risk = useAsync(() => api.risk.scores(thamSo), dep, !!thamSo);
  const alerts = useAsync(() => api.alerts.list(thamSo), dep, !!thamSo);
  if (!thamSo) return <NeedSelection />;
  return (
    <>
      <PageHead title="Chẩn đoán rủi ro & cảnh báo sớm" desc="Altman Z-Score (nguy cơ phá sản), Beneish M-Score (khả năng thao túng) và các quy tắc cảnh báo." />
      <Async res={risk}>
        {(d) => (
          <div className="grid g2">
            <Card title="Altman Z-Score" subtitle={d.altman.mo_hinh}>
              <div className="grid g2">
                <MetricCard label="Z" value={soVN(d.altman.z)} />
                <MetricCard label="Vùng" value={d.altman.vung ? VUNG[d.altman.vung]?.[1] : '—'} tone={VUNG[d.altman.vung]?.[0]} />
              </div>
              <DataTable rows={d.altman.thanh_phan} rowKey={(r) => r.ma} columns={[
                { key: 'ten', label: 'Thành phần' }, { key: 'gia_tri', label: 'Giá trị', align: 'right', render: (v) => soVN(v, 4) },
                { key: 'he_so', label: 'Hệ số', align: 'right', render: (v) => soVN(v, 2) }]} empty="Chưa tính được thành phần." />
              {d.altman.thieu?.length > 0 && <p className="muted small">Thiếu dữ liệu: {d.altman.thieu.join('; ')}</p>}
              {d.altman.ghi_chu && <p className="muted small">{d.altman.ghi_chu}</p>}
            </Card>
            <Card title="Beneish M-Score" subtitle={`Ngưỡng ${soVN(d.beneish.nguong)}`}>
              <div className="grid g2">
                <MetricCard label="M" value={soVN(d.beneish.m)} />
                <MetricCard label="Kết luận" value={d.beneish.ket_luan === 'co_dau_hieu_thao_tung' ? 'Có dấu hiệu thao túng' : d.beneish.ket_luan === 'it_kha_nang' ? 'Ít khả năng' : '—'}
                  tone={d.beneish.ket_luan === 'co_dau_hieu_thao_tung' ? 'bad' : d.beneish.ket_luan ? 'good' : ''} />
              </div>
              <DataTable rows={d.beneish.chi_so} rowKey={(r) => r.ma} columns={[
                { key: 'ma', label: 'Chỉ số' }, { key: 'gia_tri', label: 'Giá trị', align: 'right', render: (v) => soVN(v, 3) }]} />
              {d.beneish.thieu?.length > 0 && <p className="muted small">Thiếu dữ liệu: {d.beneish.thieu.join('; ')}</p>}
              {d.beneish.ghi_chu && <p className="muted small">{d.beneish.ghi_chu}</p>}
            </Card>
          </div>
        )}
      </Async>
      <Async res={alerts}>
        {(d) => (
          <TableCard title="Cảnh báo sớm">
            <DataTable rows={d.canh_bao} rowKey={(r, i) => `${r.quy_tac}-${i}`} empty="Không có cảnh báo." columns={[
              { key: 'muc_do', label: 'Mức độ', render: (v) => <Badge tone={MUC[v]?.[0]}>{MUC[v]?.[1] || v}</Badge> },
              { key: 'quy_tac', label: 'Quy tắc' }, { key: 'gia_tri', label: 'Giá trị' },
              { key: 'mo_ta', label: 'Mô tả' }, { key: 'nguon', label: 'Nguồn', render: (v) => <span className="muted small">{v}</span> }]} />
          </TableCard>
        )}
      </Async>
    </>
  );
}
