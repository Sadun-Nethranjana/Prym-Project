import { motion, useMotionValue, useTransform, animate } from "framer-motion";
import { useEffect, useState } from "react";
import { Square, Activity } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { Role, RowFields } from "@/types/messages";

interface Props {
  email: string;
  role: Role;
  salesOrder: string;
  lineItem: string;
  row?: RowFields;
  count: number;
  reconnecting?: boolean;
  onStop: () => void;
  onLogout: () => void;
}

function AnimatedCounter({ value }: { value: number }) {
  const mv = useMotionValue(value);
  const rounded = useTransform(mv, (v) => Math.round(v).toString());

  useEffect(() => {
    const controls = animate(mv, value, {
      duration: 0.45,
      ease: "easeOut",
    });
    return controls.stop;
  }, [mv, value]);

  return (
    <motion.span className="tabular-nums">{rounded}</motion.span>
  );
}

function ContextTile({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-md border bg-muted/40 px-3 py-2">
      <div className="text-[10px] uppercase tracking-wide text-muted-foreground">
        {label}
      </div>
      <div className="mt-0.5 truncate text-sm font-semibold text-foreground">
        {value}
      </div>
    </div>
  );
}

function formatElapsed(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${m}m ${s.toString().padStart(2, "0")}s`;
}

export function DetectionView({
  email,
  role,
  salesOrder,
  lineItem,
  row,
  count,
  reconnecting,
  onStop,
  onLogout,
}: Props) {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    const start = Date.now();
    const id = setInterval(() => setElapsedMs(Date.now() - start), 1000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="flex min-h-screen flex-col bg-grid">
      <AppHeader
        email={email}
        role={role}
        reconnecting={reconnecting ?? false}
        onLogout={onLogout}
        hideLogout
        variant="minimal"
      />
      <main className="flex flex-1 items-center justify-center p-6">
        <Card className="w-full max-w-3xl">
          <CardHeader>
            <div className="flex items-center gap-2">
              <span aria-hidden className="relative flex h-3 w-3">
                <span className="absolute inline-flex h-full w-full rounded-full bg-primary/60 animate-pulse-dot" />
                <span className="relative inline-flex h-3 w-3 rounded-full bg-primary" />
              </span>
              <CardTitle>Detection in progress</CardTitle>
            </div>
          </CardHeader>
          <CardContent className="space-y-8">
            {/* Context strip */}
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <ContextTile label="Sales Order" value={salesOrder} />
              <ContextTile label="Line Item" value={lineItem} />
              {row && (
                <>
                  <ContextTile label="Product" value={row.product} />
                  <ContextTile label="Quantity" value={row.quantity} />
                </>
              )}
            </div>

            {/* Counter */}
            <div className="flex flex-col items-center justify-center rounded-2xl border bg-gradient-to-b from-accent/40 to-background py-14 text-center">
              <div className="flex items-center gap-2 text-sm font-medium uppercase tracking-widest text-muted-foreground">
                <Activity className="h-4 w-4" /> Defect count
              </div>
              <div className="mt-4 text-8xl font-bold tracking-tight text-primary md:text-9xl">
                <AnimatedCounter value={count} />
              </div>
              <div className="mt-3 text-sm text-muted-foreground tabular-nums">
                Running for {formatElapsed(elapsedMs)}
              </div>
            </div>

            <Button
              variant="destructive"
              size="xl"
              className="w-full"
              onClick={() => setConfirmOpen(true)}
            >
              <Square className="h-5 w-5" fill="currentColor" />
              Stop detection
            </Button>
          </CardContent>
        </Card>
      </main>

      <ConfirmDialog
        open={confirmOpen}
        title="Stop detection?"
        description={
          <>
            <strong className="font-semibold text-foreground">{count}</strong>{" "}
            {count === 1 ? "defect" : "defects"} will be saved to the production
            sheet. This run cannot be resumed.
          </>
        }
        confirmLabel="Stop detection"
        cancelLabel="Keep running"
        confirmVariant="destructive"
        confirmDisabled={reconnecting}
        onConfirm={() => {
          onStop();
          setConfirmOpen(false);
        }}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
