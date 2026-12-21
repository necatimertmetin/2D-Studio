// Sistem bölümünün sunucu uçları (eski: goruntuleyici.js, specs.js)
import { api } from "../../api/client";
import type { paths as CorePaths } from "../../api/generated/core2";
import type { PcRestartToken, ProductionMeasurement, SpecRow } from "./types";

// Only the opt-in Core overview has the generated six-field DTO.
// Legacy /system/status remains a different, richer response.
export type CoreSystemOverview =
  CorePaths["/api/v1/system/overview"]["get"]["responses"]["200"];
export const getCoreSystemOverview = () =>
  api<CoreSystemOverview>("/api/v1/system/overview");

export const restartComfy = () => api("/api/comfy_yeniden", {});

// Sıra diske yazılıdır; web açılınca çalışan iş baştan, sıradakiler aynı sırayla geri gelir
export const restartWebOnly = () => api("/api/web_yeniden", {});
export const restartEverything = () => api("/api/hepsi_yeniden", {});
export const shutDownEverything = () => api("/api/kapat", {});

// PC yeniden başlatma: önce jeton alınır, basılı tutma süresini sunucu da doğrular
export const preparePcRestart = () =>
  api<PcRestartToken>("/api/pc_hazirla", {});
export const restartPc = (jeton: string, force: boolean) =>
  api<{ geri_sn: number }>("/api/pc_yeniden", { jeton, zorla: force });
export const cancelPcRestart = () => api("/api/pc_iptal", {});

export const getSpecs = () => api<SpecRow[]>("/api/h3_specs");
export const getProductionMeasurements = () =>
  api<{ models: Record<string, ProductionMeasurement["tur"]>; rows: ProductionMeasurement[] }>("/api/uretim_olcumleri");

// Yeniden başlatmadan sonra sunucunun geri gelmesini bekler; gelince true döner.

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function serverAnswers() {
  try {
    const response = await fetch("/api/v1/system/status", { cache: "no-store" });
    return response.ok;
  } catch {
    return false;
  }
}

interface Options {
  maxSeconds: number;
  // Eski sunucunun kapanması için önce bu kadar beklenir
  initialDelayMs?: number;
  // PC yeniden başlarken kapanış geç gelir: önce bağlantının koptuğu görülmeli
  waitForDrop?: boolean;
}

export async function waitForServer({
  maxSeconds,
  initialDelayMs = 0,
  waitForDrop = false,
}: Options) {
  await sleep(initialDelayMs);

  let dropped = !waitForDrop;
  const tries = Math.ceil(maxSeconds / 2);

  for (let i = 0; i < tries; i++) {
    const answers = await serverAnswers();
    if (!answers) dropped = true;
    if (answers && dropped) return true;
    await sleep(2000);
  }
  return false;
}
