import { translateUi as localizeExisting } from "../../../utils/translate";
import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { TheaterMask } from "./TheaterMask";
import { Box, Button, Dialog, DialogContent, DialogTitle, IconButton, LinearProgress, Tooltip, Typography } from "@mui/material";
import { Archive, ArchiveRestore, ArrowLeft, Copy, RefreshCw, Trash2, Check, CircleAlert, Film, Image, ScrollText, X } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { favoriteDraft } from "../api";
import { pollTwoD } from "../store/useTwoDStore";
import { outputUrl, jobFileUrl } from "../../../api/client";
import { showNotification } from "../../../state/notifications";
import { Cover } from "../../../components/ui";
import { useStudioStatus } from "../../../state/status";
import { useTwoDStore } from "../store/useTwoDStore";
import { taskRelicColors } from "../../../theme/colors";
import type { Draft, DraftJobStatus } from "../types";
import { draftDisplay, draftKey, draftType } from "../utils/drafts";
import { DraftCard } from "./messages/MessageParts";

const materials = Object.fromEntries(Object.entries(taskRelicColors).map(([key, value]) =>
  [`--relic-${key}`, value])) as CSSProperties;

type DraftListProps = {
  drafts: Draft[];
  queued: Set<string>;
  names: Map<string, string>;
  onOpen: (draft: Draft) => void;
};

function outputLinks(draft: Draft, path: string) {
  if (draft.model === "h3") {
    const folder = encodeURIComponent(path);
    return { thumb: `/kapak/is/${folder}/${folder}.mp4`, url: jobFileUrl(folder, `${folder}.mp4`) };
  }
  return { thumb: "/kapak" + outputUrl(path), url: outputUrl(path) };
}


/** The closed archive is a real drop target, with the latest archived output as its cover. */
export function ArchiveStack({ drafts, onOpen, onDropDraft }: {
  drafts: Draft[]; onOpen: () => void; onDropDraft: (key: string) => void;
}) {
  const { t: translateUi } = useTranslation();
  const jobs = useTwoDStore(s => s.status?.draft_jobs);
  const [dragging, setDragging] = useState(false);
  const preview = [...drafts].sort((a, b) => (b.archived_at ?? 0) - (a.archived_at ?? 0))
    .find(draft => jobs?.[draftKey(draft)]?.outputs.length);
  const output = preview && jobs?.[draftKey(preview)]?.outputs.at(-1);
  const thumb = preview && output ? outputLinks(preview, output).thumb : undefined;

  return <button type="button" className="cl-archive-stack" style={materials}
    data-empty={drafts.length === 0} data-dragging={dragging}
    aria-label={catalogText("additional.t36d33174c65b", { v0: (drafts.length) })}
    aria-haspopup="dialog" onClick={onOpen}
    onDragOver={event => {
      if (!event.dataTransfer.types.includes("application/x-2d-draft")) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "move";
      setDragging(true);
    }}
    onDragLeave={event => {
      if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setDragging(false);
    }}
    onDrop={event => {
      event.preventDefault();
      setDragging(false);
      const key = event.dataTransfer.getData("application/x-2d-draft");
      if (key) onDropDraft(key);
    }}>
    <span className="cl-archive-sheet cl-archive-back-paper" aria-hidden="true" />
    <span className="cl-archive-sheet cl-archive-leather" aria-hidden="true" />
    <span className="cl-archive-sheet cl-archive-back-cover" aria-hidden="true" />
    <span className="cl-archive-sheet cl-archive-front">
      <span className="cl-archive-ornament" aria-hidden="true">❦</span>
      <span className="cl-archive-photo" aria-hidden="true">
        {thumb ? <Cover src={thumb} sx={{ width: "100%", borderRadius: 0 }} /> :
          <span className="cl-archive-photo-empty">{preview?.model === "h3" ? <Film /> : <ScrollText />}</span>}
      </span>
      <span className="cl-archive-label"><Archive size={13} aria-hidden="true" /><strong>{translateUi("ui.archive")}{' '}{drafts.length}</strong></span>
      <span className="cl-archive-wax" aria-hidden="true"><img src="/images/2d-task-seal.webp" alt="" draggable={false} /></span>
    </span>
  </button>;
}

