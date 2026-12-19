import { useRef, useState } from 'react';
import { api } from '../api';
import { useApp } from '../context/AppContext';
import { Card } from '../components/Card';
import { Badge, ErrorBox } from '../components/State';
import { PageHead } from '../components/PageHead';

const GOI_Y = [
  'Tại sao biên lợi nhuận gộp giảm?',
  'Doanh nghiệp này còn bao nhiêu dư địa vay nợ?',
  'Dòng tiền kinh doanh năm nay là bao nhiêu?',
];

// Hàm hỗ trợ bóc tách nguồn trích dẫn từ nội dung trả lời (nếu luồng SQL không trả về mảng trich_dan)
function layDanhSachTrichDan(r) {
  if (r.trich_dan && r.trich_dan.length > 0) {
    return r.trich_dan;
  }
  if (!r.tra_loi) return [];

  // Tìm các mẫu dạng [ten_file.pdf, trang 42] hoặc [ten_file.pdf, trang 42-45]
  const regex = /\[([^\]]+\.(?:pdf|xlsx?|docx?|csv)),\s*trang\s*(\d+)(?:\s*[-–]\s*(\d+))?\]/gi;
  const parsed = [];
  const seen = new Set();
  let match;

  while ((match = regex.exec(r.tra_loi)) !== null) {
    const tep = match[1].trim();
    const trang_bat_dau = Number(match[2]);
    const trang_ket_thuc = match[3] ? Number(match[3]) : trang_bat_dau;
    const key = `${tep}-${trang_bat_dau}-${trang_ket_thuc}`;

    if (!seen.has(key)) {
      seen.add(key);
      parsed.push({
        chunk_id: `sql-cite-${key}`,
        loai: 'so_lieu',
        muc: 'Số liệu BCTC',
        tep,
        trang_bat_dau,
        trang_ket_thuc,
      });
    }
  }
  return parsed;
}

export default function Chat() {
  const { maDn, ky } = useApp();
  const [msgs, setMsgs] = useState([]);
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const end = useRef(null);

  async function gui(text) {
    const cau_hoi = (text ?? q).trim();
    if (!cau_hoi || busy) return;
    setQ('');
    setError(null);
    setBusy(true);
    setMsgs((m) => [...m, { role: 'user', text: cau_hoi }]);
    try {
      const r = await api.rag.chat({
        cau_hoi,
        ma_dn: maDn || null,
        ky: ky === '' ? null : Number(ky),
        k: 5,
      });
      setMsgs((m) => [...m, { role: 'bot', r }]);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      setTimeout(() => end.current?.scrollIntoView({ behavior: 'smooth' }), 50);
    }
  }

  return (
    <>
      <PageHead
        title="Hỏi đáp tiếng Việt"
        desc="Trả lời dựa trên số liệu có cấu trúc và thuyết minh BCTC, kèm trích dẫn trang."
      />
      <Card>
        <div className="chat">
          <div className="msgs">
            {msgs.length === 0 && (
              <p className="muted">
                Thử hỏi:{' '}
                {GOI_Y.map((g) => (
                  <button key={g} className="btn small ghost" onClick={() => gui(g)}>
                    {g}
                  </button>
                ))}
              </p>
            )}
            {msgs.map((m, i) => {
              if (m.role === 'user') {
                return (
                  <div key={i} className="msg user">
                    {m.text}
                  </div>
                );
              }

              const danhSachTrichDan = layDanhSachTrichDan(m.r);
              const laCauTuChoi =
                !m.r.tra_loi ||
                m.r.tra_loi.toLowerCase().includes('không tìm thấy trong dữ liệu đã nạp');

              const hienDaKiemSo = m.r.da_kiem_so === true && !laCauTuChoi;

              const khongCoNguon =
                danhSachTrichDan.length === 0 &&
                m.r.tra_loi &&
                !m.r.can_lam_ro &&
                !hienDaKiemSo &&
                !laCauTuChoi;

              return (
                <div key={i} className="msg bot">
                  {m.r.tra_loi}
                  {m.r.canh_bao_so?.length > 0 && (
                    <p>
                      <Badge tone="warn">Số chưa kiểm chứng</Badge> {m.r.canh_bao_so.join(', ')}
                    </p>
                  )}
                  {hienDaKiemSo && (
                    <p>
                      <Badge tone="good">Đã kiểm số</Badge>
                    </p>
                  )}
                  {m.r.llm_ok === false && (
                    <p>
                      <Badge tone="warn">LLM không phản hồi, chỉ liệt kê số liệu</Badge>
                    </p>
                  )}
                  {m.r.gia_dinh?.map((g) => (
                    <p key={g} className="muted small">
                      Giả định: {g}
                    </p>
                  ))}
                  {danhSachTrichDan.length > 0 && (
                    <details open>
                      <summary className="small">
                        Nguồn trích dẫn ({danhSachTrichDan.length})
                      </summary>
                      <ul className="small">
                        {danhSachTrichDan.map((c) => (
                          <li key={c.chunk_id}>
                            <strong>{c.loai === 'so_lieu' ? 'Số liệu' : 'Thuyết minh'}</strong>:{' '}
                            {c.muc} — {c.tep}
                            {c.trang_bat_dau
                              ? `, trang ${c.trang_bat_dau}${
                                  c.trang_ket_thuc !== c.trang_bat_dau ? `–${c.trang_ket_thuc}` : ''
                                }`
                              : ''}
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                  {khongCoNguon && (
                    <p className="muted small">
                      Không có nguồn nào khớp câu hỏi này trong dữ liệu đã nạp.
                    </p>
                  )}
                </div>
              );
            })}
            {busy && <div className="msg bot">Đang trả lời…</div>}
            <div ref={end} />
          </div>
          <ErrorBox error={error} />
          <form
            className="row"
            onSubmit={(e) => {
              e.preventDefault();
              gui();
            }}
          >
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={`Hỏi về ${maDn || 'doanh nghiệp'} ${ky || ''}…`}
            />
            <button className="btn" disabled={busy || !q.trim()}>
              Gửi
            </button>
          </form>
        </div>
      </Card>
    </>
  );
}