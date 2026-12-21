import type { TFunction } from "i18next";
import type { TwoDStatus } from "../types";

// TwoD akışındaki metinlerle ilgili küçük yardımcılar

export type StepKind = "thought" | "error" | "job" | "normal";

export function stepKind(text: string): StepKind {
  if (text.startsWith("💭")) return "thought";
  if (text.startsWith("Hata")) return "error";
  // TwoD v2 adımları büyük harfle başlıyor ("Sıraya eklendi: D1 …")
  if (/sıraya eklendi|güncellendi|kaldırıldı|TwoD kapanıyor/i.test(text)) {
    return "job";
  }
  return "normal";
}

export const STARTER_PROMPTS = [
  "Bunlarla ne yapabiliriz?",
  "Seçtiğim görseli videolaştır",
  "Son videoya ses ekle",
];

// TwoD'nın durum satırı.
// Görünen yazı TwoD'nın ağzından; teknik açıklama üstüne gelince (title) görünür.

export type StatusTone = "off" | "waiting" | "open" | "writing";

export interface StatusInfo {
  tone: StatusTone;
  friendly: string;
  technical: string;
  chip: string;
}

function whileWriting(status: TwoDStatus, t: TFunction): StatusInfo {
  if (!status.waiting) {
    return {
      tone: "writing",
      friendly: t("twoD.status.writing"),
      technical: t("twoD.status.runningOnGpu"),
      chip: t("twoD.status.writingChip"),
    };
  }

  const queued = status.session === "sirada";
  const closing = status.session === "kapaniyor" || status.session === "acik";
  return {
    tone: "waiting",
    friendly: t(queued ? "twoD.status.queued" : closing ? "twoD.status.resting" : "twoD.status.waking"),
    technical: t(queued ? "twoD.status.waitingForGpu" : closing ? "twoD.status.closingGpu" : "twoD.status.startingGpu"),
    chip: t("twoD.status.waitingChip"),
  };
}

export function statusInfo(status: TwoDStatus | null, t: TFunction): StatusInfo {
  if (!status) {
    return {
      tone: "off",
      friendly: "…",
      technical: t("system.noStatus"),
      chip: "2D",
    };
  }

  if (status.state === "working") return whileWriting(status, t);

  switch (status.session) {
    case "acik":
      return {
        tone: "open",
        friendly: t("twoD.status.ready"),
        technical: t("twoD.status.readyOnGpu"),
        chip: t("twoD.status.readyChip"),
      };
    case "sirada":
      return {
        tone: "waiting",
        friendly: t("twoD.status.queued"),
        technical: t("twoD.status.waitingForGpu"),
        chip: t("twoD.status.queuedChip"),
      };
    case "aciliyor":
      return {
        tone: "waiting",
        friendly: t("twoD.status.waking"),
        technical: t("twoD.status.startingGpu"),
        chip: t("twoD.status.waitingChip"),
      };
    case "kapaniyor":
      return {
        tone: "waiting",
        friendly: t("twoD.status.resting"),
        technical: t("twoD.status.closingGpu"),
        chip: t("twoD.status.waitingChip"),
      };
  }

  return {
    tone: "off",
    friendly: t("twoD.status.sleeping"),
    technical: t("twoD.status.firstMessage"),
    chip: "2D",
  };
}

export const TONE_COLORS: Record<StatusTone, string> = {
  off: "text.disabled",
  waiting: "warning.main",
  open: "success.main",
  writing: "primary.main",
};

// TwoD oturumu sırada ya da açıkken "TwoD'yı kapat" görünür
export function canCloseTwoD(status: TwoDStatus | null) {
  return ["sirada", "aciliyor", "acik"].includes(status?.session ?? "");
}
