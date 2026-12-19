import { useApp } from '../context/AppContext';

export function PageHead({ title, desc }) {
  const { maDn, ky } = useApp();
  return (
    <header className="page-head">
      <h1>{title}</h1>
      {desc && <p className="muted">{desc}</p>}
      {maDn && <span className="chip">{maDn} · {ky || '—'}</span>}
    </header>
  );
}
