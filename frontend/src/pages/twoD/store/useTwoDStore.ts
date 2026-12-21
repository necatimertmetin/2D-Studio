// TwoD panelinin durumu.
// Sohbet geçmişi sunucuda durur: telefon ve PC aynı sohbeti görür.
// Durum ortak SSE bağlantısından gelir.
// version değişince geçmiş yeniden çekilir.
import { create } from "zustand";
import { navigateToSection } from "../../../router/navigate";
import { archiveDraft, deleteArchivedDraft, getHistory, getStatus } from "../api";
import type { Draft, Message, TwoDStatus } from "../types";

interface TwoDState {
  isOpen: boolean;
  status: TwoDStatus | null;
  version: number;
  messages: Message[];
  drafts: Record<string, Draft>;
  archivedDrafts: Record<string, Draft>;
  deletedDraftIds: string[];
  // Yazılmakta olan mesajın görsel eklerinin kimlikleri.
  attachments: string[];
  // Gönderilip henüz sunucu geçmişine düşmemiş kullanıcı mesajı
  pendingMessage: Message | null;
  // Yazma kutusundaki metin; "Düzenle" gibi düğmeler de buraya yazar
  composerText: string;
  // Artınca yazma kutusu odaklanır
  focusRequest: number;
  // "Nete bak": yalnız sıradaki mesaj için, gönderince kapanır
  searchOnline: boolean;
}

export const useTwoDStore = create<TwoDState>(() => ({
  isOpen: false,
  status: null,
  version: -1,
  messages: [],
  drafts: {},
  archivedDrafts: {},
  deletedDraftIds: [],
  attachments: [],
  pendingMessage: null,
  composerText: "",
  focusRequest: 0,
  searchOnline: false,
}));

export const isWriting = (status: TwoDStatus | null) =>
  status?.state === "working";

async function loadHistory() {
  const history = await getHistory();
  useTwoDStore.setState({
    version: history.version,
    messages: history.messages,
    drafts: history.drafts ?? {},
    archivedDrafts: history.archived_drafts ?? {},
    deletedDraftIds: history.deleted_draft_ids ?? [],
    pendingMessage: null,
  });
}

let historyRequest: Promise<void> | null = null;
let wantedVersion: number | null = null;

export function acceptTwoDStatus(status: TwoDStatus) {
  wantedVersion = status.version;
  useTwoDStore.setState({ status });
  void syncHistory();
}

function syncHistory(): Promise<void> {
  if (historyRequest) return historyRequest;
  if (wantedVersion === null || wantedVersion === useTwoDStore.getState().version)
    return Promise.resolve();
  const target = wantedVersion;
  let success = false;
  historyRequest = loadHistory().then(() => { success = true; }).catch(() => {}).finally(() => {
    historyRequest = null;
    if (success && wantedVersion !== target) void syncHistory();
  });
  return historyRequest;
}

// Existing action handlers can request a one-shot refresh, never a timer.
export async function pollTwoD() {
  try { acceptTwoDStatus(await getStatus()); await syncHistory(); } catch { /* SSE reconnects */ }
}

export function startTwoD() {
  // The shared /api/events connection is started by main.tsx.
}

export function openTwoD(images?: string[]) {
  if (images) {
    setAttachments(images);
  }
  useTwoDStore.setState({ isOpen: true });
  navigateToSection("2d");
  pollTwoD();
}

export function closeTwoDPanel() {
  useTwoDStore.setState({ isOpen: false });
}

export function setAttachments(ids: string[]) {
  useTwoDStore.setState({ attachments: ids });
  // Ayrı pencere açıksa o da görsün (separateWindow.ts dinler)
  window.dispatchEvent(new CustomEvent("twod-attachments", { detail: ids }));
}

export function toggleSearchOnline() {
  useTwoDStore.setState((s) => ({ searchOnline: !s.searchOnline }));
}

export function setComposerText(text: string) {
  useTwoDStore.setState({ composerText: text });
}

// Metni yazma kutusuna koyar ve kutuyu odaklar
export function fillComposer(text: string, images?: string[]) {
  useTwoDStore.setState((s) => ({
    composerText: text,
    focusRequest: s.focusRequest + 1,
  }));
  if (images) setAttachments(images);
}


export async function moveDraftToArchive(draft: Draft, archived: boolean) {
  await archiveDraft(draft.id, draft.version, archived);
  await pollTwoD();
}

export async function removeArchivedDraft(draft: Draft) {
  await deleteArchivedDraft(draft.id, draft.version);
  await pollTwoD();
}
