// Sistem bölümünün sunucu verileri

// H3 üretim ölçümünün bir satırı (/api/h3_specs, user/h3_specs.jsonl)
export interface SpecRow {
  zaman: string;
  kaynak?: string;
  is?: string;
  parca?: number;
  mp: number;
  // Üretilen videonun süresi (sn)
  sn: number;
  devam?: boolean;
  // Aşama süreleri: 1 metin kodlama, 2 örnekleme, 3 çözme
  asama?: Record<string, number>;
  genislik?: number;
  yukseklik?: number;
  sonuc: "tamam" | "bekci" | "cokme" | "hata";
  // Toplam üretim süresi (sn); çöken üretimde yok
  toplam_sn?: number;
  not?: string;
  // Aynı workflow'da birden çok iş: süre iş başına ortalama
  toplu?: boolean;
  kismi?: boolean; // diskten devam: aşama 1 (ve 2) ölçülmedi, süre eksik
}

export interface ProductionMeasurement {
  model: string;
  tur: "gorsel" | "video" | "ses";
  is: string;
  zaman: string;
  toplam_sn: number;
  mp?: number;
  genislik?: number;
  yukseklik?: number;
  sn?: number;
}

export interface PcRestartToken {
  jeton: string;
  tut_sn: number;
  // Yeniden başlatınca kaybolacak işler
  mesgul?: string[];
}

// Eski arayüzle aynı localStorage kaydı ("zincir_uyarilar")
export interface Warning {
  saat: string;
  metin: string;
  is_?: string;
  sira: number | null;
  yeni: boolean;
}
