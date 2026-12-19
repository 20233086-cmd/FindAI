import { useState } from 'react';
import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, Badge } from '../components/State';
import { MetricCard, TableCard } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';
import { soVN } from '../utils/format';

const KQ = { dat: ['good', 'Đạt'], lech: ['bad', 'Lệch'], thieu_du_lieu: ['warn', 'Thiếu dữ liệu'] };

export default function Quality() {
  const { thamSo } = useApp();
  const [kq, setKq] = useState('');
  const res = useAsync(() => api.validate.canDoi({ ...(thamSo || {}), ket_qua: kq }), [thamSo?.ma_dn, thamSo?.ky, kq]);
  return (
    <>
      <PageHead title="Chất lượng dữ liệu & mâu thuẫn số liệu" desc="So chéo bảng cân đối, kết quả kinh doanh và lưu chuyển tiền tệ. Hệ thống chỉ ghi nhận sai lệch, không tự sửa số." />
      <div className="tabs">
        {[['', 'Tất cả'], ['lech', 'Lệch'], ['dat', 'Đạt'], ['thieu_du_lieu', 'Thiếu dữ liệu']].map(([k, t]) => (
          <button key={k} className={`tab ${kq === k ? 'on' : ''}`} onClick={() => setKq(k)}>{t}</button>
        ))}
      </div>
      <Async res={res} isEmpty={(d) => d.length === 0} emptyText="Không có dòng nào khớp bộ lọc.">
        {(rows) => (
          <>
            <div className="grid g3">
              {Object.entries(KQ).map(([k, [tone, t]]) => <MetricCard key={k} label={t} tone={tone} value={rows.filter((r) => r.ket_qua === k).length} />)}
            </div>
            <TableCard title="Quy tắc cân đối">
              <DataTable rows={rows} rowKey={(r, i) => `${r.quy_tac}-${r.ky}-${i}`} columns={[
                { key: 'quy_tac', label: 'Quy tắc' }, { key: 'ky', label: 'Kỳ' }, { key: 'chi_tieu', label: 'Nội dung' },
                { key: 'gia_tri_a', label: 'Vế A', align: 'right', render: (v) => soVN(v, 0) },
                { key: 'gia_tri_b', label: 'Vế B', align: 'right', render: (v) => soVN(v, 0) },
                { key: 'chenh_lech', label: 'Chênh lệch', align: 'right', render: (v) => soVN(v, 0) },
                { key: 'ket_qua', label: 'Kết quả', render: (v) => <Badge tone={KQ[v]?.[0]}>{KQ[v]?.[1] || v}</Badge> }]} />
            </TableCard>
          </>
        )}
      </Async>
    </>
  );
}
