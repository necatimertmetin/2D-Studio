import { translateUi as localizeReview } from "../../utils/translate";
import { getLocale } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { translateUi as translateCatalog } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Dialog, DialogContent, DialogTitle, IconButton, Menu, MenuItem, TextField, Typography } from "@mui/material";
import { AudioLines, Download, FileText, MoreHorizontal, Pause, Play, Repeat, Repeat1, Shuffle, SkipBack, SkipForward, Square, SquareCheck, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { create } from "zustand";
import { api } from "../../api/client";
import { fillComposer, openTwoD } from "../twoD/store/useTwoDStore";
import { rateMedia } from "../../api/endpoints";
import { showNotification, confirmAction } from "../../state/notifications";
import { useStudioStatus } from "../../state/status";
import { moveToTrash } from "./media";
import { MediaLineage } from "./MediaLineage";
import { audioUrl, useRadio } from "../../state/radio";
import { Empty } from "../../components/ui";
import { TheaterMask } from "../twoD/components/TheaterMask";
import { RadioVolume } from "../../layout/radio/RadioVolume";
import "./audioStudio.css";

export type AudioItem = {
  path: string; name: string; kind: "muzik" | "ses"; time: number;
  description: string; seconds?: number | null; score: number; bpm?: number; key?: string; model?: string; lyrics?: string; cover?: string;
};

const coverStore = create<{ files: string[] }>(() => ({ files: [] }));
let coversLoading = false;

async function loadDefaultCovers() {
  if (coversLoading) return;
  coversLoading = true;
  try {
    const files = await api<string[]>("/api/album-defaults");
    const previous = coverStore.getState().files;
    if (files.length !== previous.length || files.some((file, i) => file !== previous[i])) coverStore.setState({ files });
  } catch {
    // Keep the last available covers while the server is offline.
  } finally { coversLoading = false; }
}

function defaultCover(path: string, files: string[]) {
  if (!files.length) return undefined;
  let hash = 2166136261;
  for (const char of path) hash = Math.imul(hash ^ char.codePointAt(0)!, 16777619) >>> 0;
  return `/images/album-defaults/${encodeURIComponent(files[hash % files.length])}`;
}

export function useAlbumCover(item: AudioItem) {
  const files = coverStore(s => s.files);
  const fallback = defaultCover(item.path, files);
  return { fallback, src: item.cover ? `/api/ses-kapak?path=${encodeURIComponent(item.path)}&v=${encodeURIComponent(item.cover)}` : fallback };
}

const audioStore = create<{ items: AudioItem[]; error: boolean }>(() => ({ items: [], error: false }));
let audioSubscribers = 0;
let audioRequest: Promise<void> | null = null;
let audioDirty = false;
let audioTimer: number | undefined;
function loadAudio() {
  void loadDefaultCovers();
  if (audioRequest) { audioDirty = true; return audioRequest; }
  audioRequest = api<AudioItem[]>("/api/ses-galeri")
    .then(items => audioStore.setState({ items, error: false }))
    .catch(() => audioStore.setState({ error: true }))
    .finally(() => {
      audioRequest = null;
      const reload = audioDirty && audioSubscribers > 0;
      audioDirty = false;
      if (reload) void loadAudio();
    });
  return audioRequest;
}

export function useAudioGallery() {
  const { items, error } = audioStore();
  useEffect(() => {
    audioSubscribers += 1;
    if (audioSubscribers === 1) {
      void loadAudio();
      window.addEventListener("studio-audio-library-changed", loadAudio);
      audioTimer = window.setInterval(() => {
        if (!document.hidden && !useStudioStatus.getState().baglanti) void loadAudio();
      }, 20000);
    }
    return () => {
      audioSubscribers -= 1;
      if (!audioSubscribers) {
        window.removeEventListener("studio-audio-library-changed", loadAudio);
        window.clearInterval(audioTimer);
      }
    };
  }, []);
  return { items, error };
}

function Waveform({ item, list, compact = false }: { item: AudioItem; list: AudioItem[]; compact?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const [wave, setWave] = useState<{ peaks: number[]; duration: number } | null>(null);
  const current = useRadio(s => s.queue[s.index]?.path === item.path);
  const position = useRadio(s => s.queue[s.index]?.path === item.path ? s.position : 0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let active = true;
    const load = () => {
      void api<{ peaks: number[]; duration: number }>("/api/ses-dalgasi?path=" + encodeURIComponent(item.path))
        .then(data => { if (active) setWave(data); }).catch(() => {});
    };
    const observer = new IntersectionObserver(entries => {
      if (entries.some(e => e.isIntersecting)) { observer.disconnect(); load(); }
    }, { rootMargin: "100px" });
    observer.observe(el);
    return () => { active = false; observer.disconnect(); };
  }, [item.path]);
  const duration = wave?.duration || item.seconds || 0;
  const progress = duration ? Math.min(1, position / duration) : 0;
  const clock = (n: number) => Math.floor(n / 60) + ":" + String(Math.floor(n % 60)).padStart(2, "0");
  return <Box ref={ref} sx={{ flex: 1, minWidth: 0 }}>
    <Box sx={{ position: "relative", height: compact ? 16 : 32, display: "flex", alignItems: "center" }}>
      <svg viewBox="0 0 256 32" preserveAspectRatio="none" width="100%" height={compact ? 16 : 32} aria-hidden>
        <path d="M0 16 H256" stroke="#71404e" strokeWidth=".7" />
        {wave?.peaks.map((v, i) => {
          const h = Math.max(1, Math.sqrt(v) * 28);
          return <rect key={i} x={i * 2} y={(32 - h) / 2} width="1.2" height={h}
            fill={i / 128 <= progress && current ? "#ff668b" : "#432331"} />;
        })}
      </svg>
      <input type="range" min={0} max={duration || 1} step=".1" value={position}
        disabled={!duration} aria-label={item.name + " oynatma konumu"}
        onChange={e => {
          const radio = useRadio.getState();
          if (!current) radio.select(item, list);
          radio.seek(Number(e.target.value));
        }}
        style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0, cursor: "pointer", margin: 0 }} />
    </Box>
    <Box sx={{ display: "flex", justifyContent: "space-between", mt: .25 }}>
      <Typography variant="caption" sx={{ fontFamily: "monospace", color: "text.secondary", fontSize: 10 }}>{clock(position)}</Typography>
      <Typography variant="caption" sx={{ fontFamily: "monospace", color: "text.secondary", fontSize: 10 }}>{clock(duration)}</Typography>
    </Box>
  </Box>;
}

