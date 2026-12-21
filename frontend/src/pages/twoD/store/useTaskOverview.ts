import { localizedRecord } from "../../../utils/translate";
import { useEffect } from "react";
import { create } from "zustand";
import { api } from "../../../api/client";
import { showNotification } from "../../../state/notifications";

export type Task = {
  id: string;
  goal: string;
  created: number;
  deadline?: number;
  limits?: { minutes: number; generations: number; retries: number };
  used?: { generations: number; retries: number };
  state: "queued" | "running" | "paused" | "completed" | "failed" | "expired" | "cancelled";
  events: { text: string }[];
  pending: { label: string; state: string; progress?: [number, number] | null; queue_id?: number | null; kind?: string; model?: string; source?: string | null; end_image?: string | null } | null;
  assets: Record<string, { kind: string; label: string; path: string; model?: string; source?: string | null; end_image?: string }>;
  report?: string;
  scenes?: string[];
  batch?: { total: number; prepared: number; queued: number; queue: boolean;
            prompts: { label: string; prompt: string }[] };
};

export const TASK_LABEL: Record<Task["state"], string> = localizedRecord({
  queued: "additional.re667b7ab0cd6", running: "additional.rde8160faf058", paused: "additional.r0cf0c04e4f84",
  completed: "additional.r0dbadb331f6c", failed: "additional.r82e75e58f9a6", expired: "additional.rd4537cb9f4ac", cancelled: "additional.r85e2d0874200",
});

const isActive = (task: Task) => ["queued", "running", "paused"].includes(task.state);
const store = create<{ tasks: Task[]; error: string; busy: boolean }>(() => ({
  tasks: [], error: "", busy: false,
}));

// Live Core and the chat overview share one request loop per browser window.
let subscribers = 0;
let refreshing = false;
let refreshPending = false;
let revision = 0;

async function refresh() {
  if (!subscribers) return;
  if (refreshing || store.getState().busy) { refreshPending = true; return; }
  refreshPending = false;
  refreshing = true;
  const requestRevision = revision;
  try {
    const result = await api<{ tasks: Task[] }>("/api/twod/tasks");
    if (subscribers && requestRevision === revision) {
      store.setState({ tasks: result.tasks, error: "" });
    }
  } catch (e) {
    if (subscribers && requestRevision === revision) {
      store.setState({ error: (e as Error).message });
    }
  } finally {
    refreshing = false;
    if (refreshPending && subscribers) {
      refreshPending = false;
      void refresh();
    }
  }
}

function visible() {
  if (!document.hidden) void refresh();
}

async function control(taskId: string, action: "pause" | "resume" | "cancel") {
  if (store.getState().busy) return;
  revision += 1; // Ignore any GET that began before this mutation.
  store.setState({ busy: true });
  try {
    const updated = await api<Task>(`/api/twod/tasks/${taskId}`, { action });
    store.setState((current) => ({
      tasks: current.tasks.map((item) => item.id === updated.id ? updated : item),
      error: "",
    }));
  } catch (e) {
    showNotification((e as Error).message, true);
  } finally {
    store.setState({ busy: false });
    void refresh();
  }
}

export function useTaskOverview() {
  const { tasks, error, busy } = store();
  useEffect(() => {
    subscribers += 1;
    if (subscribers === 1) {
      document.addEventListener("visibilitychange", visible);
      window.addEventListener("studio-tasks-changed", refresh);
      void refresh();
    }
    return () => {
      subscribers -= 1;
      if (!subscribers) {
        document.removeEventListener("visibilitychange", visible);
        window.removeEventListener("studio-tasks-changed", refresh);
      }
    };
  }, []);

  const active = tasks.filter(isActive);
  const task = active.find((item) => item.state === "running")
    ?? active.find((item) => item.state === "queued") ?? active[0];
  return { task, activeCount: active.length, error, busy, control };
}
