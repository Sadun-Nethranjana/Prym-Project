import { useState } from "react";
import { ArrowLeft, Play, Edit3 } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import type { Role, RowFields } from "@/types/messages";

interface Props {
  email: string;
  role: Role;
  reconnecting: boolean;
  salesOrder: string;
  lineItem: string;
  fields: RowFields;
  disabled?: boolean;
  onConfirm: () => void;
  onManualSave: (count: number) => void;
  onBack: () => void;
  onLogout: () => void;
}

function DetailTile({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border bg-muted/40 p-4">
      <div className="text-xs uppercase tracking-wide text-muted-foreground">
        {label}
      </div>
      <div className="mt-1 text-2xl font-semibold text-foreground">{value}</div>
    </div>
  );
}

export function OrderDetailsView({
  email,
  role,
  reconnecting,
  salesOrder,
  lineItem,
  fields,
  disabled,
  onConfirm,
  onManualSave,
  onBack,
  onLogout,
}: Props) {
  const [manualCount, setManualCount] = useState<string>(String(fields.defect_count ?? 0));
  return (
    <div className="flex min-h-screen flex-col bg-grid">
      <AppHeader
        email={email}
        role={role}
        reconnecting={reconnecting}
        onLogout={onLogout}
      />
      <main className="flex flex-1 items-center justify-center p-6">
        <Card className="w-full max-w-3xl">
        <CardHeader>
          <CardTitle>Order details</CardTitle>
          <CardDescription>
            Sales Order <span className="font-mono text-foreground">{salesOrder}</span>
            {" · "}Line Item <span className="font-mono text-foreground">{lineItem}</span>
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <DetailTile label="Product" value={fields.product} />
            <DetailTile label="Shade #" value={fields.shade_number} />
            <DetailTile label="Shade Name" value={fields.shade_name} />
            <DetailTile label="Hook Code" value={fields.hook_code} />
            <DetailTile label="Eye Code" value={fields.eye_code} />
            <DetailTile label="Quantity" value={fields.quantity} />
            <DetailTile
              label="Qty with tolerance"
              value={fields.qty_with_tolerance}
            />
            <DetailTile
              label="Current defects"
              value={fields.defect_count}
            />
          </div>

          <div className="space-y-1">
            <p className="rounded-md bg-accent/60 px-4 py-3 text-sm text-accent-foreground">
              Cross-check these against your handbook before confirming.
            </p>
            <p className="px-4 text-xs text-muted-foreground">
              Confirm starts live defect detection and saves counts to the production sheet in real time.
            </p>
          </div>

          <div className="grid gap-3 lg:grid-cols-[1fr_auto] lg:items-end">
            <div>
              <Label htmlFor="manual-defect-count">Manual defect count</Label>
              <Input
                id="manual-defect-count"
                type="number"
                min="0"
                value={manualCount}
                onChange={(e) => setManualCount(e.target.value)}
                disabled={disabled}
              />
            </div>
            <Button
              type="button"
              variant="outline"
              size="lg"
              className="w-full lg:w-auto"
              onClick={() => {
                const value = Number(manualCount);
                if (!Number.isFinite(value) || value < 0) {
                  return;
                }
                onManualSave(value);
              }}
              disabled={disabled || manualCount.trim() === ""}
            >
              <Edit3 className="h-5 w-5" />
              Manual defect count
            </Button>
          </div>

          <div className="flex gap-3">
            <Button
              variant="outline"
              size="lg"
              className="flex-1"
              onClick={onBack}
              disabled={disabled}
            >
              <ArrowLeft className="h-5 w-5" />
              Back
            </Button>
            <Button
              size="lg"
              className="flex-1"
              onClick={onConfirm}
              disabled={disabled}
            >
              <Play className="h-5 w-5" />
              Confirm & Start
            </Button>
          </div>
        </CardContent>
      </Card>
      </main>
    </div>
  );
}
