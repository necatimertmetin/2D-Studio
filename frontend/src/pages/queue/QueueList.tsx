import { translateUi as localizeReview } from "../../utils/translate";
import { getLocale } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { translateUi as translateCatalog } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Box,
  Button,
  Checkbox,
  Chip,
  IconButton,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  ArrowDownToLine,
  ArrowUpToLine,
  ChevronDown,
  Clock3,
  Film,
  GripVertical,
  Image as ImageIcon,
  Pencil,
  Music2,
  Scan,
  Trash2,
} from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { RecoveryChoice } from "./RecoveryChoice";
import { createPortal } from "react-dom";
import { editQueuedJob } from "../create/loadIntoForm";
import { removeQueuedJob, removeQueuedJobs, moveQueuedJobs } from "../../api/endpoints";
import type { QueueItem } from "../../api/types";
import { Dot, Cover, Label, Panel } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { useSecondTicker } from "../../lib/hooks";
import { IMAGE_MODEL_NAMES, MODEL_NAMES, ASPECT_RATIOS } from "../../lib/constants";
import { getQueueTitle, getQueueDifferences, getQueueTotals } from "../../lib/queue";
import { formatDuration } from "../../lib/time";
import { showNotification, runWithNotification, confirmAction } from "../../state/notifications";
import { getRemainingSeconds, useStudioStatus, refreshStatus } from "../../state/status";

function Parametre({ children, icon }: { children: React.ReactNode; icon?: React.ReactNode }) {
  return <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: .6, px: .8, py: .25, border: 1, borderColor: "divider", bgcolor: "surface.s2", borderRadius: "2px", fontSize: 11, color: "text.secondary", fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" }}>{icon}{children}</Box>;
}
function OranRozet({ oran: ratio }: { oran?: string | null }) {
  useTranslation();
  if (!ratio) return null;
  const o = ASPECT_RATIOS.find(r => r[0] === ratio);
  const w = o ? 14 * o[1] / Math.max(o[1], o[2]) : 12;
  const h = o ? 14 * o[2] / Math.max(o[1], o[2]) : 12;
  return <Parametre icon={<svg width="16" height="16" viewBox="0 0 16 16"><rect x={(16-w)/2} y={(16-h)/2} width={w} height={h} fill="none" stroke="currentColor" /></svg>}>{ratio === "kaynak" ? translateCatalog("ui.sameAspectRatio") : ratio}</Parametre>;
}
function CozunurlukRozet({ mp }: { mp?: number | null }) {
  return mp == null ? null : <Parametre icon={<Scan size={12}/>}>{mp.toLocaleString(getLocale())} MP</Parametre>;
}

export function QueueSummary() {
  useTranslation();
  useSecondTicker();
  const { d, an } = useStudioStatus();
  if (!d?.sira.length) return null;
  const running = d.calisiyor ? "zincir" : d.yan?.calisiyor ? "yan" : null;
  const t = getQueueTotals(
    d.sira,
    running ? getRemainingSeconds(d, an, running) : null,
    !!running,
  );
  const yazi =
    !t.sn && t.eksik
      ? "süre ?"
      : `~${formatDuration(t.sn)}${t.eksik ? "+" : ""}${t.onay ? " + onay" : ""}`;
  return (
    <Typography
      variant="mono"
      color="text.secondary"
      title={translateCatalog("ui.remainingTimeForTheCurrentJobPlusThe")}
    >
      {d.sira.length} {catalogText("additional.e6c9f58f9f66")} {yazi}
    </Typography>
  );
}

