// TwoD sohbet panelinin sunucu uçları.
// Sohbet TwoD v2'de: app/twod/api.py (/api/twod/*). Oturum, LLM ayarı ve ComfyUI kapatma eski uçlarda.
import { api } from "../../api/client";
import { syncProductionPresets } from "./presets";
import type { History, LlmSettings, TwoDStatus } from "./types";

export const getStatus = () => api<TwoDStatus>("/api/twod/status");

export const getHistory = () => api<History>("/api/twod/history");

export const sendMessage = async (body: {
  text: string;
  images: string[];
  search: boolean;
  interrupt: boolean;
}, clip?: File) => {
  await syncProductionPresets();
  if (!clip) return api("/api/twod/send", body);
  const form = new FormData();
  form.set("text", body.text);
  form.set("search", String(body.search));
  form.set("interrupt", String(body.interrupt));
    form.set(/\.mp4$/i.test(clip.name) ? "video" : "audio", clip);
  for (const id of body.images) form.append("images", id);
  return api("/api/twod/send", form);
};

export const stopWriting = () => api("/api/twod/stop", {});

export const queueDraft = async (draftId: string, version: number) => {
  await syncProductionPresets();
  return api<{ ok: boolean; step: string }>("/api/twod/queue", {
    draft_id: draftId,
    version,
  });
};

export const clearChat = () => api("/api/twod/clear", {});

export const closeTwoD = () =>
  api<{ cpu_sabit?: boolean }>("/api/qwen_oturum", { islem: "bitir" });

export const closeComfy = () => api("/api/comfy_kapat", {});

export const getLlmSettings = () => api<LlmSettings>("/api/llm_model");

export const saveLlmSettings = (
  change: Partial<Pick<LlmSettings, "model">>,
) => api("/api/llm_model", change);

export const archiveDraft = (draftId: string, version: number, archived: boolean) =>
  api<History>("/api/twod/archive", { draft_id: draftId, version, archived });

export const deleteArchivedDraft = (draftId: string, version: number) =>
  api<History>("/api/twod/archive/delete", { draft_id: draftId, version });

export const favoriteDraft = (draftId: string, version: number, favorite: boolean, tragedy = false) =>
  api<History>("/api/twod/favorite", { draft_id: draftId, version, favorite, tragedy });
