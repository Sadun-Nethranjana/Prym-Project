import { useEffect, useRef, useState } from "react";
import { RefreshCcw, CalendarRange } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import type { AdminRow } from "@/types/messages";

interface Props {
  email: string;
  columns: string[];
  rows: AdminRow[];
  total: number;
  reconnecting?: boolean;
  /** Sales-Order:Line-Item keys that just ticked, used to flash their cells. */
  flashKeys: Set<string>;
  onApply: (startDate: string | undefined, endDate: string | undefined) => void;
  onLogout: () => void;
}

const SALES_ORDER_COL = "Sales Order";
const LINE_ITEM_COL = "Line Item";
const DEFECT_COUNT_COL = "Defect count";

function rowKey(row: AdminRow): string {
  return `${row[SALES_ORDER_COL] ?? ""}::${row[LINE_ITEM_COL] ?? ""}`;
}

export function AdminPanelView({
  email,
  columns,
  rows,
  total,
  reconnecting,
  flashKeys,
  onApply,
  onLogout,
}: Props) {
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const hasLoaded = useRef(false);

  // Pull the initial unfiltered dataset when the view first mounts.
  useEffect(() => {
    if (!hasLoaded.current) {
      hasLoaded.current = true;
      onApply(undefined, undefined);
    }
  }, [onApply]);

  const apply = (e: React.FormEvent) => {
    e.preventDefault();
    onApply(start || undefined, end || undefined);
  };

  const resetFilter = () => {
    setStart("");
    setEnd("");
    onApply(undefined, undefined);
  };

  return (
    <div className="flex min-h-screen flex-col bg-grid">
      <AppHeader
        email={email}
        role="admin"
        reconnecting={reconnecting ?? false}
        onLogout={onLogout}
      />

      {/* Section title */}
      <section className="mx-auto w-full max-w-[1400px] px-6 pt-6">
        <h1 className="text-xl font-semibold leading-none tracking-tight">
          Production dashboard
        </h1>
      </section>

      {/* Filter bar */}
      <section className="mx-auto w-full max-w-[1400px] px-6 pt-4">
        <form
          onSubmit={apply}
          className="flex flex-wrap items-end gap-4 rounded-xl border bg-card p-4 shadow-sm"
        >
          <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
            <CalendarRange className="h-4 w-4" />
            Del Date filter
          </div>
          <div className="space-y-1">
            <Label htmlFor="start">From</Label>
            <Input
              id="start"
              type="date"
              value={start}
              onChange={(e) => setStart(e.target.value)}
              className="h-10 w-44 text-base"
              disabled={reconnecting}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="end">To</Label>
            <Input
              id="end"
              type="date"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
              className="h-10 w-44 text-base"
              disabled={reconnecting}
            />
          </div>
          <Button type="submit" size="default" disabled={reconnecting}>
            <RefreshCcw className="h-4 w-4" /> Apply
          </Button>
          {(start || end) && (
            <Button
              type="button"
              variant="ghost"
              size="default"
              onClick={resetFilter}
              disabled={reconnecting}
            >
              Clear
            </Button>
          )}
          <div className="ml-auto text-sm text-muted-foreground">
            Showing <span className="font-medium text-foreground">{rows.length}</span> of{" "}
            <span className="font-medium text-foreground">{total}</span> rows
          </div>
        </form>
      </section>

      {/* Table */}
      <main className="mx-auto w-full max-w-[1400px] flex-1 px-6 py-6">
        <div className="overflow-auto rounded-xl border bg-card shadow-sm" style={{ maxHeight: "70vh" }}>
          <table className="w-full border-collapse text-sm">
            <thead className="sticky top-0 z-10 bg-muted/80 backdrop-blur">
              <tr>
                {columns.map((c) => (
                  <th
                    key={c}
                    className={cn(
                      "whitespace-nowrap border-b px-3 py-2 text-left font-medium text-muted-foreground",
                      c === DEFECT_COUNT_COL && "bg-primary/10 text-primary",
                    )}
                  >
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td
                    colSpan={columns.length || 1}
                    className="px-4 py-10 text-center text-muted-foreground"
                  >
                    No rows match this filter.
                  </td>
                </tr>
              ) : (
                rows.map((row) => {
                  const key = rowKey(row);
                  const isFlashing = flashKeys.has(key);
                  return (
                    <tr key={key} className="odd:bg-background even:bg-muted/30">
                      {columns.map((c) => {
                        const isDefect = c === DEFECT_COUNT_COL;
                        return (
                          <td
                            key={c}
                            className={cn(
                              "whitespace-nowrap border-b px-3 py-2",
                              isDefect && "font-medium tabular-nums text-primary",
                              isDefect && isFlashing && "animate-flash",
                            )}
                          >
                            {row[c] ?? ""}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </main>
    </div>
  );
}
