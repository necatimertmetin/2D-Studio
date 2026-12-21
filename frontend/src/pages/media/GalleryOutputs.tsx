import { translateUi as localizeReview } from "../../utils/translate";
import { getLocale } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { translateUi as translateCatalog } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Box,
  Button,
  Checkbox,
  FormControlLabel,
  Popover,
  Slider,
  Radio,
  RadioGroup,
  Tab,
  Tabs,
  Typography,
} from "@mui/material";
import {
  Eye,
  EyeOff,
  Play,
  Grid2X2,
  Grid3X3,
  SlidersHorizontal,
  SquareCheck,
  Square,
  Combine,
  Maximize,
  Zap,
  Glasses,
  X,
  Trash2,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  mergeMedia,
  upscaleMedia,
  uploadImage,
  interpolateVideo,
  createSideBySideVideo,
  uploadVideo,
  rateMedia,
  savePrompt,
  fetchPrompts,
} from "../../api/endpoints";
import type { GalleryItem } from "../../api/types";
import { Empty } from "../../components/ui";
import { AudioCard, AudioGallery, useAudioGallery, type AudioItem } from "./AudioGallery";
import { TheaterMask } from "../twoD/components/TheaterMask";
import { Stack } from "../../components/Stack";
import { font } from "../../theme/fonts";
import { showNotification, confirmAction } from "../../state/notifications";
import { refreshGallery, useStudioStatus, refreshStatus } from "../../state/status";
import { useUi } from "../../state/ui";
import { useRadio } from "../../state/radio";
import {
  moveToTrash,
  GALLERY_FILTERS,
  getGallerySource,
  toVisibleMedia,
  source,
  canConvertToSideBySide,
  useMediaViewer,
  type VisibleMedia,
} from "./media";

const PARCA = 60;
const BOS_SESLER: AudioItem[] = [];
const PUAN_FILTRELERI = ["iyi", "super", "kotu", "puansiz"];
type Secilebilir = VisibleMedia | AudioItem;
const sesMi = (g: Secilebilir): g is AudioItem => "path" in g;
const secimAnahtari = (g: Secilebilir) => sesMi(g) ? `audio:${g.path}` : g.url;
const KART_MIN = 100;
const IZGARA_ADIMI = 4;
const KART_ARALIGI = 12;
const KART_MAX = 320;
type VideoModu = "off" | "hover" | "auto";
const VIDEO_AYARI = "zincir_galeri_video_onizleme";

function VideoOnizleme({ url, mod }: { url: string; mod: VideoModu }) {
  const ref = useRef<HTMLVideoElement>(null);
  const [active, setActive] = useState(false);
  const [oynuyor, setOynuyor] = useState(false);
  useEffect(() => {
    const video = ref.current;
    const kart = video?.closest("button");
    if (!video || !kart || mod === "off") return;
    let gorunur = false;
    let hover = kart.matches(":hover");
    const update = () => setActive(
      !document.hidden && gorunur && (mod === "auto" || hover),
    );
    const gir = () => { hover = true; update(); };
    const cik = () => { hover = false; update(); };
    const observer = new IntersectionObserver(([entry]) => {
      gorunur = entry.isIntersecting && entry.intersectionRatio >= 0.15;
      update();
    }, { threshold: 0.15 });
    observer.observe(kart);
    kart.addEventListener("pointerenter", gir);
    kart.addEventListener("pointerleave", cik);
    document.addEventListener("visibilitychange", update);
    return () => {
      observer.disconnect();
      kart.removeEventListener("pointerenter", gir);
      kart.removeEventListener("pointerleave", cik);
      document.removeEventListener("visibilitychange", update);
    };
  }, [mod]);
  useEffect(() => {
    if (!active) {
      setOynuyor(false);
      ref.current?.pause();
      ref.current?.load();
    }
  }, [active]);
  return (
    <Box component="video" ref={ref} src={active && mod !== "off" ? url : undefined}
      muted loop autoPlay playsInline preload="none" aria-hidden
      onPlaying={() => setOynuyor(true)} onError={() => setOynuyor(false)}
      sx={{ position: "absolute", inset: 0, width: "100%", height: "100%",
        objectFit: "cover", pointerEvents: "none", visibility: active && oynuyor && mod !== "off" ? "visible" : "hidden" }}
    />
  );
}

const KART_AYARI = "zincir_medya_kart_boyutu";

const gunAnahtari = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Europe/Istanbul",
});
const tarihBasligi = () => new Intl.DateTimeFormat(getLocale(), {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "Europe/Istanbul",
});
const tarih = (g: VisibleMedia) => g.oge?.zaman || 0;
const iceAktarildi = (g: VisibleMedia) =>
  !!g.oge?.yuklendi || !!g.oge?.yol?.startsWith("yukle/");
const varsayilanAd = (g: VisibleMedia) => g.ad.replace(/\.[^.]+$/, "");
const medyaAdi = (g: VisibleMedia) =>
  (g.oge?.metin || g.oge?.prompt || g.oge?.yuklendi || varsayilanAd(g))
    .trim()
    .split(/\r?\n/, 1)[0] || g.ad;

function MedyaMaskesi({ oge: item }: { oge: GalleryItem }) {
  const [busy, setBusy] = useState(false);
  const [puan, setPuan] = useState(item.puan ?? 0);
  useEffect(() => setPuan(item.puan ?? 0), [item.puan]);
  const degerlendir = async (next: number) => {
    setBusy(true);
    try {
      await rateMedia(getGallerySource(item), next);
      item.puan = next;
      setPuan(next);
      refreshGallery();
      if (next > 0 && item.prompt) {
        const l = await fetchPrompts();
        if (!l.some(x => x.model === item.model && x.metin === item.prompt)) {
          await savePrompt(item.model!, item.prompt);
          showNotification(catalogText("additional.5b22a421d624"));
        }
      }
    } catch (e) { showNotification((e as Error).message, true); }
    finally { setBusy(false); }
  };
  return <Box sx={{ position: "absolute", right: 2, bottom: 2, zIndex: 1, filter: "drop-shadow(0 2px 3px #000c)", "& .cl-mask-button": { width: 38, height: 42 } }}>
    <TheaterMask favorite={puan > 0} score={puan} busy={busy} onRate={n => void degerlendir(n)} />
  </Box>;
}

