import { localizedRecord } from "../utils/translate";
// Mevcut arayuzden alinan sabitler (kaynak dosyalar yaninda). Tek yerde: bolumler tasindikca buraya eklenir.
// ORANLAR: [oran, en, boy]
export const ASPECT_RATIOS: [string, number, number][] = [
  ["9:21", 640, 1536],
  ["9:16", 768, 1344],
  ["2:3", 832, 1248],
  ["3:4", 864, 1152],
  ["4:5", 1024, 1280],
  ["1:1", 1024, 1024],
  ["5:4", 1280, 1024],
  ["4:3", 1152, 864],
  ["3:2", 1248, 832],
  ["16:9", 1344, 768],
  ["21:9", 1536, 640],
  ["16:3", 2304, 432],
];
// ayarlar.js MODEL_AD (eski isler icin LTX/H3 adlari da kalir)
export const MODEL_NAMES: Record<string, string> = localizedRecord({
  wan: "Wan 2.2",
  acik: "additional.r6fc60fab4072",
  ltx: "LTX",
  ltx_acik: "additional.r6ae0a362db9a",
  ltx_hareket: "additional.rc2d72186624f",
  ltx2_thrust: "LTX-2 19b SexThrust",
  ltx2_thrust2: "additional.raf7bb036f702",
  h3: "MiniMax H3",
});
// olustur.js DUZENLE_MODELLER adlari
export const IMAGE_MODEL_NAMES: Record<string, string> = localizedRecord({
  krea: "additional.r46325ebbdfb7",
  zimage: "Z-Image Turbo",
  k2e: "additional.r6a61ed64f655",
  k2e_genel: "additional.rff205d3a78da",
  k2e_poz: "additional.r2efb94abaf15",
});
// anahtar.js ANAHTAR_MODELLER
export const KEYFRAME_MODEL_NAMES: Record<string, string> = localizedRecord({
  k2e: "additional.re3cad4dabe44",
  k2e_poz: "additional.r4b3d133ea0e0",
  k2e_genel: "additional.r5621a1c4d8b7",
});
// isler.js IS_TUR + YAN_BEKLE
export const JOB_TYPE_NAMES: Record<string, string> = localizedRecord({
  zincir: "Video",
  duzenle: "additional.ra9f153fa1a48",
  t2i: "additional.r137146a8a86f",
  ses: "additional.rcc58b516b008",
  animate: "additional.r105868a39ae9",
  ltx: "additional.r78f214c4a285",
  buyut: "additional.r1fe61de8dddd",
  rife: "additional.rb4e38d288615",
  sbs: "3D VR",
  birlestir: "additional.r3020ac142e5c",
  foto: "additional.r124d4661268f",
  video_elif: "additional.rf6e8d5971050",
});
export const BACKGROUND_JOB_STATUS: Record<string, string> = localizedRecord({
  duzenle: "additional.l71e4ba98696e",
  ses: "additional.le3e2a77ad7da",
  rife: "additional.l6853ae26c339",
  buyut: "additional.la02aeea2ca69",
  sbs: "additional.la595201de0dc",
  foto: "additional.lcabc335814b0",
  video_elif:
    "additional.la20f22bd7e5a",
});
