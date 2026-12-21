import { getLocale } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { translateUi as translateCatalog } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Box,
  Button,
  Dialog,
  IconButton,
  Tooltip,
  Typography,
  useMediaQuery,
} from "@mui/material";
import { useTheme } from "@mui/material/styles";
import {
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  FolderOpen,
  Info,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { outputUrl, jobFileUrl, LEGACY_INTERFACE_PATH } from "../../api/client";
import {
  upscaleMedia,
  fetchJobDetails,
  fetchReferenceDetails,
  fetchPathDetails,
  showInFolder,
  savePrompt,
  fetchPrompts,
  rateMedia,
  interpolateVideo,
  createSideBySideVideo,
} from "../../api/endpoints";
import { Kbd } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { copyToClipboard } from "../../lib/clipboard";
import { showNotification, runWithNotification, confirmAction } from "../../state/notifications";
import { refreshGallery, queueStatusMessage, useStudioStatus, refreshStatus } from "../../state/status";
import { MediaDetails } from "./MediaDetails";
import { MediaLineage } from "./MediaLineage";
import { TheaterMask } from "../twoD/components/TheaterMask";
import { openTwoD, useTwoDStore } from "../twoD/store/useTwoDStore";
import { loadJobIntoForm, loadImageIntoForm } from "../create/loadIntoForm";
import { startVideoFrom } from "../create/toVideo";
import { moveToTrash, getGallerySource, source, getGalleryItemPath, canConvertToSideBySide, useMediaViewer, isLocalHost } from "./media";

// goruntuleyici.js: tekerlek / +- / cift tik / iki parmakla yakinlastirma; buyukken surukleyerek gezinme
function Resim({
  src,
  onBoyut: onSize,
}: {
  src: string;
  onBoyut?: (w: number, h: number) => void;
}) {
  const [z, setZ] = useState({ s: 1, x: 0, y: 0 });
  const p = useRef(new Map<number, { x: number; y: number }>());
  const g = useRef<{
    sik?: { d: number; s: number };
    sur?: { x: number; y: number };
    bas?: { x: number; y: number; t: number };
    son?: { x: number; y: number; t: number };
  }>({});
  const img = useRef<HTMLImageElement>(null);
  const configure = (s: number, x = z.x, y = z.y) => {
    s = Math.min(6, Math.max(1, s));
    setZ(s === 1 ? { s, x: 0, y: 0 } : { s, x, y });
  };
  useEffect(() => setZ({ s: 1, x: 0, y: 0 }), [src]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (e.key === "+" || e.key === "=") configure(z.s * 1.5);
      else if (e.key === "-") configure(z.s / 1.5);
      else if (e.key === "0") configure(1);
    };
    addEventListener("keydown", k);
    return () => removeEventListener("keydown", k);
  });
  const ciftTik = (cx: number, cy: number) => {
    if (z.s > 1) return configure(1);
    const r = img.current!.getBoundingClientRect(),
      s = 2.5;
    configure(
      s,
      (cx - r.left - r.width / 2) * (1 - s),
      (cy - r.top - r.height / 2) * (1 - s),
    );
  };
  return (
    <Box
      component="img"
      ref={img}
      src={src}
      alt=""
      draggable={false}
      onLoad={(e) =>
        onSize?.(e.currentTarget.naturalWidth, e.currentTarget.naturalHeight)
      }
      onWheel={(e) => configure(z.s * (e.deltaY < 0 ? 1.2 : 1 / 1.2))}
      onPointerDown={(e) => {
        p.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
        e.currentTarget.setPointerCapture(e.pointerId);
        g.current.bas =
          p.current.size === 1
            ? { x: e.clientX, y: e.clientY, t: e.timeStamp }
            : undefined;
        if (p.current.size === 2) {
          const [a, b] = [...p.current.values()];
          g.current.sik = { d: Math.hypot(a.x - b.x, a.y - b.y), s: z.s };
          g.current.sur = undefined;
        } else if (z.s > 1)
          g.current.sur = { x: e.clientX - z.x, y: e.clientY - z.y };
      }}
      onPointerMove={(e) => {
        if (!p.current.has(e.pointerId)) return;
        p.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (g.current.sik && p.current.size === 2) {
          const [a, b] = [...p.current.values()];
          configure(
            (g.current.sik.s * Math.hypot(a.x - b.x, a.y - b.y)) /
              g.current.sik.d,
          );
        } else if (g.current.sur)
          setZ({
            ...z,
            x: e.clientX - g.current.sur.x,
            y: e.clientY - g.current.sur.y,
          });
      }}
      onPointerUp={(e) => {
        p.current.delete(e.pointerId);
        const b = g.current.bas;
        if (
          b &&
          !p.current.size &&
          e.timeStamp - b.t < 300 &&
          Math.hypot(e.clientX - b.x, e.clientY - b.y) < 10
        ) {
          const s = g.current.son;
          if (
            s &&
            e.timeStamp - s.t < 350 &&
            Math.hypot(e.clientX - s.x, e.clientY - s.y) < 40
          ) {
            g.current.son = undefined;
            ciftTik(e.clientX, e.clientY);
          } else g.current.son = { x: e.clientX, y: e.clientY, t: e.timeStamp };
        }
        if (p.current.size < 2) g.current.sik = undefined;
        if (!p.current.size) {
          g.current.bas = undefined;
          g.current.sur = undefined;
        }
      }}
      onPointerCancel={(e) => {
        p.current.delete(e.pointerId);
        g.current = {};
      }}
      sx={{
        maxWidth: "100%",
        maxHeight: "100%",
        objectFit: "contain",
        touchAction: "none",
        userSelect: "none",
        cursor: z.s > 1 ? "grab" : "zoom-in",
        transform:
          z.s === 1 ? undefined : `translate(${z.x}px, ${z.y}px) scale(${z.s})`,
        transition: g.current.sur || g.current.sik ? "none" : "transform .12s",
      }}
    />
  );
}

