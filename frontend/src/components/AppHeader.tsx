import { LogOut, ShieldCheck, UserRound } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { Role } from "@/types/messages";

interface AppHeaderProps {
  email: string;
  role: Role;
  reconnecting: boolean;
  onLogout?: () => void;
  hideLogout?: boolean;
  variant?: "default" | "minimal";
}

export function AppHeader({
  email,
  role,
  reconnecting,
  onLogout,
  hideLogout,
  variant = "default",
}: AppHeaderProps) {
  const compact = variant === "minimal";
  return (
    <header className="sticky top-0 z-20 border-b bg-background/90 backdrop-blur">
      <div
        className={cn(
          "mx-auto flex max-w-[1400px] items-center justify-between gap-4 px-6",
          compact ? "py-2" : "py-3",
        )}
      >
        <div className="flex items-center gap-3">
          <div
            className={cn(
              "font-semibold tracking-tight text-foreground",
              compact ? "text-base" : "text-lg",
            )}
          >
            HE-Vision
          </div>
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium",
              role === "admin"
                ? "bg-primary/10 text-primary"
                : "bg-muted text-muted-foreground",
            )}
          >
            {role === "admin" ? (
              <ShieldCheck className="h-3 w-3" />
            ) : (
              <UserRound className="h-3 w-3" />
            )}
            {role}
          </span>
        </div>

        <div className="flex items-center gap-3">
          {!compact && email && (
            <span className="hidden max-w-[220px] truncate text-sm text-muted-foreground sm:inline">
              {email}
            </span>
          )}
          <ConnectionChip reconnecting={reconnecting} />
          {!hideLogout && onLogout && (
            <Button variant="ghost" size="sm" onClick={onLogout}>
              <LogOut className="h-4 w-4" />
              Log out
            </Button>
          )}
        </div>
      </div>
    </header>
  );
}

function ConnectionChip({ reconnecting }: { reconnecting: boolean }) {
  if (reconnecting) {
    return (
      <span
        role="status"
        aria-live="polite"
        className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-medium text-amber-700 dark:text-amber-400"
      >
        <span
          aria-hidden
          className="relative flex h-2 w-2"
        >
          <span className="absolute inline-flex h-full w-full rounded-full bg-amber-500/60 animate-pulse-dot" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-amber-500" />
        </span>
        Reconnecting…
      </span>
    );
  }
  return (
    <span
      role="status"
      aria-live="polite"
      className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-700 dark:text-emerald-400"
    >
      <span aria-hidden className="inline-flex h-2 w-2 rounded-full bg-emerald-500" />
      Connected
    </span>
  );
}
