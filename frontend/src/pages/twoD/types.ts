// TwoD sohbet panelinin veri tipleri.
// TwoD v2 cevapları (app/twod/api.py, /api/twod/*) olduğu gibi: alan adları İngilizce.
// LLM ayarları ve sayfa bağlamı eski uçların Türkçe alanlarını kullanır.

export interface WebResult {
  url?: string;
  // Küçük önizleme (Bing) ve tam boy görsel; tam boy açılmazsa önizleme kullanılır
  image?: string;
  image_url?: string;
  title?: string;
  snippet?: string;
  search_query?: string;
}

// TwoD'nın kaydettiği prompt taslağı; sıraya giden metin budur
export interface Draft {
  id: string;
  version: number;
  model: string;
  audio_kind?: "sound" | "song" | "instrumental";
  lyrics?: string;
  album_track?: string | null;
  prompt: string;
  title?: string;
  description?: string;
  aspect: string;
  updated?: number;
  source?: string | null;
  start_image?: string | null;
  end_image?: string | null;
  queued_version?: number;
  favorite?: boolean;
  tragedy?: boolean;
  archived_at?: number;
  extra_loras?: { name: string; strength?: number }[];
  person_lora?: string | null;
  regional?: {
    direction: "horizontal" | "vertical";
    boundaries: number[] | null;
    regions: { person_lora: string; prompt: string }[];
  } | null;
}

export interface Message {
  id?: string;
  role: "user" | "assistant";
  text: string;
  // Kullanıcı mesajıyla gönderilen görsel ekleri
  images?: string[];
  // "Nete bak" ile gönderildi
  search?: boolean;
  video?: boolean;
  audio?: boolean;
  error?: boolean;
  stopped?: boolean;
  drafts?: Draft[];
  steps?: string[];
  web_results?: WebResult[];
}

export interface History {
  version: number;
  messages: Message[];
  drafts?: Record<string, Draft>;
  archived_drafts?: Record<string, Draft>;
  deleted_draft_ids?: string[];
}

type Session = "sirada" | "aciliyor" | "acik" | "kapaniyor" | null;

export interface DraftJobStatus {
  total: number;
  completed: number;
  waiting: number;
  failed: number;
  cancelled: number;
  unknown: number;
  outputs: string[];
  running: { id: number; kind: "image" | "video"; folder?: string | null } | null;
}

export interface TwoDStatus {
  state: "working" | null;
  live: string;
  waiting: string | null;
  stage?: "preparing" | "waiting_model" | "processing" | "thinking" | "answering" | "tools" | null;
  started_at?: number | null;
  updated_at?: number | null;
  progress?: { processed: number; total: number; remaining: number | null; cached?: number | null } | null;
  video?: boolean;
  steps: string[];
  web_results: WebResult[];
  session: Session;
  queued_jobs: number;
  draft_jobs?: Record<string, DraftJobStatus>;
  version: number;
}

// /api/llm_model (eski uç, Türkçe alanlar)
export interface LlmSettings {
  model: string;
  acik?: string | null;
  secenekler: { id: string; ad: string; var: boolean; gorur: boolean }[];
  foto_secenekler?: LlmSettings["secenekler"];
}

