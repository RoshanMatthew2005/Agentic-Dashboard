import {
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import { useMemo, useState } from "react";
import { formatCellValue } from "@/utils/formatters";

/** TanStack Table treats `.` in accessorKey as nested paths; use top-level key lookup. */
function getRowValue(row: Record<string, unknown>, key: string): unknown {
  return row[key];
}

interface ColDef {
  header: string;
  accessorKey: string;
  format?: string;
}

interface Props {
  columns: ColDef[];
  rows: Record<string, unknown>[];
  sortable?: boolean;
  paginate?: boolean;
  pageSize?: number;
  colorScheme: string[];
}

export function DataTableWidget({
  columns: colDefs,
  rows,
  sortable = true,
  paginate = true,
  pageSize = 25,
  colorScheme: _unused,
}: Props) {
  void _unused;
  const [sorting, setSorting] = useState<SortingState>([]);

  const data = useMemo(
    () => (Array.isArray(rows) ? rows : []) as Record<string, unknown>[],
    [rows],
  );

  // Falsy pageSize (e.g. JSON confusion / 0) makes pagination slice(0,0) → empty tbody.
  const safePageSize = Math.max(
    1,
    Math.min(500, Number.isFinite(Number(pageSize)) && Number(pageSize) > 0
      ? Number(pageSize)
      : 25),
  );

  const usePagination =
    Boolean(paginate) && data.length > safePageSize;

  const columns = useMemo<ColumnDef<Record<string, unknown>>[]>(
    () =>
      colDefs.map((col) => {
        const key = col.accessorKey;
        return {
          id: key,
          accessorFn: (row) => getRowValue(row, key),
          header: ({ column }) => (
            <button
              type="button"
              className="flex items-center gap-1 text-left text-xs font-semibold uppercase tracking-wider text-gray-500 hover:text-gray-900"
              onClick={() => sortable && column.toggleSorting()}
            >
              {col.header}
              {sortable && <ArrowUpDown className="h-3 w-3 opacity-40" />}
            </button>
          ),
          cell: ({ getValue }) => {
            const val = getValue();
            const type = col.format ?? "string";
            return (
              <span className="text-sm text-gray-700">
                {formatCellValue(val, type, null)}
              </span>
            );
          },
        };
      }),
    [colDefs, sortable],
  );

  const table = useReactTable({
    data,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: usePagination ? getPaginationRowModel() : undefined,
    initialState: {
      pagination: { pageSize: safePageSize },
    },
    autoResetPageIndex: true,
  });

  const pg = table.getState().pagination;
  const effectivePageSize = pg.pageSize || safePageSize;

  const visibleStart = pg.pageIndex * effectivePageSize + 1;
  const visibleEnd = Math.min(
    (pg.pageIndex + 1) * effectivePageSize,
    data.length,
  );

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-xl border border-gray-100 bg-white/80 shadow-sm backdrop-blur-sm">
        <table className="w-full text-left">
          <thead className="sticky top-0 z-10">
            {table.getHeaderGroups().map((hg) => (
              <tr
                key={hg.id}
                className="border-b border-gray-100 bg-gradient-to-r from-slate-50 to-violet-50/40"
              >
                {hg.headers.map((header) => (
                  <th key={header.id} className="px-4 py-3">
                    {header.isPlaceholder
                      ? null
                      : flexRender(
                          header.column.columnDef.header,
                          header.getContext(),
                        )}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((row, rowIdx) => (
              <tr
                key={row.id}
                className={`border-b border-gray-50 transition-colors hover:bg-blue-50/50 ${
                  rowIdx % 2 === 1 ? "bg-gray-50/40" : ""
                }`}
              >
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="px-4 py-3">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Footer: row count always visible, pagination only when needed */}
      <div className="flex items-center justify-between px-1">
        <span className="text-xs text-gray-400">
          {usePagination
            ? `Showing ${visibleStart}–${visibleEnd} of ${data.length} rows`
            : `${data.length} row${data.length === 1 ? "" : "s"}`}
        </span>

        {usePagination && table.getPageCount() > 1 && (
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => table.previousPage()}
              disabled={!table.getCanPreviousPage()}
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-gray-200 text-gray-500 transition-colors hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span className="px-2 text-xs text-gray-500">
              {pg.pageIndex + 1} / {table.getPageCount()}
            </span>
            <button
              type="button"
              onClick={() => table.nextPage()}
              disabled={!table.getCanNextPage()}
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-gray-200 text-gray-500 transition-colors hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
