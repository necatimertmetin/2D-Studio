import { create } from "zustand";
import { api } from "../../../api/client";

// H3 cozunurluk secenekleri backend'den gelir (zincir_h3.SINIRLAR tek kaynak, /api/h3_ayar)
interface H3Cozunurluk {
  mp: number;
  boyut: string;
  not: string;
}
interface H3Ayar {
  varsayilan: number;
  mp_min?: number;
  mp_max?: number;
  mp_adim?: number;
  cozunurlukler: H3Cozunurluk[];
}

export const useH3 = create<H3Ayar & { yuklendi: boolean }>(() => ({
  varsayilan: 0.6,
  cozunurlukler: [],
  yuklendi: false,
}));

let istendi = false;
async function yukle() {
  istendi = true;
  try {
    const a = await api<H3Ayar>("/api/h3_ayar");
    useH3.setState({ ...a, yuklendi: true });
  } catch {
    istendi = false; // sonraki acilista tekrar dener
  }
}

// bileşen ilk kullanildiginda secenekleri bir kere ceker
export function useH3Settings() {
  if (!istendi) yukle();
  return useH3();
}
