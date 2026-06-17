import { useCallback, useEffect, useRef, useState } from "react";
import type { ClientMsg, ServerMsg } from "@/types/messages";

type Status = "connecting" | "open" | "reconnecting" | "closed";

interface Options {
  onMessage: (msg: ServerMsg) => void;
  url?: string;
}

/**
 * Typed WebSocket client for /ws/ui with exponential-backoff reconnect.
 * Vite proxies /ws → ws://localhost:8000 in dev; in production the same
 * origin serves both frontend and backend.
 *
 * StrictMode-safe: every effect run owns its socket, timer, and cancel flag
 * via closure (not refs), so the dev-mode mount→cleanup→mount cycle cannot
 * orphan sockets or leave a stale onclose armed to trigger a reconnect.
 */
export function useUiSocket({ onMessage, url }: Options) {
  // Default to the page host so remote devices connect back to the server
  // that served the page. Falls back to localhost:8000 in non-browser envs.
  const defaultHost = typeof window !== "undefined" ? window.location.hostname : "127.0.0.1";
  const wsScheme = typeof window !== "undefined" && window.location.protocol === "https:" ? "wss" : "ws";
  const wsDefault = `${wsScheme}://${defaultHost}:8000/ws/ui`;
  const wsUrl = url ?? wsDefault;

  const [status, setStatus] = useState<Status>("connecting");
  const wsRef = useRef<WebSocket | null>(null);
  const onMessageRef = useRef(onMessage);

  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    let cancelled = false;
    let activeWs: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let retry = 0;

    const connect = () => {
      if (cancelled) return;
      const ws = new WebSocket(wsUrl);
      activeWs = ws;
      wsRef.current = ws;
      setStatus(retry === 0 ? "connecting" : "reconnecting");

      ws.onopen = () => {
        if (cancelled) {
          ws.close();
          return;
        }
        retry = 0;
        setStatus("open");
      };

      ws.onmessage = (e) => {
        if (cancelled) return;
        try {
          const msg = JSON.parse(e.data) as ServerMsg;
          onMessageRef.current(msg);
        } catch {
          /* ignore malformed frames */
        }
      };

      ws.onclose = () => {
        if (cancelled || ws !== activeWs) return;
        activeWs = null;
        setStatus("reconnecting");
        // Cap at 30s; jitter avoids thundering-herd reconnects.
        const delay = Math.min(1000 * 2 ** retry, 30_000) + Math.random() * 250;
        retry += 1;
        reconnectTimer = setTimeout(connect, delay);
      };

      ws.onerror = () => {
        // Browser fires onclose right after onerror — let onclose drive reconnect.
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer !== undefined) clearTimeout(reconnectTimer);
      const ws = activeWs;
      activeWs = null;
      if (ws) {
        // Detach handlers BEFORE close so the resulting onclose can't fire and
        // schedule a stale reconnect after the next mount has already started.
        ws.onopen = null;
        ws.onmessage = null;
        ws.onclose = null;
        ws.onerror = null;
        try {
          ws.close();
        } catch {
          /* ignore */
        }
      }
      if (wsRef.current === ws) wsRef.current = null;
    };
  }, [wsUrl]);

  const send = useCallback((msg: ClientMsg) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(msg));
    }
  }, []);

  return { status, send };
}
