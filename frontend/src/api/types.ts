// /api/durum, /api/isler cevaplari (backend/studio_server.py api_durum, isler). Yalniz arayuzun kullandigi alanlar.
export interface Keyframe {
  model: string;
  onay_gerek: boolean;
  onay: boolean;
  kareler: Record<string, number>;
  pozlar: string[];
}
export interface JobRecord {
  ad: string;
  adet: number;
  toplam_sn: number;
  biten: number[];
  video: boolean;
  taban_fps: number;
  model: string;
  mp?: number | null;
  oran?: string | null;
  fps: number[];
  sesler: number[];
  prompt: string;
  en: string;
  ilk?: string;
  ses_tarif: Record<string, string[]>;
  anahtar: Keyframe | null;
}
export interface Lora {
  ad: string;
  guc: number;
  dosya?: string;
}
export interface QueueJobSettings {
  tur: "duzenle" | "zincir" | string;
  model?: string;
  guc?: number | null;
  boyut?: string;
  tr?: string;
  en?: string;
  loralar?: Lora[];
  parcalar?: unknown[];
  bitis_var?: boolean;
  h3_gorseller?: { rol: string }[];
  sureler?: number[];
  mp?: number;
}
export interface DraftQueueLabel {
  draft_title: string;
  draft_description: string;
}

export interface QueueItem {
  recovery?: { state: "review"; reason: string } | null;
  draft_title?: string;
  draft_description?: string;
  id: number;
  tur: string;
  baslik: string;
  prompt?: string;
  kapak?: string | null;
  is_?: string | null;
  tut?: boolean;
  ayar?: QueueJobSettings | null;
  gorsel_is?: boolean;
  batch?: boolean;
  batch_kind?: string | null;
  oran?: string | null;
  oto_lora?: Lora | null;
  oto_loralar?: Lora[];
  tahmin?: { sn?: number | null; onay?: boolean } | null;
}
export interface Yan {
  durduruldu?: boolean;
  tur: string | null;
  calisiyor: boolean;
  hata: string | null;
  sonuc: string | null;
  tahmin_sn?: number | null;
  parca: [number, number] | null;
  sira_id?: number | null;
  gecen_sn: number | null;
  seri: string[];
  is_ayar?: {
    baslik: string;
    prompt?: string | null;
    model?: string | null;
    oran?: string | null;
    piksel?: [number, number];
  };
}
export interface WatchdogStatus {
  terminal?: { metin: string; renk: string }[];
  ram: { pct: number; bos: number; limit: number; comfy?: number | null };
  commit: { pct: number; kullanilan: number; toplam: number; limit: number };
  cpu: number;
  gpu: number;
  vram?: string;
  durum?: { ton: string; metin: string };
  modeller: { ad: string; yer: string }[];
  asamalar: { ad: string; sn: number; simdi: boolean }[];
  gecen?: number | null;
  adim?: { v: number; max: number; sn: number } | null;
  asama_kalan?: number | null;
  toplam?: {
    sn: number;
    bitis: string;
    kalan_asama: number;
    gecmissiz?: number;
  } | null;
  son_olay?: string;
  yas?: number;
}
export interface GenerationTelemetry {
  loralar?: { dosya: string; guc: number | null; bolgesel: boolean }[];
  ornekleyiciler?: {
    seed?: string;
    steps?: number;
    cfg?: number;
    sampler_name?: string;
    scheduler?: string;
    denoise?: number;
  }[];
  basladi?: boolean;
  asama: string | null;
  baslangic: number;
  olay_zamani: number | null;
  olay: string;
  bagli: boolean;
  node: string | number | null;
  sinif: string | null;
  adim: { v: number; max: number } | null;
}
interface GpuCounters {
  gpu_pct?: number;
  gpu_source?: string;
  vram_used_gb?: number;
  vram_shared_gb?: number;
  vram_total_gb?: number;
  vram_source?: string;
}

type Temperatures = Partial<Record<"CPU" | "GPU" | "GPU_HOTSPOT" | "VRAM" | "RAM", number>>;

export interface HostGpu extends GpuCounters {
  id: string;
  name?: string | null;
  vendor?: string | null;
  temperatures?: Temperatures;
  temperature_c?: number;
  fan_rpm?: number;
  fan_pct?: number;
  power_w?: number;
  core_clock_mhz?: number;
  memory_clock_mhz?: number;
}

export interface HostHardware extends GpuCounters {
  gpus?: HostGpu[];
  gpu_name?: string;
  temperatures?: Temperatures;
  cpu_name?: string | null;
  cpu_cores?: number | null;
  cpu_threads?: number | null;
  cpu_pct?: number;
  ram_pct?: number;
  ram_free_gb?: number;
  ram_total_gb?: number;
}

export interface StudioStatus {
  son_durdurulan?: { id: number; at: number } | null;
  durduruldu?: boolean;
  uretim_telemetri?: GenerationTelemetry | null;
  klasor: string | null;
  gecen_sn?: number;
  calisiyor: boolean;
  hata: string | null;
  log: string[];
  log_no?: string; // log degismediyse sunucu "log"u gondermez, onceki kalir
  anahtar: [number, number] | null;
  cevirici_acik: boolean;
  is_: JobRecord | null;
  bekci: WatchdogStatus | null;
  hardware?: HostHardware;
  h3_kalan?: { tahmin_sn: number; gecen_sn: number };
  qwen: { durum: string | null; hata: string | null; kalan_sn: number | null };
  yan: Yan;
  sira: QueueItem[];
  active_draft_label?: DraftQueueLabel | null;
  cpu_is: {
    id: number;
    baslik: string;
    kapak?: string | null;
    parca?: [number, number];
    gecen_sn?: number | null;
  } | null;
  comfy_mesgul: boolean;
  comfy_erisilebilir?: boolean;
  onizleme: number;
  lora_egitim: boolean;
}
export interface GalleryItem {
  referans_id?: string;
  zaman?: number;
  yuklendi?: string;
  pano?: boolean;
  sbs?: string;
  prompt?: string;
  metin?: string;
  model?: string;
  yol?: string;
  is_?: string;
  dosya?: string;
  video?: boolean;
  puan?: number;
  yarim?: boolean;
  fps?: number;
  sure?: number;
  ses?: boolean;
}