function useAudioRating(item: AudioItem) {
  const [score, setScore] = useState(item.score || 0);
  const [rating, setRating] = useState(false);
  useEffect(() => setScore(item.score || 0), [item.score]);
  const rate = async (value: number) => {
    const next = value;
    setRating(true);
    try {
      await rateMedia({ yol: item.path }, next);
      setScore(next);
      window.dispatchEvent(new Event("studio-audio-library-changed"));
      return true;
    } catch (e) { showNotification((e as Error).message, true); return false; }
    finally { setRating(false); }
  };
  return { score, rating, rate };
}

function AudioTrackActions({ item, list, titleTrigger = false, onTitleSelect }: { item: AudioItem; list: AudioItem[]; titleTrigger?: boolean; onTitleSelect?: (e: React.MouseEvent) => boolean }) {
  useTranslation();
  const current = useRadio(s => s.queue[s.index]?.path);
  const playing = useRadio(s => s.playing);
  
  const [busy, setBusy] = useState(false);
  const [details, setDetails] = useState(false);
  const [title, setTitle] = useState(item.name);
  const [saving, setSaving] = useState(false);
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const coverInput = useRef<HTMLInputElement>(null);
  useEffect(() => setTitle(item.name), [item.name]);
  const saveTitle = async () => {
    setSaving(true);
    try {
      await api("/api/ses-baslik", { path: item.path, title });
      window.dispatchEvent(new Event("studio-audio-library-changed"));
      showNotification(catalogText("additional.597260e86508"));
    } catch (e) { showNotification((e as Error).message, true); }
    finally { setSaving(false); }
  };
  const createCover = async () => {
    setMenu(null);
    setDetails(false);
    openTwoD();
    fillComposer("Şu müzik için kare albüm kapağı tasarla ve üretime gönder. Galeri yolu: " + item.path);
  };
  const saveCover = async (file?: File) => {
    setMenu(null);
    setBusy(true);
    try {
      if (file) {
        const data = new FormData();
        data.append("cover", file);
        await api("/api/ses-kapak?path=" + encodeURIComponent(item.path), data);
      } else {
        await api("/api/ses-kapak", { path: item.path, delete: true });
      }
      window.dispatchEvent(new Event("studio-audio-library-changed"));
      showNotification(file ? localizeReview("reviewedUi.14d2d3e5a738") : localizeReview("reviewedUi.ee526a511157"));
    } catch (e) { showNotification((e as Error).message, true); }
    finally { setBusy(false); }
  };
  const remove = async () => {
    setBusy(true);
    try {
      if (await moveToTrash([{ yol: item.path }])) {
        useRadio.getState().remove(item.path);
        window.dispatchEvent(new Event("studio-audio-library-changed"));
      }
    } catch (e) { showNotification((e as Error).message, true); }
    finally { setBusy(false); }
  };
  const active = current === item.path && playing;
  return <>
    {titleTrigger ? <button className="studio-album-title" onClick={e => { if (!onTitleSelect?.(e)) setDetails(true); }} title={item.name}>{item.name}</button> : <IconButton size="small" aria-label={translateCatalog("ui.trackActions")} aria-haspopup="menu" onClick={e => setMenu(e.currentTarget)}><MoreHorizontal size={19} /></IconButton>}
    <input ref={coverInput} hidden type="file" accept="image/jpeg,image/png,image/webp"
      onChange={e => { const file = e.target.files?.[0]; e.target.value = ""; if (file) void saveCover(file); }} />
    <Menu anchorEl={menu} open={!!menu} onClose={() => setMenu(null)}>
      <MenuItem onClick={() => { setMenu(null); setDetails(true); }}><FileText size={16} />{' '}{translateCatalog("ui.detailsAndTitle")}</MenuItem>
      <MenuItem component="a" href={audioUrl(item.path)} download onClick={() => setMenu(null)}><Download size={16} />{' '}{translateCatalog("shell.download")}</MenuItem>
      {item.kind === "muzik" && <MenuItem disabled={busy} onClick={() => void createCover()}>
        {item.cover ? catalogText("additional.339e78fad2e3") : localizeReview("reviewedUi.bf400802dce9")}
      </MenuItem>}
      {item.kind === "muzik" && <MenuItem disabled={busy} onClick={() => { setMenu(null); coverInput.current?.click(); }}>
        {translateCatalog("ui.uploadOrReplaceCoverArt")}
      </MenuItem>}
      {item.cover && <MenuItem disabled={busy} onClick={() => void saveCover()}>{translateCatalog("ui.removeCoverArt")}</MenuItem>}
      <MenuItem disabled={busy} onClick={() => { setMenu(null); void remove(); }}><Trash2 size={16} />{' '}{translateCatalog("ui.moveToTrash")}</MenuItem>
    </Menu>
    <Dialog open={details} onClose={() => setDetails(false)} fullWidth maxWidth="sm">
      <DialogTitle>{item.name}</DialogTitle>
      <DialogContent>
        {details && <MediaLineage audio={item.path} onNavigate={() => setDetails(false)} />}
        {item.kind === "muzik" && <Button fullWidth variant="contained" disabled={busy} sx={{ mb: 1 }}
          onClick={() => void createCover()}>{item.cover ? catalogText("additional.339e78fad2e3") : localizeReview("reviewedUi.bf400802dce9")}</Button>}
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", my: 1 }}>
          <TextField size="small" fullWidth label={translateCatalog("ui.title")} value={title} slotProps={{ htmlInput: { maxLength: 80 } }}
            onChange={e => setTitle(e.target.value)} />
          <Button disabled={saving || !title.trim() || title.trim() === item.name} onClick={() => void saveTitle()}>Kaydet</Button>
        </Box>
        <Typography variant="caption" color="text.secondary">
          {[item.kind === "muzik" ? translateCatalog("create.muzik") : "Ses", new Date(item.time * 1000).toLocaleDateString(getLocale()),
            item.seconds ? item.seconds + " sn" : "", item.bpm ? item.bpm + " BPM" : "", item.key, item.model].filter(Boolean).join(" · ")}
        </Typography>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, my: 2 }}>
          <IconButton aria-label={active ? "Duraklat" : "Oynat"} color="primary"
            onClick={() => current === item.path ? useRadio.getState().toggle() : useRadio.getState().select(item, list)}>
            {active ? <Pause size={20} /> : <Play size={20} />}
          </IconButton>
          <Waveform item={item} list={list} />
          <IconButton component="a" href={audioUrl(item.path)} download aria-label={translateCatalog("shell.download")}><Download size={20} /></IconButton>
        </Box>
        {item.description && <><Typography variant="subtitle2">Tarif</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: "pre-wrap", mb: 2 }}>{item.description}</Typography></>}
        {item.lyrics && <><Typography variant="subtitle2">{translateCatalog("ui.lyrics")}</Typography>
          <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", mb: 2 }}>{item.lyrics}</Typography></>}
        <Button onClick={() => setDetails(false)}>Kapat</Button>
      </DialogContent>
    </Dialog>
  </>;
}