function RelicProgress({ jobs }: { jobs: DraftJobStatus }) {
  const { t: translateUi } = useTranslation();
  const d = useStudioStatus(s => s.d);
  const connected = useStudioStatus(s => s.baglanti);
  const running = jobs.running;
  const videoClips = connected && running?.kind === "video" && d?.calisiyor &&
    d.klasor === running.folder && d.is_ ? d.is_ : null;
  const imageRunning = connected && running?.kind === "image" && d?.yan?.calisiyor && d.yan.sira_id === running.id;
  const step = (imageRunning || videoClips) && (d?.bekci?.yas ?? 0) < 10 ? d?.bekci?.adim : null;
  const percent = step && step.max > 0 ? Math.round(Math.max(0, Math.min(100, step.v / step.max * 100))) : null;
  const parts = videoClips ? Math.min(videoClips.biten.length, videoClips.adet) : null;
  const completed = jobs.completed;
  const determinate = percent != null || (parts != null && !!videoClips?.adet) || !running;
  const fraction = parts != null && videoClips?.adet ? Math.min(1, (parts + (percent ?? 0) / 100) / videoClips.adet) : percent != null ? percent / 100 : 0;
  return <span className="cl-relic-progress cl-draft-progress">
    <LinearProgress variant={determinate ? "determinate" : "indeterminate"}
      aria-label={translateUi("ui.generationProgress")} value={100 * (completed + fraction) / Math.max(1, jobs.total)} />
    <span>{percent != null ? `%${percent} adım` : parts != null && videoClips ? `${parts}/${videoClips.adet} parça` : `${completed}/${jobs.total}`}</span>
  </span>;
}

function Parchment({ draft, queued, name, onClick }: {
  draft: Draft; queued: boolean; name?: string; onClick: () => void;
}) {
  const jobs = useTwoDStore(s => s.status?.draft_jobs?.[draftKey(draft)]);
  const { title, description } = draftDisplay(draft, name);
  const state = jobs?.running ? "running" : jobs?.waiting ? "queued"
    : jobs && jobs.completed === jobs.total ? "completed"
    : jobs && (jobs.failed || jobs.cancelled || jobs.unknown) ? "failed"
    : queued ? "sent" : "ready";
  const label = state === "running" ? "Çalışıyor" : state === "queued" ? "Sırada"
    : state === "completed" ? "Tamamlandı" : state === "failed" ? jobs?.unknown ? "Durum doğrulanamadı" : jobs?.failed ? "Üretim aksadı" : "İptal edildi"
    : state === "sent" ? "Kuyruğa aktarıldı" : "Taslak hazır";
  const output = jobs?.outputs.at(-1);
  const sealed = state === "queued" || state === "sent";
  return (
    <div className="cl-relic-favorite-wrap">
    <button type="button" className="cl-relic cl-draft-relic" data-state={state}
      data-tone={state === "ready" || state === "sent" ? "done" : state === "running" ? "active" : "waiting"}
      data-has-output={!!output}
      draggable={!jobs?.running && !jobs?.waiting && !jobs?.unknown && state !== "sent"}
      onDragStart={event => {
        event.dataTransfer.setData("application/x-2d-draft", draftKey(draft));
        event.dataTransfer.effectAllowed = "move";
      }}
      onClick={onClick} aria-label={`${title} · ${description} · ${label}`}>
      <span className="cl-draft-pin" aria-hidden="true" />
      <span className="cl-relic-icon">{state === "completed" ? <Check size={27} /> : state === "failed" ? <CircleAlert size={24} /> : draft.model === "h3" ? <Film size={27} /> : <Image size={27} />}</span>
      <span className="cl-relic-body">
        <span className="cl-relic-title" title={title}>{title}</span>
        <span className="cl-relic-subtitle cl-relic-description" title={description}>{description}</span>
        <span className="cl-relic-detail cl-draft-state">{label}</span>
        {jobs && <RelicProgress jobs={jobs} />}
      </span>
      {sealed && !output && <span className="cl-draft-wax" aria-hidden="true"><img className="cl-relic-seal" src="/images/2d-task-seal.webp" alt="" /></span>}
      {output && <span className="cl-result-polaroid"><Cover src={outputLinks(draft, output).thumb} sx={{ width: 53, borderRadius: 0 }} /></span>}
      {state === "running" && <span className="cl-draft-chain-accent" aria-hidden="true"><i/><i/><i/><i/><i/></span>}
    </button>
    <div className="cl-relic-favorite"><FavoriteControl draft={draft} compact /></div>
    </div>
  );
}

