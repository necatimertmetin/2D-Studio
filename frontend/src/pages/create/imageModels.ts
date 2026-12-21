import { localizedRows } from "../../utils/translate";
import type { Draft } from "../../state/draft";

// olustur.js DUZENLE_MODELLER (metinler aynen)
export const EDIT_MODELS: [string, string, string][] = localizedRows([
  [
    "krea",
    "additional.m46325ebbdfb7",
    "additional.mb4a0406e2c4b",
  ],
  [
    "zimage",
    "Z-Image Turbo",
    "additional.m473bd67e70b8",
  ],
  [
    "k2e",
    "additional.m6a61ed64f655",
    "additional.m90b8c236ce38",
  ],
  [
    "k2e_genel",
    "additional.mff205d3a78da",
    "additional.m53b650a2f18c",
  ],
  [
    "k2e_poz",
    "additional.m2efb94abaf15",
    "additional.me523c35859a1",
  ],
]);
export const isInstructionModel = (m: string) => m.startsWith("k2e");
export const STRENGTHS: [string, string, string][] = localizedRows([
  ["0.45", "additional.m16fd729f8850", "additional.m9fed8f0029f8"],
  ["0.6", "additional.me979e2e7c79c", ""],
  ["0.75", "additional.m9dd2b4d65e80", "additional.m45e269d7ae14"],
]);
export const getGenerationMode = (t: Draft) =>
  ["foto", "iki", "egitim"].includes(t.gmod ?? "") ? t.gmod! : "metin";
export const getModels = (hasImage: boolean) =>
  hasImage
    ? [
        ...EDIT_MODELS.filter((m) => isInstructionModel(m[0])),
        ...EDIT_MODELS.filter((m) => !isInstructionModel(m[0])),
      ]
    : EDIT_MODELS.filter((m) => !isInstructionModel(m[0]));
export const getSelectedModel = (t: Draft, hasImage: boolean) => {
  const l = getModels(hasImage),
    m = t.duzenle_model;
  return l.some((x) => x[0] === m) ? m! : l[0][0];
};
