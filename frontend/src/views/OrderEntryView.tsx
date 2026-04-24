import { useState } from "react";
import { Search, CheckCircle2, AlertTriangle } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import type { Role } from "@/types/messages";

interface Props {
  email: string;
  role: Role;
  error?: string;
  stoppedBanner?: string;
  reconnecting: boolean;
  disabled?: boolean;
  onLookup: (salesOrder: string, lineItem: string) => void;
  onLogout: () => void;
}

export function OrderEntryView({
  email,
  role,
  error,
  stoppedBanner,
  reconnecting,
  disabled,
  onLookup,
  onLogout,
}: Props) {
  const [salesOrder, setSalesOrder] = useState("");
  const [lineItem, setLineItem] = useState("");

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (salesOrder.trim() && lineItem.trim()) {
      onLookup(salesOrder.trim(), lineItem.trim());
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-grid">
      <AppHeader
        email={email}
        role={role}
        reconnecting={reconnecting}
        onLogout={onLogout}
      />
      <main className="flex flex-1 items-center justify-center p-6">
        <Card className="w-full max-w-xl">
          <CardHeader>
            <CardTitle>Enter order</CardTitle>
            <CardDescription>
              Pick up the Sales Order and Line Item from your handbook.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={submit} className="space-y-6">
              <div className="space-y-2">
                <Label htmlFor="so">Sales Order</Label>
                <Input
                  id="so"
                  value={salesOrder}
                  onChange={(e) => setSalesOrder(e.target.value)}
                  disabled={disabled}
                  autoFocus
                />
                <p className="text-xs text-muted-foreground">Example: SO-1001</p>
              </div>

              <div className="space-y-2">
                <Label htmlFor="li">Line Item</Label>
                <Input
                  id="li"
                  value={lineItem}
                  onChange={(e) => setLineItem(e.target.value)}
                  disabled={disabled}
                />
                <p className="text-xs text-muted-foreground">Example: 10</p>
              </div>

              {stoppedBanner && (
                <p
                  role="status"
                  className="flex items-start gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-700 dark:text-emerald-400"
                >
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{stoppedBanner}</span>
                </p>
              )}

              {error && (
                <p
                  role="alert"
                  className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </p>
              )}

              <Button
                type="submit"
                size="xl"
                className="w-full"
                disabled={disabled || !salesOrder.trim() || !lineItem.trim()}
              >
                <Search className="h-5 w-5" />
                Look up order
              </Button>
            </form>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
