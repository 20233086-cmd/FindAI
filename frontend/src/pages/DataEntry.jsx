import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, Badge, ErrorBox } from '../components/State';
import { Card, TableCard } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';
import { ngayGio, soVN } from '../utils/format';

const TT = { chua_chay: ['', 'Chưa chạy'], dang_chay: ['info', 'Đang chạy'], xong: ['good', 'Hoàn tất'], loi: ['bad', 'Lỗi'] };

function Upload({ onDone }) {
  const [f, setF] = useState({ ma_dn: '', ky: new Date().getFullYear() - 1, pham_vi: 'hop_nhat' });
  const [file, setFile] = useState(null);
  const [st, setSt] = useState({ busy: false, error: null, ok: null });
  async function gui(e) {
    e.preventDefault();
    if (!file) return;
    setSt({ busy: true, error: null, ok: null });
    try {
      const r = await api.extract.uploadFile(file, { ...f, ma_dn: f.ma_dn.trim().toUpperCase() });
      setSt({ busy: false, error: null, ok: r }); onDone();
    } catch (error) { setSt({ busy: false, error, ok: null }); }
  }
  return (
    <Card title="Tải lên báo cáo tài chính" subtitle="PDF (có chữ hoặc scan) hoặc Excel">
      <form onSubmit={gui} className="grid">
        <div className="row">
          <label>Mã doanh nghiệp<input required value={f.ma_dn} onChange={(e) => setF({ ...f, ma_dn: e.target.value })} placeholder="FPT" /></label>
          <label>Năm<input required type="number" value={f.ky} onChange={(e) => setF({ ...f, ky: e.target.value })} /></label>
          <label>Phạm vi<select value={f.pham_vi} onChange={(e) => setF({ ...f, pham_vi: e.target.value })}><option value="hop_nhat">Hợp nhất</option><option value="rieng_le">Riêng lẻ</option></select></label>
        </div>
        <input type="file" accept=".pdf,.xlsx,.xls" onChange={(e) => setFile(e.target.files?.[0] || null)} />
        <button className="btn" disabled={!file || st.busy}>{st.busy ? 'Đang tải…' : 'Tải lên'}</button>
        <ErrorBox error={st.error} />
        {st.ok && <p><Badge tone="good">Đã lưu</Badge> {st.ok.ten_tep} ({soVN(st.ok.kich_thuoc / 1024, 0)} KB)</p>}
      </form>
    </Card>
  );
}

function PipelineCard({ onFinished }) {
  const [dapAn, setDapAn] = useState('');
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);
  const timer = useRef(null);
  const truoc = useRef(null);

  async function lam_moi() {
    try {
      const s = await api.pipeline.status();
      setStatus(s); setError(null);
      if (truoc.current === 'dang_chay' && s.trang_thai === 'xong') onFinished();
      truoc.current = s.trang_thai;
      return s;
    } catch (e) { setError(e); return null; }
  }
  useEffect(() => { lam_moi(); return () => clearInterval(timer.current); }, []); // eslint-disable-line
  useEffect(() => {
    clearInterval(timer.current);
    if (status?.trang_thai === 'dang_chay') timer.current = setInterval(lam_moi, 2000);
    return () => clearInterval(timer.current);
  }, [status?.trang_thai]); // eslint-disable-line

  async function chay() {
    setError(null);
    try { await api.pipeline.run(dapAn.trim() || null); truoc.current = 'dang_chay'; await lam_moi(); } catch (e) { setError(e); }
  }
  const t = status && TT[status.trang_thai];
  return (
    <Card title="Chạy pipeline" subtitle="Extract → Clean → Validate" actions={t && <Badge tone={t[0]}>{t[1]}</Badge>}>
      <div className="grid">
        <label>Tệp đáp án chuẩn (tùy chọn, đường dẫn trên máy chủ)<input value={dapAn} onChange={(e) => setDapAn(e.target.value)} placeholder="data/ground_truth/..." /></label>
        <button className="btn" onClick={chay} disabled={status?.trang_thai === 'dang_chay'}>Chạy pipeline</button>
        <ErrorBox error={error} />
        {status && (
          <div className="small">
            <p>Bước hiện tại: <strong>{status.buoc_hien_tai || '—'}</strong> · Bắt đầu: {ngayGio(status.bat_dau)} · Kết thúc: {ngayGio(status.ket_thuc)}</p>
            {status.loi && <p style={{ color: 'var(--red)' }}>{status.loi}</p>}
            {Object.entries(status.thong_ke || {}).map(([k, v]) => <p key={k} className="mono">{k}: {JSON.stringify(v)}</p>)}
          </div>
        )}
      </div>
    </Card>
  );
}