export function AudioCard({ item, list, titleDetails = false, selectionMode = false, selected = false, onSelect }: { item: AudioItem; list: AudioItem[]; titleDetails?: boolean; selectionMode?: boolean; selected?: boolean; onSelect?: (e: React.MouseEvent) => void }) {
  useTranslation();
  const current = useRadio(s => s.queue[s.index]?.path === item.path);
  const playing = useRadio(s => s.playing);
  const { score, rating, rate } = useAudioRating(item);
  const active = current && playing;
  const toggle = () => current ? useRadio.getState().toggle() : useRadio.getState().select(item, list);
  const selectClick = (e: React.MouseEvent) => {
    if (!onSelect || !(selectionMode || e.ctrlKey || e.metaKey || e.shiftKey)) return false;
    onSelect(e);
    return true;
  };
  const files = coverStore(s => s.files);
  const fallbackCover = defaultCover(item.path, files);

  return (
    <article className="studio-album" data-selected={current} data-playing={active}>
      <button className="studio-album-cover" aria-label={item.name + (selectionMode ? translateCatalog("ui.choose") : active ? " duraklat" : " oynat")} onClick={e => { if (!selectClick(e)) toggle(); }}>
        {item.cover || fallbackCover ? <img src={item.cover ? `/api/ses-kapak?path=${encodeURIComponent(item.path)}&v=${encodeURIComponent(item.cover)}` : fallbackCover}
          alt="" loading="lazy" onError={e => {
            if (fallbackCover && e.currentTarget.getAttribute("src") !== fallbackCover) e.currentTarget.src = fallbackCover;
          }} /> : <span className="studio-cover-placeholder"><AudioLines size={36} /></span>}
        {active && <span className="studio-playing-bars" aria-hidden="true">
          {[0, 1, 2, 3, 4].map(i => <i key={i} style={{ animationDelay: `-${i * 0.17}s` }} />)}
        </span>}
        <span className="studio-cover-action">{active ? <Pause size={24} fill="currentColor" /> : <Play size={24} fill="currentColor" />}</span>
      </button>
      {onSelect && <Box component="button" type="button" aria-label={selected ? translateCatalog("ui.deselect") : translateCatalog("ui.select")} aria-pressed={selected}
        onClick={onSelect} sx={{ position: "absolute", top: 0, right: 0, width: 42, height: 42, p: 0, border: 0, bgcolor: "transparent", cursor: "pointer", display: "grid", placeItems: "center", zIndex: 2,
          "& .secim-isareti": { opacity: selectionMode ? 1 : 0 }, ".studio-album:hover & .secim-isareti, &:focus-visible .secim-isareti": { opacity: 1 }, "@media (hover: none)": { "& .secim-isareti": { opacity: 1 } } }}>
        <Box className="secim-isareti" sx={{ display: "grid", placeItems: "center", width: 28, height: 28, borderRadius: "6px", bgcolor: selected ? "primary.main" : "surface.s3", color: selected ? "primary.contrastText" : "text.primary" }}>
          {selected ? <SquareCheck size={21} /> : <Square size={21} />}
        </Box>
      </Box>}
      {selected && <Box aria-hidden sx={{ position: "absolute", inset: 0, border: 2, borderColor: "primary.main", borderRadius: "5px", pointerEvents: "none" }} />}
      <div className="studio-album-mask"><TheaterMask favorite={score > 0} score={score} busy={rating} onRate={n => void rate(n)} /></div>
      {titleDetails && item.kind === "muzik" ? <AudioTrackActions item={item} list={list} titleTrigger onTitleSelect={selectClick} /> : <button className="studio-album-title" onClick={e => { if (!selectClick(e)) toggle(); }} title={item.name}>{item.name}</button>}
    </article>
  );
}