function Izgara({
  liste: list,
  boyut: size,
  videoModu,
  secili: selected,
  onTik,
  onSec: onSelect,
  audio = BOS_SESLER,
  onAudioSec: onAudioSelect,
}: {
  liste: VisibleMedia[];
  audio?: AudioItem[];
  boyut: number;
  videoModu: VideoModu;
  secili?: Map<string, number>;
  onTik: (i: number, e: React.MouseEvent) => void;
  onSec: (i: number, e: React.MouseEvent) => void;
  onAudioSec: (a: AudioItem, e: React.MouseEvent) => void;
}) {
  useTranslation();
  const [show, setShow] = useState(PARCA);
  // Her medya akışına ayrı kota: aynı günün sesleri, yüzlerce görselin arkasında kalmaz.
  const entries = useMemo(() => [
    ...list.slice(0, show).map((g, i) => ({ g, i, audio: undefined as AudioItem | undefined, time: tarih(g) })),
    ...[...audio].sort((a, b) => b.time - a.time).slice(0, show)
      .map(a => ({ g: undefined as VisibleMedia | undefined, i: -1, audio: a, time: a.time })),
  ].sort((a, b) => b.time - a.time), [list, audio, show]);
  const dahaVar = show < list.length || show < audio.length;
  const open = useUi((s) => s.showMediaPreviews);
  const perdeOpen = useMediaViewer((s) => s.i >= 0);
  const nobet = useRef<HTMLDivElement>(null);
  const medyaIzgara = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const kartlar = medyaIzgara.current?.querySelectorAll<HTMLElement>("[data-medya-karti]");
    if (!kartlar?.length) return;
    const gozlemci = new ResizeObserver((inputs) => {
      for (const { target, contentRect } of inputs) {
        const hucre = target.parentElement;
        if (hucre) hucre.style.gridRowEnd = `span ${Math.ceil((contentRect.height + KART_ARALIGI) / IZGARA_ADIMI)}`;
      }
    });
    kartlar.forEach((kart) => gozlemci.observe(kart));
    return () => gozlemci.disconnect();
  }, [list, audio, show]);
  useEffect(() => {
    if (!dahaVar || !nobet.current) return;
    const g = new IntersectionObserver(
      (x) => {
        if (x.some((y) => y.isIntersecting)) setShow((n) => n + PARCA);
      },
      { rootMargin: "600px" },
    );
    g.observe(nobet.current);
    return () => g.disconnect();
  }, [show, dahaVar]);
  const simdi = Date.now();
  const bugun = gunAnahtari.format(simdi);
  const dun = gunAnahtari.format(simdi - 86_400_000);
  const grupla = (items: typeof entries) => {
  const gruplar = new Map<
    string,
    { ad: string; ogeler: typeof entries }
  >();
  items.forEach(entry => {
    const sn = entry.time;
    const gun = sn ? gunAnahtari.format(sn * 1000) : "";
    const mevcut = gruplar.get(gun);
    if (mevcut) mevcut.ogeler.push(entry);
    else
      gruplar.set(gun, {
        ad:
          gun === bugun
            ? "Bugün"
            : gun === dun
              ? "Dün"
              : sn
                ? tarihBasligi().format(sn * 1000)
                : "Tarihsiz",
        ogeler: [entry],
      });
  });
  return [...gruplar];
  };
  const imageGruplari = grupla(entries.filter(e => e.g));
  const sesGruplari = grupla(entries.filter(e => e.audio));
  return (
    <Box ref={medyaIzgara}>
      <Box sx={{ display: "grid", gap: 1.5, alignItems: "start",
        gridTemplateColumns: audio.length ? { xs: "1fr", md: "minmax(0, 1fr) minmax(300px, 40%)" } : "1fr" }}>
      <Box>
      {imageGruplari.map(([gun, grup]) => (
        <Box component="section" key={gun} sx={{ mb: 4 }}>
          <Typography
            component="h2"
            sx={{ fontSize: 16, fontWeight: 650, mb: 1.5 }}
          >
            {grup.ad}
          </Typography>
          <Box
            sx={{
              display: "grid",
              containerType: "inline-size",
              gridTemplateColumns: `repeat(auto-fill, minmax(min(100%, ${size}px), 1fr))`,
              gridAutoRows: `${IZGARA_ADIMI}px`,
              columnGap: `${KART_ARALIGI}px`,
            }}
          >
            {grup.ogeler.filter(e => e.g).map(({ g, i }) => {
              if (!g) return null;
              const no = selected?.get(g.url);
              const name = medyaAdi(g);
              return (
                <Box key={g.url} sx={{ position: "relative", gridRowEnd: `span ${Math.ceil((size + KART_ARALIGI) / IZGARA_ADIMI)}` }}>
                  <Box
                    component="button"
                    type="button"
                    data-medya-karti
                    aria-label={`${g.video ? "Video" : translateCatalog("output.image")}: ${name}`}
                    aria-pressed={selected && g.oge ? !!no : undefined}
                    onClick={(e) => onTik(i, e)}
                    sx={{
                      boxSizing: "border-box",
                      display: "block",
                      width: "100%",
                      position: "relative",
                      cursor: "pointer",
                      p: 0,
                      border: 0,
                      borderRadius: "8px",
                      overflow: "hidden",
                      bgcolor: "surface.s3",
                      aspectRatio: g.kapak ? undefined : "1",
                      "&:hover img": { opacity: 0.87 },
                      "&:focus-visible": {
                        outline: "2px solid",
                        outlineColor: "primary.main",
                        outlineOffset: 2,
                      },
                    }}
                  >
                    {g.kapak && (
                      <Box
                        component="img"
                        src={g.kapak}
                        alt=""
                        loading="lazy"
                        decoding="async"
                        sx={{
                          width: "100%",
                          height: "auto",
                          aspectRatio: "auto 1 / 1",
                          objectFit: "cover",
                          display: "block",
                          filter: open ? undefined : "blur(18px) saturate(.6)",
                          transform: open ? undefined : "scale(1.15)",
                        }}
                      />
                    )}
                    {g.video && open && !perdeOpen && videoModu !== "off" && <VideoOnizleme key={videoModu} url={g.url} mod={videoModu} />}
                    {g.video && (videoModu === "off" || !open) && (
                      <Box
                        aria-hidden
                        sx={{
                          position: "absolute",
                          left: 8,
                          bottom: 8,
                          display: "grid",
                          placeItems: "center",
                          width: 26,
                          height: 26,
                          borderRadius: "6px",
                          bgcolor: "var(--legacy-rgb-rgba-0-0-0-p72)",
                          color: "var(--legacy-hex-fff)",
                          pointerEvents: "none",
                        }}
                      >
                        <Play size={13} fill="currentColor" />
                      </Box>
                    )}
                    {!!no && (
                      <Box
                        sx={{
                          position: "absolute",
                          inset: 0,
                          border: 2,
                          borderColor: "primary.main",
                          borderRadius: "inherit",
                          display: "flex",
                          alignItems: "flex-start",
                          justifyContent: "flex-end",
                          p: 0.5,
                          pointerEvents: "none",
                        }}
                      >
                        <Box
                          sx={{
                            px: 0.75,
                            borderRadius: "5px",
                            bgcolor: "primary.main",
                            color: "primary.contrastText",
                            typography: "mono",
                          }}
                        >
                          {no}
                        </Box>
                      </Box>
                    )}
                  </Box>
                  {g.oge && !g.oge.yarim && <MedyaMaskesi oge={g.oge} />}
                  {g.oge && <Box component="button" type="button" aria-label={no ? translateCatalog("ui.deselect") : translateCatalog("ui.select")} aria-pressed={!!no}
                    onClick={e => onSelect(i, e)}
                    sx={{ position: "absolute", top: 0, left: 0, width: 42, height: 42, p: 0, border: 0, bgcolor: "transparent", cursor: "pointer", display: "grid", placeItems: "center", zIndex: 1,
                      "& .secim-isareti": { opacity: selected ? 1 : 0 }, "&:hover .secim-isareti, &:focus-visible .secim-isareti": { opacity: 1 }, "@media (hover: none)": { "& .secim-isareti": { opacity: 1 } } }}>
                    <Box className="secim-isareti" sx={{ display: "grid", placeItems: "center", width: 28, height: 28, borderRadius: "6px", bgcolor: no ? "primary.main" : "surface.s3", color: no ? "primary.contrastText" : "text.primary", transition: "opacity 120ms" }}>
                      {no ? <SquareCheck size={21} /> : <Square size={21} />}
                    </Box>
                  </Box>}
                </Box>
              );
            })}
          </Box>
        </Box>
      ))}
      </Box>
      {sesGruplari.length > 0 && <Box>
        {sesGruplari.map(([gun, grup]) => (
          <Box component="section" key={gun} sx={{ mb: 4 }}>
            <Typography component="h2" sx={{ fontSize: 16, fontWeight: 650, mb: 1.5 }}>{grup.ad}</Typography>
            <Box className="audio-studio-list audio-all-list">
              {grup.ogeler.map(({ audio: a }) => a &&
                <AudioCard key={a.path} item={a} list={audio.filter(x => x.kind === a.kind)} titleDetails
                  selectionMode={!!selected} selected={!!selected?.has(secimAnahtari(a))} onSelect={e => onAudioSelect(a, e)} />
              )}
            </Box>
          </Box>
        ))}
      </Box>}
      </Box>
      {dahaVar && <Box ref={nobet} sx={{ height: 40 }} />}
    </Box>
  );
}

