import { create } from "zustand";
import type { AccentChoice } from "../theme/colors";
import { persist } from "zustand/middleware";

export type SectionId =
  "2d" | "olustur" | "lora" | "kuyruk" | "medya" | "sistem";
interface Ui {
  section: SectionId;
  themeMode: "dark" | "light";
  accentChoice: AccentChoice;
  densityPreference: "auto" | "compact" | "comfortable";
  activityVisible: boolean;
  showMediaPreviews: boolean;
  setUi: (p: Partial<Omit<Ui, "setUi">>) => void;
}

// Keep the existing localStorage format so previously saved preferences still work.
interface StoredUi {
  tema?: Ui["themeMode"];
  vurgu?: Ui["accentChoice"];
  yogunluk?: Ui["densityPreference"];
  etkinlik?: boolean;
  medyaAcik?: boolean;
}

export const useUi = create<Ui>()(
  persist<Ui, [], [], StoredUi>(
    (set) => ({
      section: "kuyruk",
      themeMode: "dark",
      accentChoice: "crimson",
      densityPreference: "auto",
      activityVisible: true,
      showMediaPreviews: false,
      setUi: (changes) => set(changes),
    }),
    {
      name: "zincir_studio_ui",
      partialize: (state) => ({
        tema: state.themeMode,
        vurgu: state.accentChoice,
        yogunluk: state.densityPreference,
        etkinlik: state.activityVisible,
        medyaAcik: state.showMediaPreviews,
      }),
      merge: (saved, state) => {
        const stored = saved as StoredUi | undefined;
        return {
          ...state,
          themeMode: stored?.tema ?? state.themeMode,
          accentChoice: stored?.vurgu ?? state.accentChoice,
          densityPreference: stored?.yogunluk ?? state.densityPreference,
          activityVisible: stored?.etkinlik ?? state.activityVisible,
          showMediaPreviews: stored?.medyaAcik ?? state.showMediaPreviews,
        };
      },
    },
  ),
);