function StudioRadio({ items }: { items: AudioItem[] }) {
  useTranslation();
  const radio = useRadio();
  const current = items.find(item => item.path === radio.queue[radio.index]?.path);
  const track = current || items[0];
  const playing = !!current && radio.playing;
  const play = () => current ? radio.toggle() : radio.select(track, items);
  const step = (direction: -1 | 1) => {
    if (current) {
      if (direction === -1) radio.previous();
      else radio.next();
    } else {
      radio.select(track, items);
    }
  };
  return (
    <section className="studio-radio" aria-label={translateCatalog("ui.studioRadio")}>
      <img className="studio-radio-art" src="/images/antique-radio.webp" alt={translateCatalog("ui.vintageWoodenRadio")} />
      <div className="studio-radio-info">
        <Typography component="h2" className="studio-radio-title">{track.name}</Typography>
        <Typography variant="caption" color="text.secondary">
          {[track.kind === "muzik" ? translateCatalog("create.muzik") : "Ses", track.bpm ? track.bpm + " BPM" : "", track.key].filter(Boolean).join(" · ")}
        </Typography>
      </div>
      <div className="studio-radio-wave"><Waveform key={track.path} item={track} list={items} /></div>
      <Box className="studio-radio-controls">
        <IconButton aria-label={translateCatalog("ui.shufflePlayback")} aria-pressed={radio.shuffle} onClick={radio.toggleShuffle}
          sx={{ color: radio.shuffle ? "primary.main" : "#bda17e" }}><Shuffle size={18} /></IconButton>
        <IconButton aria-label={translateCatalog("ui.previousTrack")} onClick={() => step(-1)} sx={{ color: "#dfbd91" }}><SkipBack size={23} fill="currentColor" /></IconButton>
        <IconButton aria-label={playing ? "Duraklat" : "Oynat"} onClick={play} className="studio-radio-play">
          {playing ? <Pause size={25} fill="currentColor" /> : <Play size={25} fill="currentColor" />}
        </IconButton>
        <IconButton aria-label={translateCatalog("ui.nextTrack")} onClick={() => step(1)} sx={{ color: "#dfbd91" }}><SkipForward size={23} fill="currentColor" /></IconButton>
        <IconButton aria-label={translateCatalog("ui.changeRepeatMode")} onClick={radio.cycleRepeat}
          sx={{ color: radio.repeat === "off" ? "#bda17e" : "primary.main" }}>
          {radio.repeat === "one" ? <Repeat1 size={18} /> : <Repeat size={18} />}
        </IconButton>
        <AudioTrackActions key={track.path} item={track} list={items} />
      </Box>
      <div className="studio-radio-volume"><RadioVolume /></div>
    </section>
  );
}