// sira-yeni.js siraAyrintiHtml: ozet ciplari, LoRA'lar, prompt
function Ayrinti({ x }: { x: QueueItem }) {
  useTranslation();
  const a = x.batch || x.ayar?.tur === x.tur ? x.ayar : null;
  const otoLoras = x.oto_loralar ?? (x.oto_lora ? [x.oto_lora] : []);
  const cip: string[] = [];
  let text = x.prompt || "";
  if (a?.tur === "duzenle") {
    cip.push(
      a.boyut ? "Metinden görsel" : "Görsel düzenleme",
      IMAGE_MODEL_NAMES[a.model ?? ""] ?? a.model ?? "",
    );
    if (a.guc != null) cip.push(`güç ${a.guc}`);
    text = [a.tr && a.tr !== a.en ? a.tr : "", a.en]
      .filter(Boolean)
      .join("\n\n→ ");
  } else if (a?.tur === "zincir") {
    cip.push(
      MODEL_NAMES[a.model ?? ""] ?? a.model ?? "",
      `${a.parcalar?.length ?? 0} parça · ${(a.sureler ?? []).reduce((s, n) => s + n, 0)} sn`,
      `${a.mp} MP`,
    );
  }
  return (
    <Box sx={{ px: 1.5, pt: 1.5, pb: 2, borderTop: 1, borderColor: "divider" }}>
      <Stack direction="row" gap={1} flexWrap="wrap" sx={{ mb: 1.5 }}>
        {cip.filter(Boolean).map((c) => (
          <Chip
            key={c}
            size="small"
            label={c}
            variant="outlined"
            sx={{ height: 22 }}
          />
        ))}
        <OranRozet oran={x.oran} />
        <CozunurlukRozet mp={x.ayar?.mp} />
      </Stack>
      {(a || otoLoras.length > 0) && (
        <Stack direction="row" gap={1} flexWrap="wrap" sx={{ mb: 1.5 }}>
          {(a?.loralar ?? []).map((l) => (
            <Chip
              key={l.ad}
              size="small"
              label={`${l.ad} ${(+l.guc).toFixed(1)}`}
              sx={{ height: 22, bgcolor: "accentSofter" }}
            />
          ))}
          {otoLoras.map((l) => (
            <Chip
              key={l.ad}
              size="small"
              label={`${l.ad} ${l.guc} · otomatik`}
              sx={{ height: 22, color: "text.secondary" }}
            />
          ))}
          {!a?.loralar?.length && !otoLoras.length && (
            <Typography variant="caption">Ek LoRA yok</Typography>
          )}
        </Stack>
      )}
      {text && (
        <Typography
          sx={{
            fontSize: 13,
            lineHeight: 1.55,
            color: "text.secondary",
            whiteSpace: "pre-wrap",
            maxHeight: 220,
            overflow: "auto",
          }}
        >
          {text}
        </Typography>
      )}
      {!x.batch && (x.gorsel_is || x.is_) && (
        <Button
          size="small"
          variant="outlined"
          onClick={() => editQueuedJob(x)}
          startIcon={<Pencil size={13} />}
          sx={{ mt: 1.5 }}
          title={
            x.gorsel_is
              ? translateCatalog("ui.removeFromQueueAndReopenInCreate")
              : translateCatalog("ui.theQueueWaitsWhileYouEditThisJob")
          }
        >
          {x.gorsel_is ? "Yeni'ye al" : localizeReview("reviewedUi.9ef586b094b5")}
        </Button>
      )}
    </Box>
  );
}