function Standards() {
  const { standards } = useApp();
  const [f, setF] = useState({ chuan_muc: 'VAS', bao_cao: 'BS', nhan: '', ma_so: '' });
  const [r, setR] = useState({ data: null, error: null });
  async function tra(e) {
    e.preventDefault();
    try { setR({ data: await api.standards.normalize({ ...f, ma_so: f.ma_so.trim() || null }), error: null }); } catch (error) { setR({ data: null, error }); }
  }
  return (
    <Card title="Tra cứu chuẩn mực kế toán" subtitle="Đưa nhãn chỉ tiêu về mã chuẩn nội bộ">
      <ul className="small">{standards.map((s) => <li key={s.ma}><strong>{s.ma}</strong>: {s.ten} · <Badge tone={s.muc_do_ho_tro === 'day_du' ? 'good' : 'warn'}>{s.muc_do_ho_tro === 'day_du' ? 'Đầy đủ' : 'Khung'}</Badge> {s.ghi_chu}</li>)}</ul>
      <form onSubmit={tra} className="grid">
        <div className="row">
          <label>Chuẩn mực<select value={f.chuan_muc} onChange={(e) => setF({ ...f, chuan_muc: e.target.value })}>{(standards.length ? standards : [{ ma: 'VAS' }]).map((s) => <option key={s.ma}>{s.ma}</option>)}</select></label>
          <label>Báo cáo<select value={f.bao_cao} onChange={(e) => setF({ ...f, bao_cao: e.target.value })}><option>BS</option><option>IS</option><option>CF</option></select></label>
          <label>Mã số (tùy chọn)<input value={f.ma_so} onChange={(e) => setF({ ...f, ma_so: e.target.value })} /></label>
        </div>
        <label>Nhãn chỉ tiêu<input required value={f.nhan} onChange={(e) => setF({ ...f, nhan: e.target.value })} placeholder="VD: Trade receivables / Phải thu khách hàng" /></label>
        <button className="btn">Tra cứu</button>
        <ErrorBox error={r.error} />
        {r.data && (
          <p>{r.data.ma_chuan ? <><Badge tone="good">{r.data.ma_chuan}</Badge> {r.data.ten_chuan}</> : <Badge tone="warn">Không khớp</Badge>}
            {' '}· độ tin cậy {soVN(r.data.do_tin_cay, 2)} · {r.data.cach_khop} <span className="muted small">{r.data.ghi_chu}</span></p>
        )}
      </form>
    </Card>
  );
}

export default function DataEntry() {
  const { reloadCatalog, health } = useApp();
  const files = useAsync(() => api.extract.files(), []);
  const lamMoi = () => { files.reload(); reloadCatalog(); health.reload(); };
  return (
    <>
      <PageHead title="Nhập dữ liệu" desc="Tải BCTC lên, chạy pipeline rồi quay lại các trang phân tích." />
      <div className="grid g2"><Upload onDone={files.reload} /><PipelineCard onFinished={lamMoi} /></div>
      <Async res={files} isEmpty={(d) => d.length === 0} emptyText="Chưa có tệp nào được tải lên.">
        {(rows) => (
          <TableCard title="Tệp đã tải lên">
            <DataTable rows={rows} rowKey={(r) => r.ten_tep} columns={[
              { key: 'ten_tep', label: 'Tệp' }, { key: 'ma_dn', label: 'Doanh nghiệp' }, { key: 'ky', label: 'Năm' },
              { key: 'pham_vi', label: 'Phạm vi' }, { key: 'dinh_dang', label: 'Định dạng' },
              { key: 'kich_thuoc', label: 'Kích thước', align: 'right', render: (v) => `${soVN(v / 1024, 0)} KB` }]} />
          </TableCard>
        )}
      </Async>
      <Standards />
    </>
  );
}
