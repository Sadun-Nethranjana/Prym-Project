import { useState } from "react";
import { UserRound, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import type { Role } from "@/types/messages";

interface Props {
  onLogin: (email: string, role: Role) => void;
  error?: string;
  disabled?: boolean;
}

export function LoginView({ onLogin, error, disabled }: Props) {
  const [email, setEmail] = useState("");
  const trimmed = email.trim();
  const canSubmit = trimmed.length > 0 && !disabled;

  return (
    <div className="flex min-h-screen items-center justify-center bg-grid p-6">
      <Card className="w-full max-w-lg">
        <CardHeader className="space-y-2">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-accent text-accent-foreground">
            <UserRound className="h-7 w-7" />
          </div>
          <CardTitle className="text-center text-3xl">HE-Vision</CardTitle>
          <CardDescription className="text-center text-base">
            Defect detection for hook-and-eye tape production lines
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-6"
            onSubmit={(e) => {
              e.preventDefault();
              if (canSubmit) onLogin(trimmed, "worker");
            }}
          >
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                placeholder="worker@prym.local"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={disabled}
                autoFocus
              />
            </div>

            <Button
              type="submit"
              size="xl"
              className="w-full"
              disabled={!canSubmit}
            >
              <UserRound className="h-5 w-5" />
              Worker Login
            </Button>

            <Button
              type="button"
              size="xl"
              variant="outline"
              className="w-full"
              disabled={!canSubmit}
              onClick={() => onLogin(trimmed, "admin")}
            >
              <ShieldCheck className="h-5 w-5" />
              Admin Login
            </Button>

            {error && (
              <p
                role="alert"
                className="rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
              >
                {error}
              </p>
            )}
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
