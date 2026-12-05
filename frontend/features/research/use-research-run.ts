"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  createSession,
  executeSession,
  getSession,
  subscribeToEvents,
  TERMINAL_STATUSES,
  type ResearchEvent,
  type ResearchSessionDetail,
} from "@/lib/api";

export type RunPhase = "idle" | "starting" | "running" | "done" | "error";

export type ResearchRun = {
  phase: RunPhase;
  session: ResearchSessionDetail | null;
  events: ResearchEvent[];
  error: string | null;
  isSample: boolean;
};

const IDLE: ResearchRun = { phase: "idle", session: null, events: [], error: null, isSample: false };

/** Create a session, start execution, and follow its event stream, refreshing artifacts as agents finish. */
export function useResearchRun() {
  const [run, setRun] = useState<ResearchRun>(IDLE);
  const closeStream = useRef<(() => void) | null>(null);
  const generation = useRef(0);

  const stop = useCallback(() => {
    closeStream.current?.();
    closeStream.current = null;
  }, []);

  useEffect(() => stop, [stop]);

  const refresh = useCallback(async (id: string, token: number) => {
    const detail = await getSession(id);
    if (token !== generation.current) return;
    setRun((current) => ({
      ...current,
      session: detail,
      events: detail.events,
      phase: TERMINAL_STATUSES.includes(detail.status) ? "done" : current.phase,
    }));
  }, []);

  const start = useCallback(
    async (query: string) => {
      stop();
      const token = ++generation.current;
      setRun({ ...IDLE, phase: "starting" });
      try {
        const created = await createSession(query);
        if (token !== generation.current) return;
        setRun({ phase: "running", session: created, events: created.events, error: null, isSample: false });
        await executeSession(created.id);
        closeStream.current = subscribeToEvents(
          created.id,
          (event) => {
            if (token !== generation.current) return;
            setRun((current) =>
              current.events.some((e) => e.sequence === event.sequence)
                ? current
                : { ...current, events: [...current.events, event] },
            );
            if (event.type === "agent.completed" || event.type === "agent.failed") void refresh(created.id, token);
          },
          () => void refresh(created.id, token),
        );
      } catch (error) {
        if (token !== generation.current) return;
        setRun({ ...IDLE, phase: "error", error: error instanceof Error ? error.message : "Research failed to start" });
      }
    },
    [refresh, stop],
  );

  const open = useCallback(
    async (id: string) => {
      stop();
      const token = ++generation.current;
      setRun({ ...IDLE, phase: "starting" });
      try {
        const detail = await getSession(id);
        if (token !== generation.current) return;
        setRun({ phase: "done", session: detail, events: detail.events, error: null, isSample: false });
      } catch (error) {
        setRun({ ...IDLE, phase: "error", error: error instanceof Error ? error.message : "Could not load session" });
      }
    },
    [stop],
  );

  const showSample = useCallback(
    (session: ResearchSessionDetail) => {
      stop();
      generation.current += 1;
      setRun({ phase: "done", session, events: session.events, error: null, isSample: true });
    },
    [stop],
  );

  const reset = useCallback(() => {
    stop();
    generation.current += 1;
    setRun(IDLE);
  }, [stop]);

  return { run, start, open, showSample, reset };
}
