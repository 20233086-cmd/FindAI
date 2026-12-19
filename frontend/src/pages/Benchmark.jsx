import { useState } from 'react';
import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, Badge, NeedSelection } from '../components/State';
import { TableCard, Card } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';
import { TEN_NHOM, theoDonVi } from '../utils/format';
import { nhan } from '../utils/ratios';

const DG = { tot_hon: ['good', 'Tốt hơn'], kem_hon: ['bad', 'Kém hơn'], tuong_duong: ['info', 'Tương đương'], khong_so_sanh: ['', 'Không so sánh'] };

export default function Benchmark() {
  const { thamSo, dsDn, maDn } = useApp();
  const [nhap, setNhap] = useState('');
  const [peers, setPeers] = useState('');
  const res = useAsync(() => api.analysis.benchmark({ ...thamSo, peers }), [thamSo?.ma_dn, thamSo?.ky, peers], !!thamSo);
  if (!thamSo) return <NeedSelection />;
  return (
    <>
      <PageHead title="Đối sánh ngành" desc="So sánh với danh sách đối thủ do bạn nhập; để trống sẽ dùng mọi doanh nghiệp còn lại trong danh mục." />
      <Card>
        <div className="row">
          <label>Đối thủ (mã cách nhau bằng dấu phẩy)
            <input value={nhap} placeholder={dsDn.filter((d) => d !== maDn).join(',') || 'VD: VNM,FPT'} onChange={(e) => setNhap(e.target.value)} />
          </label>
          <button className="btn" onClick={() => setPeers(nhap.replace(/\s/g, '').toUpperCase())}>Đối sánh</button>
        </div>
      </Card>
      <Async res={res} isEmpty={(d) => !d.chi_so?.length} emptyText="Chưa có dữ liệu để đối sánh (cần ít nhất một doanh nghiệp khác).">
        {(d) => (
          <TableCard title={`${d.ma_dn} so với ${d.peers.join(', ') || '—'} · ${d.ky}`}>
            <DataTable rowKey={(r) => r.ten_chi_so} rows={d.chi_so} columns={[
              { key: 'nhom', label: 'Nhóm', render: (v) => TEN_NHOM[v] || v },
              { key: 'ten_chi_so', label: 'Chỉ số', render: (v) => nhan(v) },
              { key: 'gia_tri', label: d.ma_dn, align: 'right', render: (v, r) => theoDonVi(v, unit(r.ten_chi_so)) },
              { key: 'trung_binh_peers', label: 'TB đối thủ', align: 'right', render: (v, r) => theoDonVi(v, unit(r.ten_chi_so)) },
              { key: 'xep_hang', label: 'Xếp hạng', align: 'right', render: (v, r) => (v ? `${v}/${r.tren_tong}` : '—') },
              { key: 'danh_gia', label: 'Đánh giá', render: (v) => <Badge tone={DG[v]?.[0]}>{DG[v]?.[1] || v}</Badge> }]} />
          </TableCard>
        )}
      </Async>
    </>
  );
}

// API benchmark không trả đơn vị: suy từ tên chỉ số.
function unit(ten) {
  if (/^(current|quick|cash|interest|d_e|vay_tren|net_debt|vong_quay|ocf)/.test(ten)) return 'lan';
  if (/^(so_ngay|ky_thu|ccc)/.test(ten)) return 'ngay';
  if (/^(cfo|capex|fcf$|ebitda$)/.test(ten)) return 'dong';
  return 'ti_le';
}
