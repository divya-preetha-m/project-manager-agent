import { EmptyState } from "./ui";

/**
 * Lightweight table. `columns` = [{key, header, render(row), className}]
 */
export default function DataTable({ columns, rows, empty, rowKey = (row) => row.id, onRowClick }) {
  if (!rows?.length) return empty || <EmptyState title="Nothing to show yet" />;
  return (
    <div className="overflow-x-auto scroll-thin">
      <table className="min-w-full divide-y divide-ink-100">
        <thead className="table-head">
          <tr>
            {columns.map((column) => (
              <th key={column.key} className="px-4 py-3 font-semibold">
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-100 bg-white">
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={onRowClick ? "cursor-pointer transition hover:bg-ink-50" : ""}
            >
              {columns.map((column) => (
                <td key={column.key} className={`table-cell ${column.className || ""}`}>
                  {column.render ? column.render(row) : row[column.key] ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