function FavoriteControl({ draft, compact = false }: { draft: Draft; compact?: boolean }) {
  const { t: translateUi } = useTranslation();
  const current = useTwoDStore(s => s.archivedDrafts[draft.id] ?? s.drafts[draft.id]);
  const favorite = current?.favorite ?? draft.favorite ?? false;
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const archivedAt = current?.archived_at;
  useEffect(() => {
    if (compact || !archivedAt || favorite) return;
    const timer = window.setInterval(() => setNow(Date.now()), 60000);
    return () => window.clearInterval(timer);
  }, [archivedAt, favorite, compact]);
  const minutes = Math.max(0, Math.ceil((Number(archivedAt) * 1000 + 86400000 - now) / 60000));
  const rate = async () => {
    setBusy(true);
    try {
      await favoriteDraft(draft.id, draft.version, !favorite, favorite);
      await pollTwoD();
    } catch {
      showNotification(catalogText("additional.3a99ff878048"), true);
    } finally { setBusy(false); }
  };
  return <div className="cl-mask-rating" data-compact={compact}>
    <TheaterMask favorite={favorite} busy={busy} onToggle={() => void rate()} />
    {!compact && <Typography variant="caption" color="text.secondary">{favorite ? translateUi("ui.savedCollection") :
      archivedAt ? `Saklama süresi: ${Math.floor(minutes / 60)} sa ${minutes % 60} dk` : "Tragedy"}</Typography>}
  </div>;
}

function DraftOutputs({ draft, expanded = false }: { draft: Draft; expanded?: boolean }) {
  const { t: translateUi } = useTranslation();
  const jobs = useTwoDStore(s => s.status?.draft_jobs?.[draftKey(draft)]);
  if (!jobs?.outputs.length) return null;
  return <Box sx={{ mt: 2 }}>
    <Typography variant="subtitle2" sx={{ mb: 1 }}>{translateUi("ui.outputs")}{' '}{jobs.outputs.length}</Typography>
    <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1 }}>
      {jobs.outputs.map((path, index) => {
        const links = outputLinks(draft, path);
        return <Box key={`${path}:${index}`} component="a" href={links.url} target="_blank" rel="noopener noreferrer"
          aria-label={catalogText("additional.t9f2e7d32b93b", { v0: (index + 1) })}>
          <Cover src={links.thumb} sx={{ width: expanded ? "100%" : 96, ...(expanded ? { borderRadius: 0 } : {}) }} />
        </Box>;
      })}
    </Box>
  </Box>;
}

function RelicList({ drafts, queued, names, onOpen }: DraftListProps) {
  return <div className="cl-draft-relic-list" style={materials}>
    {drafts.map(draft => <Parchment key={draftKey(draft)} draft={draft}
      queued={queued.has(draftKey(draft))} name={names.get(draftKey(draft))} onClick={() => onOpen(draft)} />)}
  </div>;
}

export function DraftRelics(props: DraftListProps) {
  const { t: translateUi } = useTranslation();
  return <aside className="cl-draft-rail" style={materials} aria-label={translateUi("ui.promptDrafts")}>
    <RelicList {...props} drafts={props.drafts.slice(0, 4)} />
  </aside>;
}

function ArchivePaper({ draft, name, onOpen }: { draft: Draft; name?: string; onOpen: () => void }) {
  const jobs = useTwoDStore(s => s.status?.draft_jobs?.[draftKey(draft)]);
  const output = jobs?.outputs.at(-1);
  const [broken, setBroken] = useState(false);
  useEffect(() => setBroken(false), [output]);
  const { title, description } = draftDisplay(draft, name);
  const label = jobs?.running ? "Üretimde" : jobs?.waiting ? "Sırada"
    : jobs?.unknown ? "Doğrulanamadı" : jobs?.failed ? "Üretim aksadı"
    : jobs?.cancelled ? "İptal edildi" : jobs && jobs.completed === jobs.total ? "Tamamlandı" : "Taslak";
  const tone = jobs?.running || jobs?.waiting ? "active" : jobs?.failed || jobs?.cancelled || jobs?.unknown ? "failed" : jobs && jobs.total > 0 && jobs.completed === jobs.total ? "completed" : "ready";
  return <article className="cl-archive-paper" data-tone={tone}>
    <button type="button" className="cl-archive-paper-open" onClick={onOpen}>
      <span className="cl-archive-paper-photo">
        {output && !broken ? <img src={outputLinks(draft, output).thumb} alt="" loading="lazy" onError={() => setBroken(true)} />
          : draft.model === "h3" ? <Film /> : <Image />}
      </span>
      <span className="cl-archive-paper-info">
        <strong title={title}>{title}</strong>
        <span className="cl-relic-description" title={description}>{description}</span>
        <span className="cl-archive-paper-stamp">{label}</span>
        <small>{draftType(draft)} · {draft.aspect} · v{draft.version}{jobs ? ` · ${jobs.completed}/${jobs.total}` : ""}</small>
      </span>
    </button>
    <span className="cl-archive-paper-rating"><FavoriteControl draft={draft} compact /></span>
  </article>;
}

