import { Card } from './Card';

export function Loading({ text = 'Đang tải dữ liệu…' }) {
  return <div className="state loading"><span className="spinner" />{text}</div>;
}

export function ErrorBox({ error, onRetry }) {
  if (!error) return null;
  return (
    <div className="state error" role="alert">
      <strong>Có lỗi:</strong> {error.message || String(error)}
      {onRetry && <button className="btn small" onClick={onRetry}>Thử lại</button>}
    </div>
  );
}

export function Empty({ text = 'Chưa có dữ liệu.' }) {
  return <div className="state empty">{text}</div>;
}

/** Bọc một kết quả useAsync: hiển thị tải / lỗi / rỗng, còn lại gọi children(data). */
export function Async({ res, children, isEmpty, emptyText }) {
  if (res.loading) return <Loading />;
  if (res.error) return <ErrorBox error={res.error} onRetry={res.reload} />;
  if (res.data == null || (isEmpty && isEmpty(res.data))) return <Empty text={emptyText} />;
  return children(res.data);
}

export function NeedSelection() {
  return <Card><Empty text="Hãy chọn doanh nghiệp và năm ở thanh bên." /></Card>;
}

export function Badge({ tone = '', children }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