export function AudioGallery({ items, error, title }: { items: AudioItem[]; error: boolean; title?: string }) {
  useTranslation();
  const [selected, setSelected] = useState<string[]>([]);
  const [deleting, setDeleting] = useState(false);
  const paths = selected.filter(path => items.some(item => item.path === path));
  const toggleSelection = (path: string) => setSelected(old => old.includes(path) ? old.filter(p => p !== path) : [...old, path]);
  useEffect(() => {
    const key = (event: KeyboardEvent) => { if (event.key === "Escape") setSelected([]); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const removeSelected = async () => {
    if (deleting || !paths.length || !(await confirmAction(`${paths.length} ses dosyası çöpe taşınsın mı?`, catalogText("additional.bcbc4df8e712")))) return;
    setDeleting(true);
    try {
      const count = await moveToTrash(paths.map(path => ({ yol: path })));
      if (count === paths.length) paths.forEach(path => useRadio.getState().remove(path));
      else if (count) {
        const remaining = await api<AudioItem[]>("/api/ses-galeri");
        paths.filter(path => !remaining.some(item => item.path === path)).forEach(path => useRadio.getState().remove(path));
      }
      setSelected([]);
    } catch (e) { showNotification((e as Error).message, true); }
    finally {
      window.dispatchEvent(new Event("studio-audio-library-changed"));
      setDeleting(false);
    }
  };
  if (error) return <Empty baslik={catalogText("additional.964582424abb")} metin={catalogText("additional.7f6d27840bed")} />;
  if (!items.length) return <Empty baslik={catalogText("additional.633accf3648a")} metin={catalogText("additional.93021101083f")} />;
  return <Box className="audio-studio" sx={{ pt: 2 }}>
    {title && <Typography variant="h4" sx={{ mb: 2 }}>{title}</Typography>}
    <div className="audio-studio-layout">
      <div className="audio-studio-list">
        {items.map(item => <AudioCard key={item.path} item={item} list={items} selectionMode={paths.length > 0} selected={paths.includes(item.path)} onSelect={() => { if (!deleting) toggleSelection(item.path); }} />)}
      </div>
      <StudioRadio items={items} />
    </div>
    {!!paths.length && <Box sx={{ position: "sticky", bottom: 12, zIndex: 4, mx: "auto", mt: 2, width: "fit-content", maxWidth: "100%", p: 2, borderRadius: "16px", bgcolor: "surface.s3", border: 1, borderColor: "divider", boxShadow: 12 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 2, flexWrap: "wrap" }}>
        <Typography sx={{ fontWeight: 650 }}>{paths.length} {catalogText("additional.492fe9fed7ab")}</Typography>
        <Button size="small" variant="ghost" disabled={deleting} onClick={() => setSelected(items.map(item => item.path))}>{translateCatalog("ui.selectAll")}</Button>
        <IconButton aria-label={translateCatalog("gallery.closeSelection")} disabled={deleting} onClick={() => setSelected([])}><X size={20} /></IconButton>
      </Box>
      <Box sx={{ display: "flex", justifyContent: "center", borderTop: 1, borderColor: "divider", pt: 1.5, mt: 1 }}>
        <Button variant="subtle" color="error" disabled={deleting} startIcon={<Trash2 size={20} />} onClick={() => void removeSelected()}>{translateCatalog("ui.moveToTrash")}</Button>
      </Box>
    </Box>}
  </Box>;
}