export function DraftDialog({ selected, listing, onClose, onAll, onQueued, revisions, archiveMode = false, archivedSelection = false, onMoveArchive, onDeleteArchive, onRegenerateArchive, ...props }: DraftListProps & {
  onRegenerateArchive?: (draft: Draft) => void;
  onDeleteArchive?: (draft: Draft) => void;
  archiveMode?: boolean; archivedSelection?: boolean; onMoveArchive?: (draft: Draft, archived: boolean) => void;
  revisions: Draft[]; selected: Draft | null; listing: boolean; onClose: () => void; onAll: () => void; onQueued: (draft: Draft) => void;
}) {
  const { t: translateUi } = useTranslation();
  const archiveSurface = archiveMode || archivedSelection;
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(6);
  useEffect(() => {
    const resize = () => setPageSize(window.innerWidth < 600 ? 2 : window.innerWidth < 950 ? 4 : window.innerHeight < 720 ? 6 : 9);
    resize();
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);
  const archiveDrafts = favoritesOnly ? props.drafts.filter(draft => draft.favorite) : props.drafts;
  const pageCount = Math.max(1, Math.ceil(archiveDrafts.length / pageSize));
  const currentPage = Math.min(page, pageCount - 1);
  const gridRef = useRef<HTMLDivElement>(null);
  const closing = useRef(false);
  const open = listing || !!selected;
  useEffect(() => { if (open) closing.current = false; }, [open]);
  const animateStack = (out: boolean) => {
    const origin = document.querySelector(".cl-archive-stack")?.getBoundingClientRect();
    if (!gridRef.current || !origin?.width || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return [];
    const cards = Array.from(gridRef.current.children) as HTMLElement[];
    cards.forEach(card => card.getAnimations().forEach(animation => animation.cancel()));
    const measurements = cards.map(card => ({ card, rect: card.getBoundingClientRect(), angle: getComputedStyle(card).getPropertyValue("--paper-angle").trim() || "0deg" }));
    return measurements.map(({ card, rect, angle }, index) => {
      const stack = { transform: `translate(${origin.left + origin.width / 2 - rect.left - rect.width / 2}px, ${origin.top + origin.height / 2 - rect.top - rect.height / 2}px) scale(.15) rotate(-12deg)`, opacity: 0 };
      const spread = { transform: `rotate(${angle})`, opacity: 1 };
      return card.animate(out ? [spread, stack] : [stack, spread], {
        duration: out ? 340 : 520, delay: Math.min(index, 12) * 35,
        easing: out ? "ease-in" : "cubic-bezier(.18,.8,.3,1)", fill: out ? "forwards" : "backwards",
      });
    });
  };
  const closeArchive = () => {
    if (closing.current) return;
    const animations = archiveMode ? animateStack(true) : [];
    if (!animations.length) { onClose(); return; }
    closing.current = true;
    void Promise.allSettled(animations.map(animation => animation.finished)).then(() => { closing.current = false; onClose(); });
  };
  const latest = selected && props.drafts.find(d => d.id === selected.id);
  const stale = !!selected && latest?.version !== selected.version;
  return <Dialog open={open} onClose={closeArchive} fullWidth maxWidth={archiveMode && !selected ? "lg" : "sm"}
    slotProps={archiveMode ? { transition: { onEntered: () => { animateStack(false); } } } : undefined}
    className={archiveSurface ? "cl-archive-dialog cl-loose-archive" : undefined}>
    <DialogTitle className={archiveSurface && selected ? "cl-archive-detail-title" : undefined} style={archiveSurface ? materials : undefined} sx={{ display: "flex", alignItems: "center", gap: 1 }}>
      {selected && <IconButton aria-label={translateUi("ui.allDrafts")} onClick={onAll}><ArrowLeft size={18} /></IconButton>}
      <Box sx={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{selected ? draftDisplay(selected, props.names.get(draftKey(selected))).title : archiveMode ? "Arşiv · " + props.drafts.length + " kart" : translateUi("ui.promptDrafts")}</Box>
      <IconButton className={archiveSurface ? "cl-archive-close" : undefined} aria-label="Kapat" onClick={closeArchive}><X size={18} /></IconButton>
    </DialogTitle>
    <DialogContent dividers>
      {selected ? <Box className={archiveSurface ? "creative-link cl-draft-detail cl-archive-detail-paper" : "creative-link cl-draft-detail"} style={archiveSurface ? materials : undefined}>
        {stale && latest && <Button size="small" onClick={() => props.onOpen(latest)}>{translateUi("ui.openLatestVersionV")}{latest.version}</Button>}
        {!archivedSelection && <DraftCard key={draftKey(selected)} draft={selected} queued={props.queued.has(draftKey(selected))}
          stale={stale} onQueued={() => onQueued(selected)} onEdit={onClose} />}
        {archivedSelection && <><div className="cl-archive-detail-heading"><span>{draftType(selected)} · {selected.aspect} · v{selected.version}</span><FavoriteControl draft={selected} /></div><DraftOutputs draft={selected} expanded /><Typography className="cl-archive-detail-prompt" sx={{ whiteSpace: "pre-wrap" }}>{selected.prompt}</Typography></>}
        {archivedSelection ? <Box sx={{ display: "flex", justifyContent: "center", gap: 2, mt: 2, "& .MuiIconButton-root": { width: 56, height: 56 } }}>
          {onMoveArchive && <Tooltip title={translateUi("ui.unarchive")}><IconButton aria-label={translateUi("ui.unarchive")} color="inherit" onClick={() => onMoveArchive(selected, false)}><ArchiveRestore size={30} /></IconButton></Tooltip>}
          <Tooltip title={localizeExisting("ui.copyPrompt")}><IconButton aria-label={localizeExisting("ui.copyPrompt")} color="inherit" onClick={async () => {
            try { await navigator.clipboard.writeText(selected.prompt); showNotification(catalogText("additional.60a572a82791")); }
            catch { showNotification(catalogText("additional.96ad5e619727"), true); }
          }}><Copy size={30} /></IconButton></Tooltip>
          {onRegenerateArchive && <Tooltip title={translateUi("ui.regenerate")}><IconButton aria-label={translateUi("ui.regenerate")} color="inherit" onClick={() => onRegenerateArchive(selected)}><RefreshCw size={30} /></IconButton></Tooltip>}
          {onDeleteArchive && <Tooltip title={translateUi("ui.deletePermanently")}><IconButton aria-label={translateUi("ui.deletePermanently")} color="error" onClick={() => onDeleteArchive(selected)}><Trash2 size={30} /></IconButton></Tooltip>}
        </Box> : <>
        {onMoveArchive && (archivedSelection || !stale) && <Button size="small" onClick={() => onMoveArchive(selected, !archivedSelection)}>{archivedSelection ? translateUi("ui.unarchive") : translateUi("ui.archive2")}</Button>}
        <Button size="small" onClick={async () => {
          try {
            await navigator.clipboard.writeText(selected.prompt);
            showNotification(catalogText("additional.60a572a82791"));
          } catch {
            showNotification(catalogText("additional.96ad5e619727"), true);
          }
        }}>{localizeExisting("ui.copyPrompt")}</Button>
        {archivedSelection && onRegenerateArchive && <Button size="small"
          onClick={() => onRegenerateArchive(selected)}>{translateUi("ui.regenerate")}</Button>}
        {archivedSelection && onDeleteArchive && <Button size="small" color="error"
          onClick={() => onDeleteArchive(selected)}>{translateUi("ui.deletePermanently")}</Button>}
        </>}
        {!archivedSelection && <><FavoriteControl draft={selected} /><DraftOutputs draft={selected} /></>}
      </Box> : <>
        {archiveMode && <div className="cl-archive-filter" style={materials}><Button size="small" aria-pressed={favoritesOnly} startIcon={<img src="/images/comedy.webp" alt="" width={24} height={24} />} onClick={() => { setFavoritesOnly(value => !value); setPage(0); }}>{favoritesOnly ? translateUi("ui.allCards") : translateUi("ui.favoritesOnly")}</Button></div>}
        {archiveMode ? <div className="cl-loose-archive-grid" ref={gridRef} style={materials}>
          {archiveDrafts.slice(currentPage * pageSize, (currentPage + 1) * pageSize).map(draft => <ArchivePaper key={draftKey(draft)} draft={draft} name={props.names.get(draftKey(draft))} onOpen={() => props.onOpen(draft)} />)}
        </div> : <RelicList {...props} />}
        {archiveMode && pageCount > 1 && <div className="cl-archive-pagination" style={materials}>
          <Button disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>{translateUi("ui.previous2")}</Button>
          <span>{currentPage + 1} / {pageCount}</span>
          <Button disabled={currentPage + 1 >= pageCount} onClick={() => setPage(currentPage + 1)}>Sonraki →</Button>
        </div>}
        {revisions.length > 0 && <>
          <Typography variant="caption" color="text.secondary">{translateUi("ui.previousVersions")}</Typography>
          <RelicList {...props} drafts={revisions} />
        </>}
      </>}
    </DialogContent>
  </Dialog>;
}
