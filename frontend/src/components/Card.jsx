import { soVN } from '../utils/format';

/** Thẻ cơ sở. Các biến thể (MetricCard, ChartCard, TableCard) kế thừa bằng cách bọc lại và đổi phần thân. */
export function Card({ title, subtitle, actions, className = '', children }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h3>{title}</h3>}
            {subtitle && <p className="muted small">{subtitle}</p>}
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      <div className="card-body">{children}</div>
    </section>
  );
}

export function MetricCard({ label, value, hint, tone = '' }) {
  return (
    <Card className={`metric ${tone}`}>
      <span className="metric-label">{label}</span>
      <strong className="metric-value">{value ?? '—'}</strong>
      {hint && <span className="muted small">{hint}</span>}
    </Card>
  );
}

export function ChartCard({ title, subtitle, height = 280, children, actions }) {
  return (
    <Card title={title} subtitle={subtitle} actions={actions} className="chart-card">
      <div style={{ width: '100%', height }}>{children}</div>
    </Card>
  );
}

export function TableCard({ title, subtitle, actions, children }) {
  return (
    <Card title={title} subtitle={subtitle} actions={actions} className="table-card">
      <div className="table-wrap">{children}</div>
    </Card>
  );
}

export const demSo = (n) => soVN(n, 0);
