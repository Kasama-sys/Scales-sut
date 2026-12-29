// WebSocket with automatic reconnect (1 s, doubling up to 10 s), as a React hook.
import { useEffect, useRef, useState } from "react";
import type { UpdateMessage } from "../types";

/**
 * Opens ws(s)://<host><path> while `path` is not null.
 * `onMessage` gets every parsed message; `onStatus` is called with true/false on open/close.
 * Returns null while connecting the first time, then whether the socket is open.
 */
export function useLiveSocket(
  path: string | null,
  onMessage: (msg: UpdateMessage) => void,
  onStatus?: (up: boolean) => void,
): boolean | null {
  const [connected, setConnected] = useState<boolean | null>(null); // null = first connect in progress

  // Keep the latest callbacks without reopening the socket on every render.
  const msgRef = useRef(onMessage);
  const statusRef = useRef(onStatus);
  msgRef.current = onMessage;
  statusRef.current = onStatus;

  useEffect(() => {
    if (!path) return;
    const url = (window.location.protocol === "https:" ? "wss://" : "ws://") + window.location.host + path;
    let retry = 1000;
    let ws: WebSocket | null = null;
    let timer: number | undefined;
    let stopped = false;

    const open = () => {
      ws = new WebSocket(url);
      ws.onopen = () => {
        retry = 1000;
        setConnected(true);
        statusRef.current?.(true);
      };
      ws.onmessage = (e: MessageEvent<string>) => {
        try {
          msgRef.current(JSON.parse(e.data) as UpdateMessage);
        } catch (err) {
          console.error(err);
        }
      };
      ws.onclose = () => {
        if (stopped) return;
        setConnected(false);
        statusRef.current?.(false);
        timer = window.setTimeout(open, retry);
        retry = Math.min(retry * 2, 10000);
      };
    };
    open();

    return () => {
      stopped = true;
      window.clearTimeout(timer);
      ws?.close();
    };
  }, [path]);

  return connected;
}
