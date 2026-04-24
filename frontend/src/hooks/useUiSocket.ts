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
 */
export function useUiSocket({ onMessage, url }: Options) {
  const wsUrl =
    url ??
    `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/ws/ui`;

  const [status, setStatus] = useState<Status>("connecting");
  const wsRef = useRef<WebSocket | null>(null);
  const retryRef = useRef(0);
  const onMessageRef = useRef(onMessage);
  const closedByUser = useRef(false);

  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    closedByUser.current = false;

    const connect = () => {
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;
      setStatus(retryRef.current === 0 ? "connecting" : "reconnecting");

      ws.onopen = () => {
        retryRef.current = 0;
        setStatus("open");
      };

      ws.onmessage = (e) => {
        try {
          const msg = JSON.parse(e.data) as ServerMsg;
          onMessageRef.current(msg);
        } catch {
          /* ignore malformed frames */
        }
      };

      ws.onclose = () => {
        if (closedByUser.current) {
          setStatus("closed");
          return;
        }
        setStatus("reconnecting");
        const delay = Math.min(1000 * 2 ** retryRef.current, 30_000);
        retryRef.current += 1;
        setTimeout(connect, delay);
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();

    return () => {
      closedByUser.current = true;
      wsRef.current?.close();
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