// Hassas icerik varsayilan gizli: kucuk resimler bulanik; acmak kullanicinin acik secimi (Medya + Etkinlik paneli)
export function PreviewToggle() {
  const { t } = useTranslation();
  const { showMediaPreviews, setUi } = useUi();
  return (
    <Button
      size="small"
      variant={showMediaPreviews ? "ghost" : "subtle"}
      startIcon={showMediaPreviews ? <EyeOff size={15} /> : <Eye size={15} />}
      onClick={() => setUi({ showMediaPreviews: !showMediaPreviews })}
      title={t("gallery.blurred")}
    >
      {showMediaPreviews ? t("ui.hidePreviews") : t("gallery.showPreviews")}
    </Button>
  );
}

// secilenlerin hepsine sirayla ayni istek; biri hata verirse digerleri devam eder (isler.js topluIs)
async function topluIs(
  name: string,
  items: GalleryItem[],
  request: (o: GalleryItem) => Promise<unknown>,
) {
  let complete = 0;
  for (const o of items) {
    try {
      await request(o);
      complete++;
    } catch (e) {
      showNotification((e as Error).message, true);
    }
  }
  showNotification(
    catalogText("additional.t93719aed5b41", { v0: (name), v1: (complete), v2: (items.length), v3: (complete < items.length ? " (bazıları hata verdi)" : "") }),
  );
  refreshGallery();
  refreshStatus();
}

