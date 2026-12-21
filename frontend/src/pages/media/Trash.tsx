import { translateUi as localizeReview } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Typography } from "@mui/material";
import { Play, RotateCcw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { fetchTrash, deleteTrashItems, type TrashItem } from "../../api/endpoints";
import { Empty } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { showNotification, confirmAction } from "../../state/notifications";
import { useUi } from "../../state/ui";
import { PreviewToggle } from "./GalleryOutputs";
import { restoreFromTrash, removeFromTrashBatch, useMediaViewer } from "./media";

const COP_TUR: Record<string, string> = { is: "zincir", ses: "ses", referans: "referans görsel" };
function copZaman(sn: number) {
  const d = (Date.now() / 1000 - sn) / 60;
  return d < 1
    ? "az önce"
    : d < 60
      ? `${Math.round(d)} dk önce`
      : d < 1440
        ? `${Math.round(d / 60)} sa önce`
        : `${Math.round(d / 1440)} gün önce`;
}

// cop.js: tik secer (Shift aralik), cift tik buyuk bakis; geri yukleme ve onayli kalici silme
export function Trash() {
  const { t: translateUi } = useTranslation();
  const [list, setList] = useState<TrashItem[] | null>(null);
  const [selection, setSelection] = useState<Set<string>>(new Set());
  const capa = useRef<string | null>(null);
  const open = useMediaViewer((s) => s.ac);
  const acik = useUi((s) => s.showMediaPreviews);
  const load = useCallback(async () => {
    try {
      const l = await fetchTrash();
      setList(l);
      setSelection((s) => new Set([...s].filter((i) => l.some((c) => c.id === i))));
    } catch (e) {
      showNotification((e as Error).message, true);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  const buyuk = (i: number) =>
    list &&
    open(
      list.map((c) => ({
        url: `/cop/dosya/${c.id}`,
        ad: c.ad,
        video: c.video,
      })),
      i,
    );
  const geri = async (idler: string[], hepsi = false) => {
    await restoreFromTrash(idler, hepsi);
    setSelection(new Set());
    load();
  };
  const kalici = async (idler: string[], hepsi = false) => {
    const n = hepsi ? list!.length : idler.length;
    const referansVar = list?.some(c => c.tur === "referans" && (hepsi || idler.includes(c.id)));
    if (
      !n ||
      !(await confirmAction(
        referansVar
          ? `Çöpteki ${n} öğe kalıcı olarak kaldırılsın mı? Referansların kütüphane dosyaları korunur. Geri alınamaz.`
          : hepsi
          ? `Çöpteki ${n} öğenin hepsi PC'den kalıcı silinsin mi? Geri alınamaz.`
          : `Seçilen ${n} öğe PC'den kalıcı silinsin mi? Geri alınamaz.`,
        hepsi ? localizeReview("reviewedUi.a321b3b5dc2d") : localizeReview("reviewedUi.a6269a544411"),
        true,
      ))
    )
      return;
    try {
      const r = await deleteTrashItems(idler, hepsi);
      removeFromTrashBatch(hepsi ? "hepsi" : idler);
      showNotification(
        r.hatalar.length
          ? `${r.tamam} silindi; ${r.hatalar.length} silinemedi: ${r.hatalar[0]}`
          : `${r.tamam} öğe kalıcı silindi.`,
        !!r.hatalar.length,
      );
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setSelection(new Set());
    load();
  };
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (
        /INPUT|TEXTAREA/.test((e.target as HTMLElement).tagName) ||
        useMediaViewer.getState().i >= 0 ||
        !list
      )
        return;
      const t = e.key,
        ctrl = e.ctrlKey || e.metaKey;
      if (ctrl && (t === "a" || t === "A"))
        setSelection(new Set(list.map((c) => c.id)));
      else if (ctrl || e.altKey || !selection.size) return;
      else if (t === "Escape") setSelection(new Set());
      else if (t === "r" || t === "R") geri([...selection]);
      else if (t === "Delete") kalici([...selection]);
      else return;
      e.preventDefault();
    };
    addEventListener("keydown", k);
    return () => removeEventListener("keydown", k);
  });

  if (!list) return <Typography variant="body2">{translateUi("loading")}</Typography>;
  return (
    <Box>
      <Stack
        direction="row"
        alignItems="center"
        gap={1}
        flexWrap="wrap"
        sx={{ mb: 3 }}
      >
        <Typography variant="body2" sx={{ flex: 1 }}>
          {list.length
            ? `Çöpte ${list.length} öğe. Dokun: seç · çift dokun: büyük bak.`
            : ""}
        </Typography>
        <PreviewToggle />
        <Button size="small" variant="ghost" onClick={load}>
          Yenile
        </Button>
        {!!list.length && (
          <Button size="small" variant="ghost" onClick={() => geri([], true)}>
            {translateUi("ui.restoreAll")}
          </Button>
        )}
        {!!list.length && (
          <Button
            size="small"
            variant="ghost"
            color="error"
            onClick={() => kalici([], true)}
          >
            {translateUi("ui.emptyTrash")}
          </Button>
        )}
      </Stack>
      {selection.size > 0 && (
        <Stack
          direction="row"
          alignItems="center"
          gap={1}
          flexWrap="wrap"
          sx={{
            mb: 2,
            p: 1.5,
            pl: 3,
            borderRadius: "8px",
            bgcolor: "surface.s3",
            position: "sticky",
            top: 0,
            zIndex: 2,
          }}
        >
          <Typography sx={{ flex: 1, fontWeight: 600, fontSize: 13 }}>
            {selection.size} {catalogText("additional.d43b948d8b58")}
          </Typography>
          <Button
            size="small"
            variant="ghost"
            onClick={() => setSelection(new Set(list.map((c) => c.id)))}
          >
            {translateUi("gallery.all")}
          </Button>
          <Button
            size="small"
            variant="ghost"
            onClick={() => setSelection(new Set())}
          >
            {translateUi("ui.drop")}
          </Button>
          <Button
            size="small"
            variant="ghost"
            onClick={() => buyuk(list.findIndex((c) => selection.has(c.id)))}
          >
            {translateUi("ui.viewFullSize")}
          </Button>
          <Button
            size="small"
            variant="subtle"
            startIcon={<RotateCcw size={14} />}
            onClick={() => geri([...selection])}
          >
            {translateUi("ui.restore")}
          </Button>
          <Button
            size="small"
            variant="subtle"
            color="error"
            startIcon={<Trash2 size={14} />}
            onClick={() => kalici([...selection])}
          >
            {translateUi("ui.deletePermanently")}
          </Button>
        </Stack>
      )}
      {!list.length ? (
        <Empty
          ikon={<Trash2 size={28} />}
          baslik={catalogText("additional.28f55e3c3a9b")}
          metin={catalogText("additional.77eff3f74449")}
        />
      ) : (
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: {
              xs: "repeat(3, 1fr)",
              sm: "repeat(auto-fill, minmax(140px, 1fr))",
            },
            gap: { xs: 1, md: 1.5 },
          }}
        >
          {list.map((c, i) => {
            const s = selection.has(c.id);
            return (
              <Box
                key={c.id}
                component="button"
                aria-pressed={s}
                title={`${c.ad} · ${copZaman(c.zaman)}`}
                onDoubleClick={() => buyuk(i)}
                onClick={(e) => {
                  const n = new Set(selection),
                    last = capa.current
                      ? list.findIndex((x) => x.id === capa.current)
                      : -1;
                  if (e.shiftKey && n.size && last >= 0)
                    for (const x of list.slice(
                      Math.min(last, i),
                      Math.max(last, i) + 1,
                    ))
                      n.add(x.id);
                  else {
                    if (!n.delete(c.id)) n.add(c.id);
                    capa.current = c.id;
                  }
                  setSelection(n);
                }}
                sx={{
                  all: "unset",
                  cursor: "pointer",
                  position: "relative",
                  aspectRatio: "3/4",
                  borderRadius: "6px",
                  overflow: "hidden",
                  bgcolor: "surface.s3",
                  outline: s ? 2 : 0,
                  outlineStyle: "solid",
                  outlineColor: "primary.main",
                  outlineOffset: -2,
                  "&:focus-visible": {
                    outline: 2,
                    outlineStyle: "solid",
                    outlineColor: "primary.main",
                  },
                }}
              >
                <Box
                  component="img"
                  src={`/cop/kapak/${c.id}`}
                  loading="lazy"
                  decoding="async"
                  alt=""
                  sx={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    display: "block",
                    opacity: s ? 1 : 0.8,
                    filter: acik ? undefined : "blur(18px) saturate(.6)",
                    transform: acik ? undefined : "scale(1.15)",
                  }}
                />
                {c.video && (
                  <Box
                    sx={{
                      position: "absolute",
                      top: 6,
                      left: 6,
                      display: "flex",
                      p: 0.5,
                      borderRadius: 9,
                      bgcolor: "var(--legacy-rgb-rgba-0-0-0-p55)",
                      color: "var(--legacy-hex-fff)",
                    }}
                  >
                    <Play size={11} fill="currentColor" />
                  </Box>
                )}
                {c.tur && COP_TUR[c.tur] && (
                  <Typography
                    variant="caption"
                    sx={{
                      position: "absolute",
                      top: 6,
                      right: 6,
                      px: 0.75,
                      bgcolor: "var(--legacy-rgb-rgba-0-0-0-p65)",
                      color: "var(--legacy-hex-fff)",
                      borderRadius: "4px",
                    }}
                  >
                    {COP_TUR[c.tur]}
                  </Typography>
                )}
                <Typography
                  noWrap
                  sx={{
                    position: "absolute",
                    left: 0,
                    right: 0,
                    bottom: 0,
                    px: 1,
                    py: 0.5,
                    fontSize: 10.5,
                    color: "var(--legacy-hex-fff)",
                    background: "linear-gradient(transparent, var(--legacy-rgb-rgba-0-0-0-p75))",
                  }}
                >
                  {copZaman(c.zaman)}
                </Typography>
              </Box>
            );
          })}
        </Box>
      )}
    </Box>
  );
}
