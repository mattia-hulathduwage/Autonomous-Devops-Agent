import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ApiError, getContainerLogs } from "../api/client";
import type { LogLine } from "../api/types";

const LOG_POLL_MS = 1000;
const MAX_LINES = 2000;

interface Props {
  agentId: string;
  name: string;
}

/**
 * Live tail of one container's logs. Polling the Hub is also what keeps the
 * agent streaming this container, so the stream stops on its own once this
 * page is closed (the Hub drops the subscription after ~15s idle).
 */
export function LogViewer({ agentId, name }: Props) {
  const [lines, setLines] = useState<LogLine[]>([]);
  const [attached, setAttached] = useState(false);
  const [paused, setPaused] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  const cursor = useRef({ epoch: -1, lastSeq: 0 });
  const outputRef = useRef<HTMLPreElement>(null);
  const stickToBottom = useRef(true);

  useEffect(() => {
    if (paused) return;
    let cancelled = false;
    let timer: number | undefined;

    const tick = async () => {
      try {
        const { epoch, lastSeq } = cursor.current;
        const res = await getContainerLogs(agentId, name, lastSeq, epoch);
        if (cancelled) return;
        const fresh = res.epoch !== epoch;
        cursor.current = { epoch: res.epoch, lastSeq: res.last_seq };
        setAttached(res.epoch > 0);
        setError(null);
        if (fresh || res.lines.length > 0) {
          setLines((prev) => (fresh ? res.lines : [...prev, ...res.lines]).slice(-MAX_LINES));
        }
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 403) {
          setForbidden(true); // no point retrying; access only changes when a super user grants it
          return;
        }
        setError(err instanceof Error ? err.message : String(err));
      }
      if (!cancelled) timer = window.setTimeout(tick, LOG_POLL_MS);
    };

    tick();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [agentId, name, paused]);

  // Follow the tail unless the user has scrolled up to read something.
  useLayoutEffect(() => {
    const el = outputRef.current;
    if (el && stickToBottom.current) el.scrollTop = el.scrollHeight;
  }, [lines]);

  const onScroll = () => {
    const el = outputRef.current;
    if (el) stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
  };

  if (forbidden) {
    return (
      <section className="panel log-viewer">
        <div className="empty">You don't have access to this container's logs. Ask a super user to grant you access.</div>
      </section>
    );
  }

  const live = attached && !paused && !error;
  const statusText = error ? "Hub unreachable" : paused ? "Paused" : attached ? "Live" : "Loading…";

  return (
    <section className="panel log-viewer">
      <div className="log-viewer-header">
        <h2>Output</h2>
        <div className="log-viewer-controls">
          <span>
            <span className={`live-dot ${live ? "on" : "off"}`} />
            {statusText}
          </span>
          <button onClick={() => setPaused((p) => !p)}>{paused ? "Resume" : "Pause"}</button>
          <button onClick={() => setLines([])}>Clear</button>
        </div>
      </div>
      <pre className="log-output" ref={outputRef} onScroll={onScroll}>
        {lines.length === 0 ? (
          <span className="empty">{attached ? "No log output yet." : "Loading logs…"}</span>
        ) : (
          lines.map((l) => l.text).join("\n")
        )}
      </pre>
    </section>
  );
}