export function GalleryOutputs({
  cop,
}: {
  cop: React.ReactNode;
}) {
  const { t } = useTranslation();
  const galeri = useStudioStatus((s) => s.galeri);
  const audio = useAudioGallery();
  const open = useMediaViewer((s) => s.ac);
  const [kind, setTur] = useState("hepsi");
  const audioTab = kind === "muzik" || kind === "ses";
  const [sourceFilter, setSourceFilter] = useState("hepsi");
  const [filter, setFilter] = useState<string[]>([]);
  const [filterAnchor, setFilterAnchor] = useState<HTMLElement | null>(null);
  const { showMediaPreviews, setUi } = useUi();
  const [gorunumAnchor, setGorunumAnchor] = useState<HTMLElement | null>(null);
  const [videoModu, setVideoModu] = useState<VideoModu>(() => {
    try {
      const v = localStorage.getItem(VIDEO_AYARI);
      if (v === "off" || v === "hover" || v === "auto") return v;
    } catch { /* oturumluk ayar */ }
    return "hover";
  });
  const [kartSize, setKartSize] = useState(() => {
    try {
      const size = Number(localStorage.getItem(KART_AYARI));
      if (size >= KART_MIN && size <= KART_MAX) return size;
    } catch {
      // Depolama kapalıysa varsayılan boyutu kullan.
    }
    return 180;
  });
  const [selection, setSelection] = useState<Secilebilir[] | null>(null);
  const capa = useRef<string | null>(null);
  const [timeout, setWait] = useState(false);
  const [surukleniyor, setSurukleniyor] = useState(false);
  const dragIdleTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const endGalleryDrag = () => {
    clearTimeout(dragIdleTimer.current);
    setSurukleniyor(false);
  };
  useEffect(() => {
    const end = () => {
      clearTimeout(dragIdleTimer.current);
      setSurukleniyor(false);
    };
    const key = (event: KeyboardEvent) => { if (event.key === "Escape") end(); };
    const leaveWindow = (event: DragEvent) => {
      if (!event.relatedTarget && (event.clientX <= 0 || event.clientY <= 0 ||
        event.clientX >= window.innerWidth || event.clientY >= window.innerHeight)) end();
    };
    window.addEventListener("dragend", end);
    window.addEventListener("drop", end);
    window.addEventListener("blur", end);
    window.addEventListener("keydown", key);
    window.addEventListener("dragleave", leaveWindow);
    return () => {
      clearTimeout(dragIdleTimer.current);
      window.removeEventListener("dragend", end);
      window.removeEventListener("drop", end);
      window.removeEventListener("blur", end);
      window.removeEventListener("keydown", key);
      window.removeEventListener("dragleave", leaveWindow);
    };
  }, []);

  const all = useMemo(
    () => galeri.filter((g) => g.yol || g.is_ || g.referans_id).map(toVisibleMedia).sort((a, b) => tarih(b) - tarih(a)),
    [galeri],
  );
  const sekmeler = ([["hepsi", t("gallery.all"), all.length + audio.items.length],
    ["gorsel", t("gallery.images"), all.filter(g => !g.video).length],
    ["video", t("gallery.videos"), all.filter(g => g.video).length],
    ["muzik", t("gallery.music"), audio.items.filter(g => g.kind === "muzik").length],
    ["ses", t("gallery.audio"), audio.items.filter(g => g.kind === "ses").length]] as const).filter(([, , n]) => n > 0);
  const selectedSekmeVar = kind === "cop" || sekmeler.some(([v]) => v === kind);
  useEffect(() => {
    if (!selectedSekmeVar && kind !== "hepsi") setTur("hepsi");
  }, [selectedSekmeVar, kind]);
  const filterTabani = useMemo(() => all.filter(g =>
    kind === "hepsi" || kind === "cop" || g.video === (kind === "video")
  ), [all, kind]);
  const sourceVar = filterTabani.some(iceAktarildi) && filterTabani.some(g => !iceAktarildi(g));
  const gruplar = useMemo(() => {
    const gruplar = [
      { ad: "Kare hızı", keys: ["fps60", "fps60alt"] },
      { ad: "Ses", keys: ["sesli", "sessiz"] },
      { ad: "Değerlendirme", keys: PUAN_FILTRELERI },
    ];
    return gruplar.map(grup => ({
      ...grup,
      keys: grup.keys.filter(key => {
        const kosul = GALLERY_FILTERS.find(([k]) => k === key)?.[2];
        return kosul && (filterTabani.some(g => g.oge && kosul(g.oge)) ||
          (kind === "hepsi" && PUAN_FILTRELERI.includes(key) && audio.items.some(a => kosul({ puan: a.score }))));
      }),
    })).filter(grup => grup.keys.length > 1);
  }, [filterTabani, kind, audio.items]);
  const activeFilter = filter.filter(k => gruplar.some(g => g.keys.includes(k)));
  const activeSource = sourceVar ? sourceFilter : "hepsi";
  const filterVar = sourceVar || gruplar.length > 0;
  useEffect(() => {
    setFilter(old => {
      const next = old.filter(k => gruplar.some(g => g.keys.includes(k)));
      return next.length === old.length ? old : next;
    });
    if (!sourceVar) setSourceFilter("hepsi");
    if (!filterVar) setFilterAnchor(null);
  }, [gruplar, sourceVar, filterVar]);
  const list = useMemo(() => {
    const kosullar = GALLERY_FILTERS.filter(([k]) => filter.includes(k) && gruplar.some(g => g.keys.includes(k)));
    return filterTabani.filter(g =>
      (activeSource === "hepsi" || iceAktarildi(g) === (activeSource === "yuklenen")) &&
      kosullar.every(([, , kosul]) => !!g.oge && kosul(g.oge))
    );
  }, [filterTabani, activeSource, filter, gruplar]);
  const allSes = useMemo(() => {
    const keys = filter.filter(k => gruplar.some(g => g.keys.includes(k)));
    if (kind !== "hepsi" || activeSource !== "hepsi" || keys.some(k => !PUAN_FILTRELERI.includes(k))) return BOS_SESLER;
    const kosullar = GALLERY_FILTERS.filter(([k]) => keys.includes(k));
    return kosullar.length ? audio.items.filter(a => kosullar.every(([, , kosul]) => kosul({ puan: a.score }))) : audio.items;
  }, [kind, activeSource, filter, gruplar, audio.items]);
  const allSecilebilir = useMemo(() => [...list.filter(g => g.oge), ...allSes], [list, allSes]);
  const selectedNo = useMemo(
    () => (selection ? new Map(selection.map((g, i) => [secimAnahtari(g), i + 1])) : undefined),
    [selection],
  );
  // Ctrl/Shift + tik secim modunu acar; secim modunda duz tik secer; Shift capadan buraya aralik ekler
  const tikla = (i: number, e: React.MouseEvent, zorla = false) => {
    const tus = zorla || e.ctrlKey || e.metaKey || e.shiftKey;
    if ((!selection && !tus) || !list[i].oge) return open(list, i);
    const s = [...(selection ?? [])],
      g = list[i],
      c = capa.current ? list.findIndex((x) => x.url === capa.current) : -1;
    if (e.shiftKey && c >= 0) {
      for (const x of list.slice(Math.min(c, i), Math.max(c, i) + 1))
        if (x.oge && !s.some((y) => secimAnahtari(y) === x.url)) s.push(x);
    } else {
      const k = s.findIndex((x) => secimAnahtari(x) === g.url);
      k >= 0 ? s.splice(k, 1) : s.push(g);
      capa.current = g.url;
    }
    setSelection(s.length ? s : null);
  };
  const sesSelect = (a: AudioItem, e: React.MouseEvent) => {
    const s = [...(selection ?? [])];
    const sirali = [...allSes].sort((x, y) => y.time - x.time);
    const c = sirali.findIndex(x => secimAnahtari(x) === capa.current);
    const i = sirali.findIndex(x => x.path === a.path);
    if (e.shiftKey && c >= 0 && i >= 0) {
      for (const x of sirali.slice(Math.min(c, i), Math.max(c, i) + 1))
        if (!s.some(y => secimAnahtari(y) === secimAnahtari(x))) s.push(x);
    } else {
      const k = s.findIndex(x => secimAnahtari(x) === secimAnahtari(a));
      k >= 0 ? s.splice(k, 1) : s.push(a);
      capa.current = secimAnahtari(a);
    }
    setSelection(s.length ? s : null);
  };
  const bitir = () => {
    setSelection(null);
    capa.current = null;
  };
  useEffect(() => {
    if (!selection || kind === "cop") return;
    const key = (e: KeyboardEvent) => {
      if (useMediaViewer.getState().i >= 0 || /INPUT|TEXTAREA/.test((e.target as HTMLElement)?.tagName ?? "")) return;
      if (e.key === "Escape") { setSelection(null); capa.current = null; }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a") { e.preventDefault(); setSelection(allSecilebilir); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [selection, kind, allSecilebilir]);
  const sesSelection = (selection ?? []).filter(sesMi);
  const o = (selection ?? []).filter((g): g is VisibleMedia => !sesMi(g)).map(g => g.oge!),
    var_ = o.length > 0 && !sesSelection.length && o.every(x => !x.referans_id),
    video = var_ && o.every((x) => x.video);
  const selectionSayisi = o.length + sesSelection.length;
  const copeAtSelection = async () => {
    if (timeout) return;
    setWait(true);
    bitir();
    try {
      const sesYollari = new Set(sesSelection.map(a => a.path));
      const silinenSesler: string[] = [];
      await moveToTrash([...o, ...sesSelection.map(a => ({ yol: a.path }))], g => {
        if (g.yol && sesYollari.has(g.yol)) silinenSesler.push(g.yol);
      });
      silinenSesler.forEach(path => useRadio.getState().remove(path));
    } finally {
      if (sesSelection.length) window.dispatchEvent(new Event("studio-audio-library-changed"));
      setWait(false);
    }
  };

  const load = async (files: File[]) => {
    const images = files.filter((f) => f.type.startsWith("image/")),
      videolar = files.filter((f) => f.type.startsWith("video/"));
    if (!images.length && !videolar.length)
      return showNotification(catalogText("additional.bae2465f6e68"), true);
    setWait(true);
    let last: string | null = null,
      n = 0;
    try {
      for (const f of videolar) {
        showNotification(catalogText("additional.974098d488df"));
        last = (await uploadVideo(f)).yol;
        n++;
      }
      for (const f of images) {
        showNotification(
          catalogText("additional.t1d6b0137eded", { v0: (images.length > 1 ? ` (${n + 1}/${files.length})` : "") }),
        );
        last = (await uploadImage(f)).yol;
        n++;
      }
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setWait(false);
    if (!n) return;
    await refreshGallery();
    const next = useStudioStatus
        .getState()
        .galeri.filter((c) => c.yol || c.is_ || c.referans_id)
        .map(toVisibleMedia),
      k = next.findIndex((g) => g.oge?.yol === last);
    if (n === 1 && k >= 0) open(next, k);
    showNotification(n === 1 ? "Galeri'ye eklendi." : `${n} dosya Galeri'ye eklendi.`);
  };

  return (
    <Box
      onDragOver={(e) => {
        if (kind !== "cop" && e.dataTransfer.types.includes("Files")) {
          e.preventDefault();
          setSurukleniyor(true);
          clearTimeout(dragIdleTimer.current);
          dragIdleTimer.current = setTimeout(() => setSurukleniyor(false), 1500);
        }
      }}
      onDragLeave={(e) => {
        if (e.relatedTarget instanceof Node && e.currentTarget.contains(e.relatedTarget)) return;
        const rect = e.currentTarget.getBoundingClientRect();
        if (!e.relatedTarget && e.clientX > rect.left && e.clientX < rect.right &&
          e.clientY > rect.top && e.clientY < rect.bottom) return;
        endGalleryDrag();
      }}
      onDrop={(e) => {
        endGalleryDrag();
        if (kind === "cop" || !e.dataTransfer.files.length) return;
        e.preventDefault();
        if (timeout) return;
        load([...e.dataTransfer.files]);
      }}
      sx={{ position: "relative", minHeight: 300 }}
    >
      <Stack direction="row" alignItems="flex-start" justifyContent="space-between" gap={1} sx={{ mb: 2.5 }}>
        <Box sx={{ minWidth: 0, flex: 1, position: "relative", pl: 2.5, pt: 1 }}><Box component="svg" viewBox="0 0 76 58" aria-hidden="true" sx={{ position: "absolute", top: -5, left: -5, width: 64, height: 49, color: "text.secondary", opacity: 0.48, pointerEvents: "none" }}>
            <g fill="none" stroke="currentColor" strokeWidth="1.15" strokeLinecap="round" strokeLinejoin="round">
              <path d="M7 52V7H70 M12 35V12H48" />
              <path d="M7 49C21 40 4 32 17 22C28 14 31 30 21 29C15 28 17 22 22 23" />
              <path d="M69 7C57 20 49 2 37 15C29 24 44 29 45 20C45 15 39 16 39 20" />
              <path d="M12 12C29 12 30 29 19 39 M12 12C12 29 29 30 39 19" />
              <path d="M7 36C2 30 3 23 7 20 M36 7C30 2 23 3 20 7" />
              <path d="M7 52L4 56M70 7L74 4" />
            </g>
          </Box><Typography component="h1" variant="h2" sx={{ fontSize: { xs: 25, md: 32 }, fontFamily: font.milonga, fontWeight: 400, textTransform: "none" }}>
            Galeri
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {all.length + audio.items.length} {catalogText("additional.a4d9e933827a")} {all.filter(g => !g.video).length} {catalogText("additional.1e4550191260")} {all.filter(g => g.video).length} video · {audio.items.length} ses
          </Typography>
        </Box>
        <Stack direction="row" alignItems="center" gap={0.75} flexWrap="nowrap" sx={{ flexShrink: 0 }}>
          {kind !== "cop" && !audioTab && filterVar && <Button size="small" variant="outlined" startIcon={<SlidersHorizontal size={15} />} sx={{ minWidth: 0, px: 1, fontSize: { xs: 11, sm: 13 }, whiteSpace: "nowrap", "& .MuiButton-startIcon": { mr: .5 } }} onClick={e => setFilterAnchor(e.currentTarget)} aria-expanded={!!filterAnchor}>
            Filtrele{filter.length || sourceFilter !== "hepsi" ? ` (${filter.length + Number(sourceFilter !== "hepsi")})` : ""}
          </Button>}
          {kind !== "cop" && !audioTab && <Button size="small" variant="outlined" startIcon={<Grid2X2 size={15} />} sx={{ minWidth: 0, px: 1, fontSize: { xs: 11, sm: 13 }, whiteSpace: "nowrap", "& .MuiButton-startIcon": { mr: .5 } }}
            onClick={e => setGorunumAnchor(e.currentTarget)} aria-expanded={!!gorunumAnchor}>
            {t("ui.view")}
          </Button>}
        </Stack>
      </Stack>
      <Stack direction="row" alignItems="center" sx={{ minWidth: 0, borderBottom: 1, borderColor: "divider" }}>
        <Tabs value={selectedSekmeVar ? kind : false} variant="scrollable" scrollButtons="auto" allowScrollButtonsMobile onChange={(_, v: string) => { bitir(); setFilterAnchor(null); setGorunumAnchor(null); setTur(v); }} aria-label={t("gallery.kind")}
          sx={{ minHeight: 38, minWidth: 0, maxWidth: "100%", "& .MuiTabs-list, & .MuiTabs-flexContainer": { justifyContent: "flex-start" }, "& .MuiTabs-scrollButtons.Mui-disabled": { display: "none" }, "& .MuiTabs-scrollButtons": { width: 28 }, "& .MuiTab-root": { minHeight: 38, minWidth: 0, px: { xs: 1, sm: 1.5 }, fontSize: { xs: 13, sm: 15 }, textTransform: "none", fontWeight: 600 }, "& .MuiTab-root .MuiTypography-root": { fontSize: { xs: 10, sm: 12 } }, "& .MuiTabs-indicator": { height: 2 } }}>
          {sekmeler.map(([v, name, n]) => (
            <Tab key={v} value={v} label={<Stack direction="row" alignItems="center" gap={0.75}><span>{name}</span><Typography component="span" variant="caption" color={kind === v ? "primary.main" : "text.secondary"}>{n}</Typography></Stack>} />
          ))}
          <Tab value="cop" label={<Stack direction="row" alignItems="center" gap={0.75}><Trash2 size={16} /><span>{t("gallery.trash")}</span></Stack>} />
        </Tabs>
      </Stack>
      {kind === "cop" ? <Box sx={{ pt: 2 }}>{cop}</Box> : audioTab ? <AudioGallery items={audio.items.filter(g => g.kind === kind)} error={audio.error} /> : <>
      <Popover open={filterVar && !!filterAnchor} anchorEl={filterAnchor} onClose={() => setFilterAnchor(null)} anchorOrigin={{ vertical: "bottom", horizontal: "right" }} transformOrigin={{ vertical: "top", horizontal: "right" }}>
        <Box sx={{ p: 2, width: 260, maxWidth: "90vw" }}>
          {sourceVar && <>
            <Typography variant="subtitle2">{t("gallery.source")}</Typography>
            <RadioGroup value={activeSource} onChange={(_, v) => { bitir(); setSourceFilter(v); }}>
              {[["hepsi", t("gallery.all")], ["uretilen", "Üretilenler"], ["yuklenen", "Yüklenenler"]].map(([v, name]) =>
                <FormControlLabel key={v} value={v} control={<Radio size="small" />} label={name} />
              )}
            </RadioGroup>
          </>}
          {gruplar.map(grup => (
            <Box key={grup.ad} sx={{ mt: 1.5 }}>
              <Typography variant="subtitle2">{grup.ad}</Typography>
              <RadioGroup value={activeFilter.find(k => grup.keys.includes(k)) ?? "hepsi"}
                onChange={(_, v) => {
                  bitir();
                  setFilter(old => [...old.filter(k => !grup.keys.includes(k)), ...(v === "hepsi" ? [] : [v])]);
                }}>
                <FormControlLabel value="hepsi" control={<Radio size="small" />} label={t("gallery.all")} />
                {grup.keys.map(k => <FormControlLabel key={k} value={k} control={<Radio size="small" />}
                  label={GALLERY_FILTERS.find(([v]) => v === k)?.[1]} />)}
              </RadioGroup>
            </Box>
          ))}
          <Button fullWidth size="small" variant="outlined" sx={{ mt: 1 }} onClick={() => { bitir(); setFilter([]); setSourceFilter("hepsi"); }}>{t("gallery.clearFilters")}</Button>
        </Box>
      </Popover>
      <Stack direction="row" alignItems="center" justifyContent="space-between" flexWrap="wrap" gap={1} sx={{ py: 1.5 }}>
        <Stack direction="row" gap={0.75} flexWrap="wrap">
          {sourceFilter !== "hepsi" && <Button size="small" variant="subtle" endIcon={<X size={12} />} onClick={() => { bitir(); setSourceFilter("hepsi"); }}>{sourceFilter === "uretilen" ? t("ui.generated") : t("ui.uploaded")}</Button>}
          {filter.map(k => <Button key={k} size="small" variant="subtle" endIcon={<X size={12} />} onClick={() => { bitir(); setFilter(old => old.filter(x => x !== k)); }}>{GALLERY_FILTERS.find(([v]) => v === k)?.[1]}</Button>)}
        </Stack>

      </Stack>

      <Popover open={!!gorunumAnchor} anchorEl={gorunumAnchor} onClose={() => setGorunumAnchor(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }} transformOrigin={{ vertical: "top", horizontal: "right" }}>
        <Stack gap={1.5} sx={{ p: 2.5, width: 280, maxWidth: "85vw" }}>
          <Typography variant="subtitle1">{t("gallery.viewSettings")}</Typography>
          <FormControlLabel label={t("gallery.showPreviews")} control={<Checkbox checked={showMediaPreviews} onChange={(_, checked) => setUi({ showMediaPreviews: checked })} />} />
          <Typography variant="subtitle2">{t("gallery.playback")}</Typography>
          <RadioGroup value={videoModu} onChange={(_, value) => {
            if (value !== "off" && value !== "hover" && value !== "auto") return;
            setVideoModu(value);
            try { localStorage.setItem(VIDEO_AYARI, value); } catch { /* oturumluk ayar */ }
          }}>
            <FormControlLabel value="off" disabled={!showMediaPreviews} control={<Radio />} label={t("gallery.off")} />
            <FormControlLabel value="hover" disabled={!showMediaPreviews} control={<Radio />} label={t("gallery.hover")} />
            <FormControlLabel value="auto" disabled={!showMediaPreviews} control={<Radio />} label={t("gallery.auto")} />
          </RadioGroup>
          <Typography variant="caption" color="text.secondary">{t("gallery.playbackHint")}</Typography>
          <Box sx={{ borderTop: 1, borderColor: "divider", pt: 1.5 }}>
            <Typography variant="subtitle2">{t("gallery.cardSize")}</Typography>
            <Stack direction="row" alignItems="center" gap={1}>
              <Grid3X3 size={16} />
              <Slider aria-label={t("gallery.cardSize")} min={KART_MIN} max={KART_MAX} step={10} value={kartSize}
                valueLabelDisplay="auto" valueLabelFormat={v => `${v} px`}
                onChange={(_, v) => { if (typeof v !== "number") return; setKartSize(v); try { localStorage.setItem(KART_AYARI, String(v)); } catch { /* oturumluk ayar */ } }} />
              <Grid2X2 size={16} />
            </Stack>
          </Box>
        </Stack>
      </Popover>

      {!list.length && !allSes.length ? (
        <Empty
          baslik={all.length || audio.items.length ? localizeReview("reviewedUi.b16a65a56ed4") : localizeReview("reviewedUi.be84165f8ee6")}
          metin={
            all.length || audio.items.length
              ? localizeReview("reviewedUi.9ec8bfe2da1c")
              : localizeReview("reviewedUi.926e0eb1db55")
          }
        />
      ) : (
        <Izgara
          key={`${kind}/${sourceFilter}/${filter}`}
          liste={list}
          audio={allSes}
          boyut={kartSize}
          videoModu={videoModu}
          secili={selectedNo}
          onTik={tikla}
          onSec={(i, e) => tikla(i, e, true)}
          onAudioSec={sesSelect}
        />
      )}



      {selection && (
        <Stack
          direction="column"
          alignItems="stretch"
          gap={1}
          flexWrap="wrap"
          sx={{
            position: "sticky", bottom: 12, zIndex: 4, mx: "auto", mt: 2,
            width: "fit-content", maxWidth: "100%", p: 2, borderRadius: "16px",
            bgcolor: "surface.s3", border: 1, borderColor: "divider", boxShadow: 12,
            animation: "galleryDockIn 180ms ease-out",
            "@keyframes galleryDockIn": { from: { opacity: 0, transform: "translateY(12px)" }, to: { opacity: 1, transform: "translateY(0)" } },
            "@media (prefers-reduced-motion: reduce)": { animation: "none" },
          }}
        >
          <Stack direction="row" alignItems="center" gap={2}>
          <Typography sx={{ flex: 1, fontWeight: 650, fontSize: 16 }}>
            {selectionSayisi ? `${selectionSayisi} ${sesSelection.length ? (o.length ? catalogText("additional.64c983cddd22") : "ses") : video ? "video" : o.every(x => !x.video) ? "görsel" : catalogText("additional.64c983cddd22")} seçildi` : t("ui.selectOutputs")}
          </Typography>
          <Button
            size="small"
            variant="ghost"
            onClick={() => setSelection(allSecilebilir)}
          >
            {t("ui.selectAll")}
          </Button>
          <Button size="small" variant="ghost" onClick={bitir} aria-label={t("gallery.closeSelection")}><X size={20} /></Button>
          </Stack>
          <Stack direction="row" gap={1} flexWrap="wrap" justifyContent="center" sx={{ borderTop: 1, borderColor: "divider", pt: 1.5 }}>
          {video && o.length >= 2 && (
            <Button
              size="medium"
              sx={{ flexDirection: "column", gap: 1, minWidth: 76, py: 1.5 }}
              variant="subtle"
              disabled={timeout}
              onClick={async () => {
                setWait(true);
                showNotification(catalogText("additional.t211b774ad432", { v0: (o.length) }));
                try {
                  await mergeMedia(o.map(source));
                  bitir();
                  await refreshGallery();
                  showNotification(catalogText("additional.968523646d6d"));
                } catch (e) {
                  showNotification((e as Error).message, true);
                }
                setWait(false);
              }}
            >
              <Combine size={24} />
              {t("ui.merge")}
            </Button>
          )}
          {video && o.every((x) => x.yol) && (
            <Button
              size="medium"
              sx={{ flexDirection: "column", gap: 1, minWidth: 76, py: 1.5 }}
              variant="subtle"
              onClick={async () => {
                if (
                  !(await confirmAction(
                    `${o.length} video akıcılaştırılsın mı? Her biri birkaç dakika sürer.`,
                    catalogText("additional.2f9e9906b5ad"),
                  ))
                )
                  return;
                bitir();
                topluIs("Akıcılaştır sıraya girdi", o, (x) => interpolateVideo(x.yol!));
              }}
            >
              <Zap size={24} />
              {t("ui.interpolateFrames")}
            </Button>
          )}
          {var_ && o.every((x) => !x.yarim && (x.video || !x.is_)) && (
            <Button
              size="medium"
              sx={{ flexDirection: "column", gap: 1, minWidth: 76, py: 1.5 }}
              variant="subtle"
              onClick={async () => {
                if (
                  !(await confirmAction(
                    `${o.length} çıktı 2× büyütülsün mü? Videoda uzun sürebilir.`,
                    catalogText("additional.2f9e9906b5ad"),
                  ))
                )
                  return;
                bitir();
                topluIs("Büyüt sıraya girdi", o, (x) => upscaleMedia(source(x)));
              }}
            >
              <Maximize size={24} />
              {t("ui.upscale")}
            </Button>
          )}
          {var_ && o.every(canConvertToSideBySide) && (
            <Button
              size="medium"
              sx={{ flexDirection: "column", gap: 1, minWidth: 76, py: 1.5 }}
              variant="subtle"
              onClick={async () => {
                if (
                  !(await confirmAction(
                    `${o.length} video VR için 3D'ye (Full SBS) çevrilsin mi? Kopyalar Çıktılar > vr klasörüne gelir.`,
                    catalogText("additional.2f9e9906b5ad"),
                  ))
                )
                  return;
                bitir();
                topluIs("3D VR sıraya girdi", o, (x) => createSideBySideVideo(source(x)));
              }}
            >
              <Glasses size={24} />
              3D VR
            </Button>
          )}
          {selectionSayisi > 0 && (
            <Button
              size="medium"
              sx={{ flexDirection: "column", gap: 1, minWidth: 76, py: 1.5 }}
              variant="subtle"
              color="error"
              disabled={timeout}
              onClick={() => void copeAtSelection()}
            >
              <Trash2 size={24} />
              {t("ui.moveToTrash")}
            </Button>
          )}
          </Stack>
        </Stack>
      )}

      </>}
      {kind !== "cop" && surukleniyor && (
        <Box
          sx={{
            position: "absolute",
            inset: 0,
            borderRadius: "10px",
            border: 2,
            borderStyle: "dashed",
            borderColor: "primary.main",
            bgcolor: "var(--legacy-rgb-rgba-0-0-0-p5)",
            display: "grid",
            placeItems: "center",
            pointerEvents: "none",
            zIndex: 3,
          }}
        >
          <Button size="small" variant="outlined" onClick={endGalleryDrag}
            sx={{ position: "absolute", top: 12, right: 12, pointerEvents: "auto" }}>
            {t("ui.close")}
          </Button>
          <Typography variant="h3">{t("ui.dropToAddToTheGallery")}</Typography>
        </Box>
      )}
    </Box>
  );
}
