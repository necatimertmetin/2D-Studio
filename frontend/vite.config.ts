import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Gelistirme (5173): Zincir sunucusu (:80) ayni kalir; /api ve dosya yollari ona gider. Uretim: Zincir Web kokunde (eski arayuz /eski).
declare const process: { env: Record<string, string | undefined> };
const ZINCIR = process.env.ZINCIR_URL || "http://127.0.0.1:80";
const yollar = [
  "/api",
  "/dosya",
  "/cikti",
  "/kapak",
  "/ikon",
  "/manifest.json",
  "/cop",
  "/girdi",
  "/sonkare",
  "/kutuphane",
  "/ui",
  "/ornek",
  "/sahne/",
  "/studio-voice/",
  "/studio-audio/",
  "/eski",
];
export default defineConfig({
  base: "/",
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    host: true,
    proxy: Object.fromEntries(
      yollar.map((y) => [y, { target: ZINCIR, changeOrigin: false }]),
    ),
  },
  build: { outDir: "dist", chunkSizeWarningLimit: 900 },
});
