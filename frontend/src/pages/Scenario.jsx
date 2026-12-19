import { useEffect, useRef, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, ErrorBox, NeedSelection } from '../components/State';
import { Card, ChartCard, MetricCard, TableCard } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';
import { phanTram, soVN, tyDongSan } from '../utils/format';
import { ApiError } from '../api';

function Slider({ label, unit, min, max, step, value, onChange }) {
  return (
    <label className="slider">
      <span>{label}: <strong>{soVN(value, 1)}{unit}</strong></span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

const THIEU = {
  doanh_thu: 'Doanh thu thuần', cogs: 'Giá vốn hàng bán', lntt: 'Lợi nhuận trước thuế', du_no_vay: 'Dư nợ vay (ngắn + dài hạn)',
  chi_phi_lai: 'Chi phí lãi vay', khau_hao: 'Khấu hao', chi_phi_co_dinh: 'Chi phí cố định (bán hàng + quản lý)',
  thue_suat_hieu_dung: 'Thuế suất hiệu dụng',
};

export default function Scenario() {
  const { thamSo } = useApp();
  const [f, setF] = useState({ delta_interest: 0, delta_material: 0, delta_fx: 0, ty_trong_nvl: 1, vi_the_ngoai_te_rong: 0,
    ty_le_doanh_thu_ngoai_te: 0, ty_le_gia_von_ngoai_te: 0, ty_le_vay_tha_noi: 1, tax_rate: '' });
  const [ghiDe, setGhiDe] = useState({});
  const [out, setOut] = useState({ data: null, loading: false, error: null });
  const lan = useRef(0);
  const base = useAsync(() => api.scenario.base(thamSo), [thamSo?.ma_dn, thamSo?.ky], !!thamSo);
  const set = (k) => (v) => setF((s) => ({ ...s, [k]: v }));

  async function chay() {
    const stt = ++lan.current;
    setOut((o) => ({ data: o.data, loading: true, error: null }));
    try {
      const body = { ...thamSo, ...f, tax_rate: f.tax_rate === '' ? null : Number(f.tax_rate), ghi_de: ghiDe };
      const data = await api.scenario.run(body);
      if (stt === lan.current) setOut({ data, loading: false, error: null });
    } catch (error) {
      if (stt === lan.current) setOut({ data: null, loading: false, error });
    }
  }

  // Tự tính lại sau khi đổi biến (không cần bấm nút)
  useEffect(() => {
    if (!thamSo) return undefined;
    const t = setTimeout(chay, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(f), JSON.stringify(ghiDe), thamSo?.ma_dn, thamSo?.ky]);

  if (!thamSo) return <NeedSelection />;
  const thieu = out.error instanceof ApiError && out.error.status === 422 && out.error.detail?.thieu ? out.error.detail.thieu : null;
  const r = out.data?.ket_qua;
  return (
    <>
      <PageHead title="Mô phỏng kịch bản (độ nhạy 3 biến)" desc="Mô hình tuyến tính một năm, không phải dự báo. Đơn vị: tỷ đồng." />
      <div className="grid g2">
        <Card title="Biến đầu vào">
          <div className="grid">
            <Slider label="Lãi suất vay" unit=" điểm %" min={-5} max={10} step={0.5} value={f.delta_interest} onChange={set('delta_interest')} />
            <Slider label="Giá nguyên vật liệu" unit="%" min={-30} max={30} step={1} value={f.delta_material} onChange={set('delta_material')} />
            <Slider label="Tỷ giá USD/VND" unit="%" min={-10} max={10} step={0.5} value={f.delta_fx} onChange={set('delta_fx')} />
            <Slider label="Tỷ trọng NVL trong giá vốn" unit="" min={0} max={1} step={0.05} value={f.ty_trong_nvl} onChange={set('ty_trong_nvl')} />
            <Slider label="Tỷ lệ vay lãi suất thả nổi" unit="" min={0} max={1} step={0.05} value={f.ty_le_vay_tha_noi} onChange={set('ty_le_vay_tha_noi')} />
            <Slider label="Doanh thu bằng ngoại tệ (xuất khẩu)" unit="" min={0} max={1} step={0.05} value={f.ty_le_doanh_thu_ngoai_te} onChange={set('ty_le_doanh_thu_ngoai_te')} />
            <Slider label="Giá vốn bằng ngoại tệ (nhập khẩu)" unit="" min={0} max={1} step={0.05} value={f.ty_le_gia_von_ngoai_te} onChange={set('ty_le_gia_von_ngoai_te')} />
            <div className="row">
              <label>Vị thế nợ ngoại tệ ròng (tỷ đồng)
                <input type="number" value={f.vi_the_ngoai_te_rong} onChange={(e) => set('vi_the_ngoai_te_rong')(Number(e.target.value))} /></label>
              <label>Thuế suất (0–0,5, để trống = hiệu dụng)
                <input type="number" step="0.01" min="0" max="0.5" value={f.tax_rate} onChange={(e) => set('tax_rate')(e.target.value)} /></label>
            </div>
            <p className="muted small">{out.loading ? 'Đang tính lại…' : 'Kết quả tự cập nhật khi bạn thay đổi biến.'}</p>
          </div>
        </Card>
        <Card title="Dữ liệu cơ sở" subtitle="Lấy từ BCTC của kỳ đã chọn">
          <Async res={base}>
            {(d) => (
              <>
                <DataTable rows={Object.entries(d.base_data).map(([k, v]) => ({ k, v }))} rowKey={(x) => x.k}
                  columns={[{ key: 'k', label: 'Khoản mục', render: (v) => THIEU[v] || v.replace(/_/g, ' ') },
                    { key: 'v', label: 'Giá trị', align: 'right', render: (v, row) => (row.k === 'thue_suat_hieu_dung' ? phanTram(v) : tyDongSan(v)) }]} />
                {d.thieu?.length > 0 && <p className="muted small">Thiếu: {d.thieu.map((x) => THIEU[x] || x).join(', ')}</p>}
                {d.suy_ra?.map((s) => <p key={s} className="muted small">• {s}</p>)}
              </>
            )}
          </Async>
        </Card>
      </div>

      {thieu && (
        <Card title="Thiếu dữ liệu cơ sở" subtitle="Nhập tay các giá trị còn thiếu (tỷ đồng) rồi chạy lại">
          <div className="row">
            {thieu.map((k) => (
              <label key={k}>{THIEU[k] || k}
                <input type="number" value={ghiDe[k] ?? ''} onChange={(e) => setGhiDe((s) => ({ ...s, [k]: e.target.value === '' ? undefined : Number(e.target.value) }))} />
              </label>
            ))}
            <button className="btn" onClick={chay}>Chạy lại</button>
          </div>
        </Card>
      )}
      {out.error && !thieu && <ErrorBox error={out.error} />}

      {r && (
        <>
          <div className="grid g4">
            <MetricCard label="LNTT cơ sở" value={tyDongSan(r.base_lntt)} />
            <MetricCard label="LNTT mới" value={tyDongSan(r.new_lntt)} tone={r.delta_lntt >= 0 ? 'good' : 'bad'} hint={`Chênh lệch ${tyDongSan(r.delta_lntt)}`} />
            <MetricCard label="LNST mới" value={tyDongSan(r.new_lnst)} hint={`Chênh lệch ${tyDongSan(r.delta_lnst)}`} />
            <MetricCard label="CFO dự báo" value={tyDongSan(r.cfo_du_bao)} hint={`Hòa vốn ${tyDongSan(r.break_even_point)}`} />
          </div>
          <div className="grid g2">
            <ChartCard title="Tornado: tác động lên LNTT (tỷ đồng)">
              <ResponsiveContainer>
                <BarChart data={r.tornado_data} layout="vertical" margin={{ left: 90 }}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis type="number" /><YAxis type="category" dataKey="bien_so" width={110} />
                  <Tooltip formatter={(v) => tyDongSan(v)} /><Bar dataKey="delta_lntt" fill="#9274ff" />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
            <ChartCard title="Độ nhạy chuẩn: tác động lên LNTT khi biến tăng một mức cố định (tỷ đồng)">
              {(() => {
                // 1. Lấy dữ liệu từ Backend (hỗ trợ cả key do_nhay_chuan hoặc standard_sensitivity)
                const rawNhay = r.do_nhay_chuan || r.standard_sensitivity || [];

                // 2. Nếu Backend trả về rỗng, tự tính độ nhạy chuẩn (+1% lãi suất, +5% giá NVL, +2% tỷ giá) từ base_data
                const bd = base.data?.base_data || {};
                const duNo = Number(bd.du_no_vay || 0);
                const cogs = Number(bd.cogs || 0);
                const fxNet = Number(f.vi_the_ngoai_te_rong || 0);

                const duLieuBieuDo =
                  rawNhay.length > 0
                    ? rawNhay.map((d) => ({
                        nhan: d.kich_ban ? `${d.bien_so} (${d.kich_ban})` : d.bien_so || d.label,
                        delta_lntt: Number(d.delta_lntt ?? d.tac_dong ?? d.value ?? 0),
                      }))
                    : [
                        {
                          nhan: 'Lãi suất (+1 điểm %)',
                          delta_lntt: -0.01 * duNo * f.ty_le_vay_tha_noi,
                        },
                        {
                          nhan: 'Giá NVL (+5%)',
                          delta_lntt: -0.05 * cogs * f.ty_trong_nvl,
                        },
                        {
                          nhan: 'Tỷ giá (+2%)',
                          delta_lntt: -0.02 * fxNet,
                        },
                      ];

                return (
                  <ResponsiveContainer width="100%" height={240}>
                    <BarChart data={duLieuBieuDo} layout="vertical" margin={{ left: 20, right: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                      <XAxis type="number" domain={['auto', 'auto']} />
                      <YAxis type="category" dataKey="nhan" width={150} tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(v) => [tyDongSan(v), 'Tác động LNTT']} />
                      <Bar dataKey="delta_lntt" fill="#1de2cf" radius={[4, 4, 4, 4]} />
                    </BarChart>
                  </ResponsiveContainer>
                );
              })()}
            </ChartCard>
            <TableCard title="Giả định của mô hình">
              <ul className="pad">{r.gia_dinh.map((g) => <li key={g}>{g}</li>)}</ul>
              {out.data.nhap_tay?.length > 0 && <p className="pad muted small">Giá trị nhập tay: {out.data.nhap_tay.join(', ')}</p>}
            </TableCard>
          </div>
        </>
      )}
    </>
  );
}
