import { StopCircle } from 'lucide-react';
import { AppHeader } from '@/components/AppHeader';
import { Button } from '@/components/ui/button';
import type { Role, RowFields } from '@/types/messages';

interface Props {
  email: string;
  role: Role;
  salesOrder: string;
  lineItem: string;
  row?: RowFields;
  count: number;
  reconnecting: boolean;
  onStop: () => void;
  onLogout: () => void;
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
  return (
    <div className="flex min-h-screen flex-col bg-gradient-to-br from-slate-50 to-slate-100">
      <AppHeader
        email={email}
        role={role}
        reconnecting={reconnecting}
        onLogout={onLogout}
      />

      <main className="flex flex-1 flex-col gap-6 p-6">
        {/* ORDER INFO */}
        {row && (
          <div className="mx-auto w-full max-w-6xl rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
              <div>
                <p className="font-semibold text-slate-700">Sales Order</p>
                <p className="text-slate-600">{salesOrder}</p>
              </div>
              <div>
                <p className="font-semibold text-slate-700">Line Item</p>
                <p className="text-slate-600">{lineItem}</p>
              </div>
              <div>
                <p className="font-semibold text-slate-700">Product</p>
                <p className="text-slate-600">{row.product}</p>
              </div>
              <div>
                <p className="font-semibold text-slate-700">Quantity</p>
                <p className="text-slate-600">{row.quantity}</p>
              </div>
            </div>
          </div>
        )}

        <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 lg:flex-row lg:items-start">
          {/* VIDEO FEED */}
          <div className="flex-1">
            <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
              <div className="flex items-center justify-between border-b border-slate-200 bg-slate-900 px-4 py-3">
                <span className="text-xs font-bold text-slate-400">Video Capture</span>
                <span className="font-mono text-sm font-bold text-red-400 animate-pulse">
                  ● LIVE
                </span>
              </div>
              <div className="aspect-video flex items-center justify-center bg-slate-950">
                <img
                  src={`http://${typeof window !== 'undefined' ? window.location.hostname : 'localhost'}:8000/video_feed`}
                  alt="Camera stream"
                  className="h-full w-full object-contain"
                />
              </div>
            </div>
          </div>

          {/* DEFECT COUNTER & CONTROLS */}
          <div className="w-full rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:w-80">
            <h3 className="mb-1 text-center text-xs font-bold uppercase tracking-widest text-slate-400">
              Defect Count
            </h3>
            <div className="my-6 text-center">
              <div className="text-9xl font-black text-red-600">{count}</div>
              <p className="mt-2 text-xs text-slate-500">
                Automated detection active
              </p>
            </div>

            <Button
              onClick={onStop}
              disabled={reconnecting}
              size="xl"
              className="w-full bg-red-600 hover:bg-red-700"
            >
              <StopCircle className="h-5 w-5" />
              Stop Detection
            </Button>
          </div>
        </div>
      </main>
    </div>
  );
}
