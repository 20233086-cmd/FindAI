import { useState } from 'react';
import { api } from '../api';
import { useApp } from '../context/AppContext';
import { useAsync } from '../utils/useAsync';
import { Async, Badge, NeedSelection } from '../components/State';
import { Card, TableCard } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { PageHead } from '../components/PageHead';

/** Markdown tối giản: tiêu đề #### và đoạn văn; không render HTML thô. */
function Markdown({ text }) {
  return (
    <div className="md">
      {String(text || '').split(/\n{2,}/).map((blk, i) => blk.split('\n').map((ln, j) => (
        ln.startsWith('#') ? <h4 key={`${i}-${j}`}>{ln.replace(/^#+\s*/, '')}</h4> : <p key={`${i}-${j}`}>{ln}</p>
      )))}
    </div>
  );
}

export default function Summary() {
  const { thamSo } = useApp();
  const [llm, setLlm] = useState(false);
  const res = useAsync(() => api.summary.tomTat({ ...thamSo, dung_llm: llm }), [thamSo?.ma_dn, thamSo?.ky, llm], !!thamSo);
  if (!thamSo) return <NeedSelection />;
  return (
    <>
      <PageHead title="Tóm tắt điều hành" desc="Mọi con số trong bản tóm tắt phải truy được về dữ liệu nguồn (cổng kiểm tra số)." />
      <label className="row"><span><input type="checkbox" style={{ width: 'auto' }} checked={llm} onChange={(e) => setLlm(e.target.checked)} /> Dùng LLM viết lại (bản viết lại chứa số lạ sẽ bị loại)</span></label>
      <Async res={res}>
        {(d) => (
          <div className="grid g2">
            <Card title={`${d.ma_dn} · ${d.ky}`} subtitle={`${d.word_count} từ · nguồn: ${d.nguon_van_ban === 'llm' ? 'LLM' : 'mẫu xác định'}`}
              actions={<Badge tone={d.audit_passed ? 'good' : 'bad'}>{d.audit_passed ? 'Qua kiểm số' : 'Chưa qua kiểm số'}</Badge>}>
              <Markdown text={d.summary_text} />
              {d.viet_lai && d.viet_lai !== 'khong_dung' && <p className="muted small">Viết lại: {d.viet_lai}</p>}
            </Card>
            <TableCard title="Nhật ký kiểm số">
              <DataTable rows={d.audit_log} rowKey={(r, i) => `${r.val_text}-${i}`} columns={[
                { key: 'val_text', label: 'Số' }, { key: 'metric', label: 'Chỉ tiêu nguồn' },
                { key: 'status', label: 'Kết quả', render: (v) => <Badge tone={v === 'MATCHED' ? 'good' : 'bad'}>{v === 'MATCHED' ? 'Khớp' : 'Không khớp'}</Badge> }]} />
            </TableCard>
          </div>
        )}
      </Async>
    </>
  );
}
