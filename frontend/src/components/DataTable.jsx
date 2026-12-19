/** Bảng chung: cột cấu hình dạng {key, label, render?, align?}. */
export function DataTable({ columns, rows, rowKey, empty = 'Không có dòng nào.' }) {
  if (!rows || rows.length === 0) return <p className="muted pad">{empty}</p>;
  return (
    <table className="tbl">
      <thead>
        <tr>{columns.map((c) => <th key={c.key} className={c.align || ''}>{c.label}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={rowKey ? rowKey(r, i) : i}>
            {columns.map((c) => (
              <td key={c.key} className={c.align || ''}>{c.render ? c.render(r[c.key], r) : (r[c.key] ?? '—')}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