export function QueueList() {
  useTranslation();
  const list = useStudioStatus((s) => s.d?.sira) ?? [];
  const cpu = useStudioStatus((s) => s.d?.cpu_is);
  const farklar = useMemo(() => getQueueDifferences(list), [list]);
  const [selection, setSelection] = useState<Set<number> | null>(null);
  const [open, setOpen] = useState<Set<number>>(new Set());
  type Surukleme = {
    kaynak: number;
    hedef: number;
    pointer: number;
    basX: number;
    basY: number;
    x: number;
    y: number;
    aktif: boolean;
    sonra: boolean;
    yatay: boolean;
  };
  const [surukle, setSurukle] = useState<Surukleme | null>(null);
  const dragRef = useRef<Surukleme | null>(null);
  const izgara = useRef<HTMLDivElement>(null);
  const tasiniyor = useRef(false);
  const [timeout, setWait] = useState(false);
  const lastSelected = useRef<number | null>(null);
  const ids = new Set(list.map((x) => x.id));
  const selected = selection ? new Set([...selection].filter((i) => ids.has(i))) : null;

  const refresh = () => refreshStatus();
  // Hedef, mevcut kuyruktaki ekleme sınırıdır (0..length).
  const tasi = async (source: number, target: number, sonra: boolean) => {
    if (tasiniyor.current || source === target) return;
    const targetIndex = list.findIndex((x) => x.id === target);
    if (targetIndex < 0 || !list.some((x) => x.id === source)) return;
    const idler = selected?.has(source)
      ? list.filter((x) => selected.has(x.id)).map((x) => x.id)
      : [source];
    if (idler.includes(target)) return;
    const limit = targetIndex + (sonra ? 1 : 0);
    const remaining = list.filter((x) => !idler.includes(x.id));
    const konum = list
      .slice(0, limit)
      .filter((x) => !idler.includes(x.id)).length;
    const next = [
      ...remaining.slice(0, konum).map((x) => x.id),
      ...idler,
      ...remaining.slice(konum).map((x) => x.id),
    ];
    if (next.every((id, i) => id === list[i].id)) return;
    tasiniyor.current = true;
    setWait(true);
    try {
      await runWithNotification(() => moveQueuedJobs(idler, limit));
    } finally {
      try {
        await refresh();
      } finally {
        tasiniyor.current = false;
        setWait(false);
      }
    }
  };
  const choose = (i: number, shift: boolean) => {
    const s = new Set(selected ?? []),
      id = list[i].id,
      ac = !s.has(id);
    const [a, b] =
      shift && lastSelected.current !== null
        ? [Math.min(i, lastSelected.current), Math.max(i, lastSelected.current)]
        : [i, i];
    for (let k = a; k <= b; k++)
      ac ? s.add(list[k].id) : s.delete(list[k].id);
    lastSelected.current = i;
    setSelection(s);
  };
  // Mouse, touch ve pen için tek mekanizma. Ref, pointer event'lerinde
  // React render zamanlamasından bağımsız güncel sürükleme bilgisini tutar.
  const dokun = (id: number) => (e: React.PointerEvent<HTMLElement>) => {
    if (!e.isPrimary || e.button !== 0 || tasiniyor.current || dragRef.current)
      return;
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current = {
      kaynak: id,
      hedef: id,
      pointer: e.pointerId,
      basX: e.clientX,
      basY: e.clientY,
      x: e.clientX,
      y: e.clientY,
      aktif: false,
      sonra: false,
      yatay: false,
    };
  };
  const dokunHareket = (e: React.PointerEvent) => {
    const d = dragRef.current;
    if (!d || d.pointer !== e.pointerId) return;
    const x = e.clientX,
      y = e.clientY;
    if (!d.aktif && Math.hypot(x - d.basX, y - d.basY) < 5) return;
    const grid = izgara.current;
    const alan = grid?.getBoundingClientRect();
    const yatay =
      !!grid &&
      getComputedStyle(grid).gridTemplateColumns.split(" ").length > 1;
    let target = d.kaynak,
      sonra = false,
      uzaklik = Infinity;
    if (
      grid &&
      alan &&
      x >= alan.left &&
      x <= alan.right &&
      y >= alan.top &&
      y <= alan.bottom
    ) {
      for (const kart of grid.querySelectorAll<HTMLElement>("[data-sira-id]")) {
        const r = kart.getBoundingClientRect();
        const mesafe = Math.hypot(
          Math.max(r.left - x, x - r.right, 0),
          Math.max(r.top - y, y - r.bottom, 0),
        );
        if (mesafe >= uzaklik) continue;
        uzaklik = mesafe;
        target = Number(kart.dataset.siraId);
        sonra = yatay ? x > r.left + r.width / 2 : y > r.top + r.height / 2;
      }
    }
    dragRef.current = { ...d, x, y, aktif: true, hedef: target, sonra, yatay };
    setSurukle(dragRef.current);
  };
  const bitir = (e: React.PointerEvent, iptal = false) => {
    const d = dragRef.current;
    if (!d || d.pointer !== e.pointerId) return;
    dragRef.current = null;
    setSurukle(null);
    if (!iptal && d.aktif) void tasi(d.kaynak, d.hedef, d.sonra);
  };
  const tasinan = surukle && list.find((x) => x.id === surukle.kaynak);

  if (!list.length && !cpu)
    return (
      <>
        <Label>{translateCatalog("ui.queued")}</Label>
        <Panel sx={{ p: 3 }}>
          <Typography variant="body2">
            {translateCatalog("ui.theQueueIsEmptyJobsAddedFromCreate")}
          </Typography>
        </Panel>
      </>
    );

  return (
    <>
      <Label
        action={
          <Stack direction="row" alignItems="center" gap={1.5}>
            {list.length > 1 && (
              <Button
                size="small"
                variant={selection ? "subtle" : "ghost"}
                onClick={() => {
                  setSelection(selection ? null : new Set());
                  lastSelected.current = null;
                }}
              >
                {selection ? "Bitti" : translateCatalog("ui.select")}
              </Button>
            )}
            {list.length > 1 && !selection && (
              <Button
                size="small"
                variant="ghost"
                color="error"
                onClick={async () => {
                  if (
                    !(await confirmAction(
                      `Sırada bekleyen ${list.length} işin hepsi çıkarılsın mı? Çalışan iş devam eder.`,
                      catalogText("additional.e5c01086d35e"),
                      true,
                    ))
                  )
                    return;
                  const s = await Promise.allSettled(
                    list.map((x) => removeQueuedJob(x.id)),
                  );
                  showNotification(
                    catalogText("additional.t7fb95fede529", { v0: (s.filter((r) => r.status === "fulfilled").length) }),
                  );
                  refresh();
                }}
              >
                {translateCatalog("ui.removeAll")}
              </Button>
            )}
          </Stack>
        }
      >
        {translateCatalog("ui.queued")}
      </Label>

      {selected && (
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
            {selected.size ? `${selected.size} seçili` : localizeReview("reviewedUi.ce49c88e4758")}
          </Typography>
          <Button
            size="small"
            variant="ghost"
            onClick={() =>
              setSelection(
                selected.size === list.length
                  ? new Set()
                  : new Set(list.map((x) => x.id)),
              )
            }
          >
            {selected.size === list.length ? translateCatalog("ui.none") : translateCatalog("gallery.all")}
          </Button>
          <Tooltip title={translateCatalog("ui.moveToTop")}>
            <span>
              <IconButton
                size="small"
                disabled={!selected.size}
                onClick={async () => {
                  await runWithNotification(() =>
                    moveQueuedJobs(
                      list.filter((x) => selected.has(x.id)).map((x) => x.id),
                      0,
                    ),
                  );
                  refresh();
                }}
              >
                <ArrowUpToLine size={16} />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title="En alta">
            <span>
              <IconButton
                size="small"
                disabled={!selected.size}
                onClick={async () => {
                  await runWithNotification(() =>
                    moveQueuedJobs(
                      list.filter((x) => selected.has(x.id)).map((x) => x.id),
                      list.length,
                    ),
                  );
                  refresh();
                }}
              >
                <ArrowDownToLine size={16} />
              </IconButton>
            </span>
          </Tooltip>
          <Button
            size="small"
            variant="subtle"
            color="error"
            startIcon={<Trash2 size={14} />}
            disabled={!selected.size}
            onClick={async () => {
              const idler = list
                .filter((x) => selected.has(x.id))
                .map((x) => x.id);
              if (
                !(await confirmAction(
                  `Seçili ${idler.length} iş sıradan çıkarılsın mı?`,
                  translateCatalog("ui.remove2"),
                  true,
                ))
              )
                return;
              try {
                const r = await removeQueuedJobs(idler);
                showNotification(catalogText("additional.t7fb95fede529", { v0: (r.adet) }));
                setSelection(new Set());
              } catch (e) {
                showNotification((e as Error).message, true);
              }
              refresh();
            }}
          >
            {translateCatalog("ui.remove2")}
          </Button>
        </Stack>
      )}

      <Box
        onPointerMove={dokunHareket}
        onPointerUp={(e) => bitir(e)}
        onPointerCancel={(e) => bitir(e, true)}
        onLostPointerCapture={(e) => bitir(e, true)}
      >
        {cpu && (
          <Stack
            direction="row"
            alignItems="center"
            gap={2.5}
            sx={{ px: 2, py: 2 }}
          >
            <Dot ton="is" nabiz />
            {cpu.kapak && <Cover src={cpu.kapak} sx={{ width: 40 }} />}
            <Typography
              noWrap
              sx={{ flex: 1, fontWeight: 500 }}
              title={cpu.baslik}
            >
              {translateCatalog("ui.onCpu")}{' '}{cpu.baslik}
            </Typography>
            {cpu.parca && (
              <Typography variant="mono" color="text.secondary">
                {cpu.parca[0]}/{cpu.parca[1]}
              </Typography>
            )}
          </Stack>
        )}
        <Box
          ref={izgara}
          sx={{
            display: "grid",
            gap: "8px",
            gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 340px), 1fr))",
            alignItems: "start",
          }}
        >
          {list.map((x, i) => {
            const secildi = !!selected?.has(x.id);
            const target =
              surukle?.hedef === x.id &&
              surukle.kaynak !== x.id &&
              !(selected?.has(surukle.kaynak) && secildi);
            const soluk =
              surukle &&
              (surukle.kaynak === x.id ||
                (selected?.has(surukle.kaynak) && secildi));
            const tahmin = x.tahmin;
            const kind =
              x.ayar?.tur === "zincir" || x.batch_kind === "i2v" || x.batch_kind === "flf"
                ? "Video"
                : x.gorsel_is || x.batch_kind === "t2i" || x.batch_kind === "i2i"
                  ? translateCatalog("output.image")
                  : null;
            const openIs = !selected && open.has(x.id);
            const title = getQueueTitle(x, farklar);
            const kartBasligi = kind
              ? title.replace(
                  /^(görsel çiz|görsel düzenle|zincir)\s*·\s*/iu,
                  "",
                ) || title
              : title;
            const music = /music|muzik|audio|ses|ace/i.test(`${x.tur} ${x.batch_kind ?? ""} ${x.ayar?.model ?? ""}`);
            const TurIkonu = music ? Music2 : kind === "Video" ? Film : ImageIcon;
            const a = x.ayar;
            const fark = farklar.get(x.id);
            const ozet = (x.draft_title || fark?.ozet || kartBasligi).replace(/^…/, "").replace(/^Photo of [^.]+\.\s*/i, "");
            const kisa = ozet.length > 20 ? ozet.slice(0, 20).trimEnd() + "…" : ozet;
            const grup = fark?.grup?.replace("Prompt #", "Grup ");
            const hasEnd = a?.bitis_var || a?.h3_gorseller?.some(g => g.rol === "son");
            const mod = x.batch_kind?.toUpperCase() ?? (a?.tur === "duzenle" ? (a.boyut ? "T2I" : "I2I") : a?.tur === "zincir" ? (hasEnd ? "FLF" : x.kapak ? "I2V" : "Video") : music ? "T2A" : kind);
            const model = a?.tur === "duzenle" ? IMAGE_MODEL_NAMES[a.model ?? ""] ?? a.model : a?.tur === "zincir" ? MODEL_NAMES[a.model ?? ""] ?? a.model : a?.model;
            const duration = a?.tur === "zincir" ? (a.sureler ?? []).reduce((sum, n) => sum+n, 0) : 0;
            const loras = [...(a?.loralar ?? []), ...(x.oto_loralar ?? (x.oto_lora ? [x.oto_lora] : []))].map(l => `${l.ad.replace(/\.safetensors$/i, "")} ${l.guc}`).join(" · ");
            const kartTik = (e: React.MouseEvent) => {
              if (selected) return choose(i, e.shiftKey);
              setOpen((previous) => {
                const next = new Set(previous);
                next.has(x.id) ? next.delete(x.id) : next.add(x.id);
                return next;
              });
            };
            return (
              <Box
                key={x.id}
                data-sira-id={x.id}
                sx={{
                  position: "relative",
                  minWidth: 0,
                  borderRadius: "6px",
                  border: 1,
                  borderColor: secildi || target ? "primary.main" : "divider",
                  bgcolor: secildi ? "accentSofter" : "surface.s1",
                  backgroundImage: "linear-gradient(115deg, rgba(153,0,0,.07), transparent 55%)",
                  opacity: soluk ? 0.45 : 1,
                  transition:
                    "border-color 120ms, opacity 120ms, background-color 120ms",
                  "&:hover, &:focus-within": {
                    bgcolor: secildi ? "accentSofter" : "surface.s2",
                    "& .sira-cikar": { color: "text.secondary" },
                  },
                  ...(target && {
                    "&::before": {
                      content: '""',
                      position: "absolute",
                      zIndex: 1,
                      bgcolor: "primary.main",
                      borderRadius: 2,
                      pointerEvents: "none",
                      ...(surukle.yatay
                        ? {
                            top: 3,
                            bottom: 3,
                            width: 3,
                            [surukle.sonra ? "right" : "left"]: -7,
                          }
                        : {
                            left: 3,
                            right: 3,
                            height: 3,
                            [surukle.sonra ? "bottom" : "top"]: -7,
                          }),
                    },
                  }),
                }}
              >
                <Stack direction="row" alignItems="center" gap={1} sx={{ p: .75, pr: 0, minHeight: 84, position: "relative", ...(selected ? {} : { pr: "50px" }) }}>
                  <Stack alignItems="center" gap={0} sx={{ width: 28, flexShrink: 0, alignSelf: "stretch", justifyContent: "center" }}>
                    <IconButton
                      size="small"
                      aria-label={translateCatalog("ui.changeOrder")}
                      title={translateCatalog("ui.dragOrUseTheArrowKeys")}
                      disabled={timeout || list.length < 2}
                      onPointerDown={dokun(x.id)}
                      onKeyDown={(e) => {
                        if (
                          ![
                            "ArrowLeft",
                            "ArrowRight",
                            "ArrowUp",
                            "ArrowDown",
                          ].includes(e.key)
                        )
                          return;
                        e.preventDefault();
                        const sonra =
                          e.key === "ArrowRight" || e.key === "ArrowDown";
                        const hedef = list[i + (sonra ? 1 : -1)];
                        if (hedef) void tasi(x.id, hedef.id, sonra);
                      }}
                      sx={{
                        cursor: surukle ? "grabbing" : "grab",
                        touchAction: "none",
                        userSelect: "none",
                        p: .5,
                        color: "text.secondary",
                      }}
                    >
                      <GripVertical size={17} />
                    </IconButton>
                    <Typography variant="mono" sx={{ fontSize: 12, fontWeight: 650, textAlign: "center", color: "text.secondary" }}>{String(i + 1).padStart(2, "0")}</Typography>
                  </Stack>
                  <Box sx={{ width: 46, height: 62, flexShrink: 0, display: "grid", placeItems: "center", bgcolor: "surface.s2", border: 1, borderColor: "divider", borderRadius: "3px", overflow: "hidden" }}>
                    {x.kapak ? <Cover src={x.kapak} oran={3/4} sx={{ width: 46, borderRadius: 0 }} /> : <Box sx={{ display: "grid", placeItems: "center", width: 36, height: 50, border: 1, borderColor: "divider", color: "text.secondary", borderRadius: "2px", outline: "1px solid", outlineColor: "divider", outlineOffset: 2, position: "relative", "&::before, &::after": { content: '"◆"', position: "absolute", fontSize: 8, color: "text.secondary", left: "50%", transform: "translateX(-50%)" }, "&::before": { top: 1 }, "&::after": { bottom: 1 } }}><TurIkonu size={21} /></Box>}
                  </Box>
                  <Box sx={{ flex: 1, minWidth: 0, cursor: "pointer" }} onClick={kartTik}>
                    <Stack direction="row" gap={1} alignItems="center">
                      <Typography variant="caption" sx={{ color: "primary.main", fontWeight: 650 }}>{mod}</Typography>
                      <Typography variant="caption" noWrap>{model}</Typography>
                    </Stack>
                    <Typography noWrap title={x.prompt || x.baslik} sx={{ fontSize: 13, fontWeight: 650, my: 0 }}>{kisa}</Typography>
                    <Typography variant="caption" component="div" noWrap title={[a?.mp != null ? `${a.mp} MP` : "", x.oran, duration > 0 ? `${duration} sn` : "", a?.guc != null ? `Güç ${a.guc}` : "", x.tut ? catalogText("additional.c7195d3af004") : ""].filter(Boolean).join(" · ")}>
                      {[a?.mp != null ? `${a.mp} MP` : "", x.oran, duration > 0 ? `${duration} sn` : "", a?.guc != null ? `Güç ${a.guc}` : "", x.tut ? catalogText("additional.c7195d3af004") : ""].filter(Boolean).join(" · ")}
                    </Typography>
                    {grup && <Typography variant="caption" component="div" noWrap sx={{ color: "primary.main", fontWeight: 600 }}>{grup}{' '}{translateCatalog("ui.samePrompt")}</Typography>}
                    {loras && <Typography variant="caption" component="div" noWrap title={loras} sx={{ color: "text.secondary" }}>{loras}</Typography>}
                  </Box>
                  <Stack alignItems="flex-end" justifyContent="space-between" gap={.25} sx={{ flexShrink: 0, alignSelf: "stretch", py: .5 }}>
                    {(tahmin?.sn != null || tahmin?.onay) && <Stack direction="row" alignItems="center" gap={.5} title={translateCatalog("ui.estimatedTime")}>
                      <Clock3 size={12}/><Typography variant="mono" sx={{ fontSize: 11 }}>{tahmin.sn != null ? `~${formatDuration(tahmin.sn)}` : "?"}{tahmin.onay ? " + onay" : ""}</Typography>
                    </Stack>}
                    <Stack direction="row" alignItems="center" gap={0}>
                    {selected ? (
                      <Checkbox
                        size="small"
                        checked={secildi}
                        sx={{ p: 0.5 }}
                        onClick={(e) => choose(i, e.shiftKey)}
                        slotProps={{
                          input: { "aria-label": `${i + 1}. işi seç` },
                        }}
                      />
                    ) : (
                      <>
                        <Tooltip title={translateCatalog("ui.removeFromQueue")}>
                          <IconButton
                            className="sira-cikar"
                            size="small"
                            aria-label={translateCatalog("ui.removeFromQueue")}
                            sx={{
                              color: "text.disabled",
                              "&:hover": { color: "error.main !important" },
                            }}
                            onClick={async () => {
                              if (
                                !(await confirmAction(
                                  `"${title}" sıradan çıkarılsın mı?`,
                                  translateCatalog("ui.remove2"),
                                  true,
                                ))
                              )
                                return;
                              await runWithNotification(() => removeQueuedJob(x.id));
                              refresh();
                            }}
                          >
                            <Trash2 size={15} />
                          </IconButton>
                        </Tooltip>
                      </>
                    )}
                    </Stack>
                  </Stack>
                  {!selected && <Tooltip title={openIs ? translateCatalog("ui.closeDetails") : translateCatalog("ui.jobDetails")}>
                    <IconButton
                      aria-label={translateCatalog("ui.jobDetails")}
                      aria-expanded={!!openIs}
                      onClick={kartTik}
                      sx={{ position: "absolute", top: 0, bottom: 0, right: 0, height: "100%", width: 42, p: 0, borderLeft: 1, borderColor: "divider", borderRadius: "0 5px 5px 0", color: openIs ? "primary.main" : "text.secondary", bgcolor: openIs ? "accentSofter" : "transparent", "&:hover": { bgcolor: "surface.s3", color: "primary.main" } }}
                    >
                      <ChevronDown size={20} style={{ transform: openIs ? "rotate(180deg)" : undefined }} />
                    </IconButton>
                  </Tooltip>}
                </Stack>
                {x.recovery && <RecoveryChoice id={x.id} reason={x.recovery.reason} yenile={refresh} />}
                {openIs && <Ayrinti x={x} />}
              </Box>
            );
          })}
        </Box>
      </Box>
      {surukle &&
        tasinan &&
        createPortal(
          <Box
            aria-hidden
            sx={{
              position: "fixed",
              left: 0,
              top: 0,
              zIndex: (t) => t.zIndex.tooltip,
              pointerEvents: "none",
              width: 240,
              p: 1.25,
              borderRadius: "10px",
              border: 1,
              borderColor: "primary.main",
              bgcolor: "surface.s3",
              boxShadow: 8,
              transform: `translate3d(${Math.min(surukle.x + 14, window.innerWidth - 250)}px, ${Math.max(8, surukle.y - 62)}px, 0)`,
            }}
          >
            <Stack direction="row" alignItems="center" gap={1}>
              {tasinan.kapak && (
                <Cover src={tasinan.kapak} sx={{ width: 34 }} />
              )}
              <Box sx={{ minWidth: 0 }}>
                <Typography noWrap variant="body2" sx={{ fontWeight: 650 }}>
                  {getQueueTitle(tasinan, farklar)}
                </Typography>
                {!!selected && selected.has(tasinan.id) && selected.size > 1 && (
                  <Typography variant="caption">
                    {selected.size} {catalogText("additional.c71a8ff11dc6")}
                  </Typography>
                )}
              </Box>
            </Stack>
          </Box>,
          document.body,
        )}
      <Typography variant="caption" component="div" sx={{ mt: 1.5 }}>
        {translateCatalog("ui.dragToReorder")}{" · "}{translateCatalog("ui.onDesktopUseShiftToSelectARange")}
      </Typography>
    </>
  );
}
