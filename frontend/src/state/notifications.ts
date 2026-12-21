import { create } from "zustand";
import { translateServerMessage, translateUi } from "../utils/translate";

// At most three notices are visible; the rest wait for a free slot.
const VISIBLE_LIMIT = 3;
interface Notice {
  message: string;
  error?: boolean;
  n: number;
}
interface Confirmation {
  message: string;
  confirmLabel: string;
  destructive?: boolean;
  resolve: (v: boolean) => void;
}
interface S {
  notices: Notice[];
  pendingNotices: Notice[];
  positioning: number | null;
  clearingAll: boolean;
  confirmation: Confirmation | null;
  dismissNotice: (n: number) => void;
  finishPositioning: (n: number) => void;
  startBulkDismiss: () => void;
  finishBulkDismiss: () => void;
  resolveConfirmation: (v: boolean) => void;
}
function advanceNotices(s: Pick<S, "notices" | "pendingNotices" | "positioning" | "clearingAll">) {
  if (s.clearingAll || s.positioning !== null || s.notices.length >= VISIBLE_LIMIT || !s.pendingNotices.length) return s;
  const [next, ...rest] = s.pendingNotices;
  return { notices: [...s.notices, next], pendingNotices: rest, positioning: next.n, clearingAll: false };
}
export const useNotifications = create<S>((set) => ({
  notices: [],
  pendingNotices: [],
  positioning: null,
  clearingAll: false,
  confirmation: null,
  dismissNotice: (n) => set((s) => {
    if (!s.notices.some(b => b.n === n)) return s;
    const remaining = s.notices.filter(b => b.n !== n);
    return advanceNotices({ notices: remaining, pendingNotices: s.pendingNotices,
      positioning: s.positioning === n ? null : s.positioning, clearingAll: s.clearingAll });
  }),
  finishPositioning: (n) => set(s => s.positioning === n ? advanceNotices({
    notices: s.notices, pendingNotices: s.pendingNotices, positioning: null, clearingAll: s.clearingAll,
  }) : s),
  startBulkDismiss: () => set({ clearingAll: true, pendingNotices: [], positioning: null }),
  finishBulkDismiss: () => set(s => advanceNotices({
    notices: s.notices, pendingNotices: s.pendingNotices, positioning: null, clearingAll: false,
  })),
  resolveConfirmation: (v) =>
    set((s) => {
      s.confirmation?.resolve(v);
      return { confirmation: null };
    }),
}));
let noticeCounter = 0;
export const showNotification = (text: string, isError?: boolean) => {
  const next = { message: isError ? translateServerMessage(text) : text, error: isError, n: ++noticeCounter };
  useNotifications.setState((s) => advanceNotices({
    notices: s.notices, pendingNotices: [...s.pendingNotices, next], positioning: s.positioning, clearingAll: s.clearingAll,
  }));
};
export const confirmAction = (text: string, confirmLabel = translateUi("commonActions.yes"), destructive = false) =>
  new Promise<boolean>((resolve) =>
    useNotifications.setState({ confirmation: { message: text, confirmLabel: confirmLabel, destructive: destructive, resolve } }),
  );
// hata mesajini bildirip yutar
export const runWithNotification = async (f: () => Promise<unknown>, successMessage?: string) => {
  try {
    await f();
    if (successMessage) showNotification(successMessage);
    return true;
  } catch (e) {
    showNotification((e as Error).message, true);
    return false;
  }
};