export function Viewer() {
  useTranslation();
  const { liste: list, i, ac: open, kapat: close } = useMediaViewer();
  const t = useTheme();
  const masaustu = useMediaQuery(t.breakpoints.up("md"));
  const d = useStudioStatus((s) => s.d);
  const [detayKaydi, setDetay] = useState<{ url: string; veri: any } | null>(null);
  const [info, setInfo] = useState(false);
  const [formaAliniyor, setFormaAliniyor] = useState(false);
  const [cozunurluk, setCozunurluk] = useState<[number, number] | null>(null);
  const [, refresh] = useState(0);
  const dokun = useRef<{ x: number; y: number } | null>(null);
  const video = useRef<HTMLVideoElement>(null);
  const g = list[i],
    o = g?.oge;
  const url = g?.url;
  const detay = detayKaydi && detayKaydi.url === url ? detayKaydi.veri : null;
  const filePath = o && (detay?.dosya_yolu || getGalleryItemPath(o));

  useEffect(() => {
    setCozunurluk(null);
  }, [g?.url]);
  useEffect(() => {
    if (!info || !o || !url) return;
    let active = true;
    (o.referans_id ? fetchReferenceDetails(o.referans_id) : o.is_ ? fetchJobDetails(o.is_) : fetchPathDetails(o.yol!)).then(
      (data) => { if (active) setDetay({ url, veri: data }); },
      (e) => {
        if (!active) return;
        showNotification(e.message, true);
        setDetay({ url, veri: {} });
      },
    );
    return () => { active = false; };
  }, [info, o, url]);

  const git = (yon: number) => {
    const k = i + yon;
    if (k >= 0 && k < list.length) open(list, k);
  };
  const puan = async (p: number) => {
    if (!o || o.yarim) return;
    const next = p;
    if (!(await runWithNotification(() => rateMedia(getGallerySource(o), next)))) return;
    o.puan = next;
    refresh((n) => n + 1);
    refreshGallery();
    if (next > 0 && o.prompt) {
      // tarifler.js promptKaydet: begenilen ciktinin promptu kaydedilir (zaten kayitliysa tekrar eklenmez)
      try {
        const l = await fetchPrompts();
        if (!l.some((x) => x.model === o.model && x.metin === o.prompt)) {
          await savePrompt(o.model!, o.prompt);
          showNotification(catalogText("additional.5b22a421d624"));
        }
      } catch (e) {
        showNotification((e as Error).message, true);
      }
    }
  };
  const kopyala = async () => {
    if (!filePath) return;
    await runWithNotification(async () => {
      const path = o?.referans_id && !detay?.dosya_yolu
        ? (await fetchReferenceDetails(o.referans_id)).dosya_yolu
        : filePath;
      await copyToClipboard(path);
      showNotification("Kopyalandı: " + path);
    });
  };
  const remove = async () => {
    if (!o) return;
    if (!(await moveToTrash([o]))) return;
    const l = list.filter((_, k) => k !== i);
    l.length ? open(l, Math.min(i, l.length - 1)) : close();
  };
  const indir = () => {
    const a = Object.assign(document.createElement("a"), {
      href: g.url,
      download: o?.referans_id ? `${g.ad.replace(/\.[^.]+$/, "")}.png` : g.ad,
    });
    a.click();
  };
  const jobs =
    o &&
    ([
      o.referans_id && {
        ad: "2D sohbetine ekle",
        f: () => {
          const attachments = useTwoDStore.getState().attachments;
          openTwoD([...new Set([...attachments, o.referans_id!])]);
          close();
        },
      },
      o.referans_id && typeof ClipboardItem !== "undefined" && navigator.clipboard?.write && {
        ad: "Görseli kopyala",
        f: async () => {
          await runWithNotification(async () => {
            const png = fetch(g.url).then(r => {
              if (!r.ok) throw new Error("Görsel okunamadı.");
              return r.blob();
            });
            await navigator.clipboard.write([new ClipboardItem({ "image/png": png })]);
            showNotification(catalogText("additional.3ad581a775cb"));
          });
        },
      },
      {
        // video: zincirse son parcanin kayipsiz karesi, degilse videodan cikarilan son kare
        ad: g.video ? "Son kareden zincir" : "Bundan yeni zincir",
        f: async () => {
          const url = !g.video
            ? g.url
            : o.is_
              ? jobFileUrl(o.is_, "son.png")
              : "/sonkare" + outputUrl(o.yol!);
          const ok = await runWithNotification(() =>
            startVideoFrom(url, g.video ? "önceki videonun son karesi" : g.ad, {
              fromVideo: g.video,
              continueJob: g.video ? o.is_ : undefined,
            }),
          );
          if (ok) close();
        },
      },
      o.yol &&
        g.video && {
          ad: "Akıcılaştır",
          f: async () => {
            if (
              !(await confirmAction(
                catalogText("additional.4cc6e19d53ea"),
                catalogText("additional.0cb25ae80fcf"),
              ))
            )
              return;
            if (await runWithNotification(() => interpolateVideo(o.yol!))) {
              showNotification(
                queueStatusMessage(
                  d,
                  "Ara kareler üretiliyor; bitince akıcı kopya Çıktılar'a gelir.",
                ),
              );
              refreshStatus();
            }
          },
        },
      !o.referans_id && !o.yarim &&
        !(o.is_ && !g.video) && {
          ad: "2× büyüt",
          f: async () => {
            if (
              !(await confirmAction(
                catalogText("additional.86c51389a55d"),
                translateCatalog("ui.upscale"),
              ))
            )
              return;
            if (await runWithNotification(() => upscaleMedia(source(o)))) {
              showNotification(
                queueStatusMessage(d, "Büyütülüyor; bitince 2× kopya Çıktılar'a gelir."),
              );
              refreshStatus();
            }
          },
        },
      canConvertToSideBySide(o) && {
        ad: "3D VR",
        f: async () => {
          if (
            !(await confirmAction(
              catalogText("additional.5872f9a79209"),
              "3D VR",
            ))
          )
            return;
          if (await runWithNotification(() => createSideBySideVideo(source(o)))) {
            showNotification(
              queueStatusMessage(d, "3D'ye çevriliyor; bitince kopya Çıktılar'a gelir."),
            );
            refreshStatus();
          }
        },
      },
    ].filter(Boolean) as { ad: string; f: () => void }[]);

  useEffect(() => {
    if (!g) return;
    const k = (e: KeyboardEvent) => {
      if (
        /INPUT|TEXTAREA/.test((e.target as HTMLElement).tagName) ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey
      )
        return;
      const t = e.key;
      if (t === "ArrowLeft") git(-1);
      else if (t === "ArrowRight") git(1);
      else if (t === "Home") open(list, 0);
      else if (t === "End") open(list, list.length - 1);
      else if (t === "Delete" || t === "x" || t === "X") remove();
      else if (t === "1") puan(1);
      else if (t === "2") puan(-1);
      else if (t === "3") puan(2);
      else if (t === "i" || t === "I") setInfo((b) => !b);
      else if (t === "d" || t === "D") indir();
      else if (t === "c" || t === "C") kopyala();
      else if ((t === "e" || t === "E") && o && isLocalHost)
        runWithNotification(() => showInFolder(getGallerySource(o)));
      else if (
        t === " " &&
        video.current &&
        !/BUTTON|A|VIDEO/.test((e.target as HTMLElement).tagName)
      ) {
        video.current.paused
          ? video.current.play().catch(() => {})
          : video.current.pause();
      } else return;
      e.preventDefault();
    };
    addEventListener("keydown", k);
    return () => removeEventListener("keydown", k);
  });

  if (!g) return null;
  const panel = info && o && (
    <Box
      sx={{
        width: { xs: "100%", md: 360 },
        flexShrink: 0,
        maxHeight: { xs: "45dvh", md: "none" },
        overflow: "auto",
        p: 3,
        bgcolor: "surface.s1",
        borderLeft: { md: 1 },
        borderTop: { xs: 1, md: 0 },
        borderColor: "divider",
      }}
    >
      <MediaLineage oge={o} />
      <Typography variant="h4" sx={{ mb: 2 }}>
        {translateCatalog("ui.howItWasMade")}
      </Typography>
      {cozunurluk && (
        <Box sx={{ mb: 2.5 }}>
          <Typography variant="label" component="div" sx={{ mb: 0.75 }}>
            {translateCatalog("ui.resolution")}
          </Typography>
          <Typography
            sx={{ typography: "mono", fontSize: 12, color: "text.secondary" }}
          >
            {cozunurluk[0]}×{cozunurluk[1]} ·{" "}
            {((cozunurluk[0] * cozunurluk[1]) / 1e6).toFixed(1)} MP
          </Typography>
        </Box>
      )}
      {o.referans_id ? (
        <Stack gap={1.5}>
          <Typography variant="body2">{translateCatalog("ui.uploadedReferenceImage")}</Typography>
          {o.yuklendi && o.yuklendi !== "Referans görsel" && <Typography variant="body2">{o.yuklendi}</Typography>}
          {o.zaman ? <Typography variant="body2">Eklenme tarihi · {new Date(o.zaman * 1000).toLocaleString(getLocale())}</Typography> : null}
          <Typography variant="body2">
            PNG{typeof detay?.bayt === "number" && ` · ${(detay.bayt / 1024).toLocaleString(getLocale(), { maximumFractionDigits: 1 })} KB`}
          </Typography>
          <Box>
            <Typography variant="label" component="div">Dosya yolu</Typography>
            <Button size="small" variant="ghost" startIcon={<Copy size={14} />} onClick={kopyala}
              sx={{ textTransform: "none", textAlign: "left", overflowWrap: "anywhere" }}>
              {filePath}
            </Button>
          </Box>
        </Stack>
      ) : detay ? (
        <MediaDetails d={o.is_ ? { tur: "zincir", ...detay } : detay} />
      ) : (
        <Typography variant="body2">{translateCatalog("loading")}</Typography>
      )}
      {!o.is_ && o.yol && detay?.tur === "duzenle" &&
        !detay.bolgesel && !detay.yuklendi && typeof detay.en === "string" && (
          <Button
            size="small"
            variant="outlined"
            sx={{ mt: 1 }}
            disabled={formaAliniyor}
            onClick={async () => {
              setFormaAliniyor(true);
              try {
                if (await loadImageIntoForm(o.yol!)) close();
              } finally {
                setFormaAliniyor(false);
              }
            }}
          >
            {translateCatalog("ui.editInCreate")}
          </Button>
        )}
      {o.is_ && (
        <Stack direction="row" gap={1} flexWrap="wrap" sx={{ mt: 1 }}>
          <Button
            size="small"
            variant="outlined"
            onClick={async () => {
              if (await loadJobIntoForm(o.is_!)) close();
            }}
          >
            {translateCatalog("ui.openInCreate")}
          </Button>
          <Button
            size="small"
            variant="ghost"
            component="a"
            href={LEGACY_INTERFACE_PATH}
            target="_blank"
          >
            {translateCatalog("ui.segmentsVersionsAndRerunsAreAvailableInThe")}
          </Button>
        </Stack>
      )}
    </Box>
  );
  return (
    <Dialog
      open
      fullScreen
      onClose={close}
      slotProps={{
        paper: { sx: { bgcolor: "var(--legacy-hex-08090a)", backgroundImage: "none" } },
      }}
    >
      <Stack
        direction="row"
        alignItems="center"
        gap={1}
        sx={{
          px: { xs: 1.5, md: 3 },
          height: 52,
          flexShrink: 0,
          color: "var(--legacy-hex-e8e8e8)",
        }}
      >
        <IconButton
          onClick={close}
          aria-label="Kapat (Esc)"
          sx={{ color: "inherit" }}
        >
          <X size={20} />
        </IconButton>
        <Typography variant="mono" sx={{ color: "var(--legacy-hex-9a9a9a)" }}>
          {i + 1} / {list.length}
        </Typography>
        {o && (
          <Tooltip title={`Yolu kopyala (C): ${filePath}`}>
            <Button
              size="small"
              variant="ghost"
              onClick={kopyala}
              startIcon={<Copy size={13} />}
              sx={{
                color: "var(--legacy-hex-bdbdbd)",
                minWidth: 0,
                maxWidth: { xs: 120, md: 360 },
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
                display: "block",
              }}
            >
              {g.ad}
            </Button>
          </Tooltip>
        )}
        <Box sx={{ flex: 1 }} />
        {o && !o.yarim && (
          <Box sx={{ "& .cl-mask-button": { width: 38, height: 42 } }}>
            <TheaterMask favorite={(o.puan ?? 0) > 0} score={o.puan ?? 0} onRate={n => void puan(n)} />
          </Box>
        )}
        <Tooltip title={translateCatalog("ui.downloadD")}>
          <IconButton onClick={indir} sx={{ color: "var(--legacy-hex-bdbdbd)" }}>
            <Download size={18} />
          </IconButton>
        </Tooltip>
        {o && isLocalHost && (masaustu || o.referans_id) && (
          <Tooltip title={translateCatalog("ui.showInFolderE")}>
            <IconButton
              onClick={() => runWithNotification(() => showInFolder(getGallerySource(o)))}
              sx={{ color: "var(--legacy-hex-bdbdbd)" }}
            >
              <FolderOpen size={18} />
            </IconButton>
          </Tooltip>
        )}
        {o && (
          <Tooltip title={translateCatalog("ui.detailsI")}>
            <IconButton
              onClick={() => setInfo(!info)}
              sx={{ color: info ? "primary.main" : "var(--legacy-hex-bdbdbd)" }}
            >
              <Info size={18} />
            </IconButton>
          </Tooltip>
        )}
        {o && (
          <Tooltip title={translateCatalog("ui.moveToTrashDelCtrlzToUndo")}>
            <IconButton onClick={remove} sx={{ color: "var(--legacy-hex-bdbdbd)" }}>
              <Trash2 size={18} />
            </IconButton>
          </Tooltip>
        )}
      </Stack>
      <Box
        sx={{
          flex: 1,
          minHeight: 0,
          display: "flex",
          flexDirection: { xs: "column", md: "row" },
        }}
      >
        <Box
          sx={{
            flex: 1,
            minHeight: 0,
            position: "relative",
            display: "grid",
            // Satir ve sutun kutunun boyuna sabit: yoksa satir icerige gore buyur, resmin
            // maxHeight %100'u bir sey sinirlamaz ve uzun gorsel ekrandan tasar
            gridTemplateRows: "minmax(0, 1fr)",
            gridTemplateColumns: "minmax(0, 1fr)",
            placeItems: "center",
            overflow: "hidden",
            p: { md: 2 },
          }}
          onTouchStart={(e) => {
            const x = e.touches[0];
            dokun.current =
              e.touches.length === 1 &&
              !(
                e.target instanceof HTMLVideoElement &&
                x.clientY > e.target.getBoundingClientRect().bottom - 70
              )
                ? { x: x.clientX, y: x.clientY }
                : null;
          }}
          onTouchEnd={(e) => {
            const s = dokun.current;
            if (!s) return;
            const x = e.changedTouches[0],
              dx = x.clientX - s.x,
              dy = x.clientY - s.y;
            if (Math.abs(dx) > 60 && Math.abs(dx) > 1.5 * Math.abs(dy))
              git(dx < 0 ? 1 : -1);
            dokun.current = null;
          }}
          onClick={(e) => {
            if (e.target === e.currentTarget) close();
          }}
        >
          {g.video ? (
            <Box
              component="video"
              ref={video}
              key={g.url}
              src={g.url}
              onLoadedMetadata={(e: any) =>
                setCozunurluk([
                  e.currentTarget.videoWidth,
                  e.currentTarget.videoHeight,
                ])
              }
              controls
              autoPlay
              loop
              playsInline
              sx={{ maxWidth: "100%", maxHeight: "100%" }}
            />
          ) : (
            <Resim src={g.url} onBoyut={(w, h) => setCozunurluk([w, h])} />
          )}
          {masaustu && i > 0 && (
            <IconButton
              onClick={() => git(-1)}
              aria-label={translateCatalog("ui.previous")}
              sx={{
                position: "absolute",
                left: 12,
                bgcolor: "var(--legacy-rgb-rgba-0-0-0-p5)",
                color: "var(--legacy-hex-fff)",
                "&:hover": { bgcolor: "var(--legacy-rgb-rgba-0-0-0-p75)" },
              }}
            >
              <ChevronLeft />
            </IconButton>
          )}
          {masaustu && i < list.length - 1 && (
            <IconButton
              onClick={() => git(1)}
              aria-label="Sonraki"
              sx={{
                position: "absolute",
                right: 12,
                bgcolor: "var(--legacy-rgb-rgba-0-0-0-p5)",
                color: "var(--legacy-hex-fff)",
                "&:hover": { bgcolor: "var(--legacy-rgb-rgba-0-0-0-p75)" },
              }}
            >
              <ChevronRight />
            </IconButton>
          )}
        </Box>
        {panel}
      </Box>
      {o && (jobs?.length ?? 0) > 0 && (
        <Stack
          direction="row"
          alignItems="center"
          gap={1}
          flexWrap="wrap"
          sx={{
            px: { xs: 1.5, md: 3 },
            py: 1.5,
            pb: "calc(12px + env(safe-area-inset-bottom))",
            flexShrink: 0,
          }}
        >
          <Typography variant="label" sx={{ color: "var(--legacy-hex-8a8a8a)", mr: 1 }}>
            {o.referans_id ? translateCatalog("ui.useImage") : translateCatalog("ui.enhance")}
          </Typography>
          {jobs!.map((x) => (
            <Button
              key={x.ad}
              size="small"
              variant="outlined"
              onClick={x.f}
              sx={{ color: "var(--legacy-hex-ddd)", borderColor: "var(--legacy-rgb-rgba-255-255-255-p2)" }}
            >
              {x.ad}
            </Button>
          ))}
          <Box sx={{ flex: 1 }} />
          {masaustu && (
            <Typography variant="caption" sx={{ color: "var(--legacy-hex-777)" }}>
              <Kbd>←</Kbd> <Kbd>→</Kbd> gezin · <Kbd>+</Kbd>/<Kbd>−</Kbd>{" "}
              {translateCatalog("ui.zoomIn")}
            </Typography>
          )}
        </Stack>
      )}
    </Dialog>
  );
}
