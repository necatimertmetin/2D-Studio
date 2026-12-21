import { translateUi as localizeReview } from "../../../utils/translate";
import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Slider, TextField, Typography } from "@mui/material";
import { Braces, Music2, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../../api/client";
import { useCopy } from "../../../lib/useCopy";
import { Segmented } from "../../../components/ui";
import { Stack } from "../../../components/Stack";
import { showNotification } from "../../../state/notifications";
import { queueStatusMessage, useStudioStatus, refreshStatus } from "../../../state/status";
import { useDraft } from "../../../state/draft";
import { Panel } from "../components/ProductionPanel";
import { PromptField } from "../PromptField";
import { estimateLyricTiming, type VocalDelivery } from "./lyricTiming";

const deliveries: VocalDelivery[] = ["balanced", "fast", "sustained", "spoken"];
const formatDuration = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

type MusicModel = { id: string; name: string; available: boolean; lyrics: boolean; reference?: boolean };
type ReferenceItem = { path: string; name: string };
const roots = ["C", "C#", "Db", "D", "D#", "Eb", "E", "F", "F#", "Gb", "G", "G#", "Ab", "A", "A#", "Bb", "B"];
const keys = ["major", "minor"].flatMap((mode) => roots.map((root) => root + " " + mode));

const llmPrompt = (model: string, name: string, lyrics: boolean) => `Aşağıdaki isteğe göre bir müzik parçası tasarla. ${name} için yalnızca geçerli bir JSON nesnesi döndür. Markdown, kod bloğu veya açıklama ekleme.

Alanlar:
- title: Kısa parça adı.
- en: İngilizce müzik tarifi. Tür, duygu, enstrümanlar, ritim, vokal tarzı ve parçanın gelişimini anlat. Enstrümantalse vokal olmadığını belirt.
- lyrics: ${lyrics ? "Şarkı istenirse [Verse], [Chorus], [Outro] gibi bölüm etiketleri kullan; sözleri süreye sığdır. Enstrümantalse boş metin yaz." : "Bu model şarkı sözü desteklemez; boş metin yaz. Ses dokusunu ve zamansal gelişimi en alanında tarif et."}
- model: "${model}" kullan; modeli değiştirme.
- seconds: Saniye cinsinden tam sayı, 1–1000. Dilin hece yoğunluğunu, BPM'i, ölçüyü, tekrarları ve enstrümantal araları hesaba katarak sözlere rahatça yetecek süre seç. Uzun giriş ve araları ayrıca planla.
- bpm: 10–300 arasında tam sayı.
- key: İngilizce ton adı, örneğin "D minor" veya "C major".
- meter: Ölçünün üst sayısı, yalnızca "2", "3", "4" veya "6". Örneğin 3/4 için "3" yaz. Tarif ve ritim seçimiyle uyumlu olsun.
- language: Söz dili kodu ("tr", "en", "de", "es", "ja" veya "unknown").
- seed: Rastgele üretim için null yaz.

 JSON biçimi:
{"title":"Velvet Waltz","en":"Intimate chamber waltz in 3/4, soft female vocals, harpsichord and cello.","lyrics":"[Verse]\\n...","model":"${model}","seconds":120,"bpm":78,"key":"D minor","meter":"3","language":"en","seed":null}

Müzik isteğim: [Buraya nasıl bir müzik istediğini yaz.] `;

export function MusicForm() {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const d = useStudioStatus((s) => s.d);
  const [busy, setBusy] = useState(false);
  const [jsonOpen, setJsonOpen] = useState(false);
  const [jsonText, setJsonText] = useState("");
  const [jsonError, setJsonError] = useState("");
  const [models, setModels] = useState<MusicModel[]>([{ id: "ace_xl", name: "ACE-Step 1.5 XL Turbo", available: true, lyrics: true }]);
  const [references, setReferences] = useState<ReferenceItem[]>([]);
  const [referenceBusy, setReferenceBusy] = useState(false);
  const model = t.muzik_model || "ace_xl";
  const selectedModel = models.find(m => m.id === model);
  const { copied, copy } = useCopy(llmPrompt(model, selectedModel?.name || model, selectedModel?.lyrics ?? model !== "stable"));
  const supportsReference = !!models.find(m => m.id === model)?.reference;
  const delivery = deliveries.includes(t.muzik_timing_delivery as VocalDelivery)
    ? t.muzik_timing_delivery as VocalDelivery : "auto";
  const timing = t.muzik_sarkisi ? estimateLyricTiming({
    lyrics: t.muzik_soz || "", description: t.muzik_tarif || "",
    bpm: Number(t.muzik_bpm || 120), meter: Number(t.muzik_olcu || 4), language: t.muzik_dil || "tr", delivery,
  }) : null;
  const selectedSeconds = Number(t.muzik_sure || 30);
  const timingStatus = timing && selectedSeconds < timing.minimum ? "short" :
    timing && selectedSeconds < timing.recommended ? "tight" :
    timing && selectedSeconds > timing.upper ? "long" : "ok";
  const sliderMax = timing ? Math.min(1000, Math.max(60, Math.ceil(timing.upper * 1.5 / 30) * 30)) : 60;
  const sliderPercent = (seconds: number) => Math.max(0, Math.min(100, (seconds - 1) / (sliderMax - 1) * 100));
  useEffect(() => { api<MusicModel[]>("/api/muzik-modeller").then(setModels).catch(() => {}); }, []);
  useEffect(() => { api<ReferenceItem[]>("/api/ses-galeri").then(setReferences).catch(() => {}); }, []);

  const importReference = async (source: File | string) => {
    setReferenceBusy(true);
    try {
      let body: FormData | { path: string };
      if (typeof source === "string") body = { path: source };
      else { body = new FormData(); body.append("audio", source); }
      const result = await api<{ id: string; name: string }>("/api/muzik-referans", body);
      update(x => { x.muzik_referans = result.id; x.muzik_referans_ad = result.name; });
    } catch (e) { showNotification((e as Error).message, true); }
    finally { setReferenceBusy(false); }
  };

  const openJson = () => {
    setJsonText(JSON.stringify({ title: t.muzik_baslik || "", en: t.muzik_tarif || "", lyrics: t.muzik_sarkisi ? t.muzik_soz || "" : "",
      model, seconds: Number(t.muzik_sure || 30), bpm: Number(t.muzik_bpm || 120), key: t.muzik_ton || "E minor",
      language: t.muzik_dil || "tr", meter: t.muzik_olcu || "4", seed: t.muzik_seed ? Number(t.muzik_seed) : null }, null, 2));
    setJsonError("");
    setJsonOpen(true);
  };
  const applyJson = () => {
    try {
      const data = JSON.parse(jsonText.trim().replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i, "$1"));
      if (!data || Array.isArray(data) || typeof data !== "object" || typeof (data.en ?? data.description) !== "string") throw new Error("JSON içinde en veya description metni olmalı.");
      if (data.model != null && !models.some(m => m.id === data.model && m.available)) throw new Error("Model kurulu değil veya tanınmıyor.");
      if (data.key != null && !keys.includes(data.key)) throw new Error("Ton tanınmıyor.");
      if (data.meter != null && !["2", "3", "4", "6"].includes(String(data.meter))) throw new Error("Ölçü 2, 3, 4 veya 6 olmalı.");
      if (data.seed != null && (!Number.isSafeInteger(Number(data.seed)) || Number(data.seed) < 0)) throw new Error("Seed geçersiz.");
      update(x => {
        x.muzik_tarif = data.en ?? data.description;
        if (typeof data.title === "string") x.muzik_baslik = data.title;
        if (typeof data.lyrics === "string") { x.muzik_soz = data.lyrics; x.muzik_sarkisi = !!data.lyrics.trim(); }
        if (data.model != null) x.muzik_model = data.model;
        if (data.seconds != null) x.muzik_sure = String(data.seconds);
        if (data.bpm != null) x.muzik_bpm = String(data.bpm);
        if (data.key != null) x.muzik_ton = data.key;
        if (data.language != null) x.muzik_dil = data.language;
        if (data.meter != null) x.muzik_olcu = String(data.meter);
        if ("seed" in data) x.muzik_seed = data.seed == null ? "" : String(data.seed);
        if (x.muzik_model === "stable") { x.muzik_sarkisi = false; x.muzik_referans = ""; x.muzik_referans_ad = ""; }
      });
      setJsonOpen(false);
    } catch (e) { setJsonError(e instanceof SyntaxError ? "JSON okunamadı." : (e as Error).message); }
  };

  const submit = async () => {
    const description = (t.muzik_tarif || "").trim();
    if (!description) return showNotification(catalogText("additional.b2a47bece6c9"), true);
    if (t.muzik_sarkisi && !t.muzik_soz?.trim()) return showNotification(catalogText("additional.bff44447b1ef"), true);
    const seconds = Number(t.muzik_sure || 30), bpm = Number(t.muzik_bpm || 120);
    const seed = t.muzik_seed?.trim() || null;
    if (!Number.isFinite(seconds) || seconds < 1 || seconds > 1000 || !Number.isInteger(bpm) || bpm < 10 || bpm > 300 ||
      (seed !== null && (!/^\d+$/.test(seed) || !Number.isSafeInteger(Number(seed))))) {
      return showNotification(catalogText("additional.758df7f3135a"), true);
    }
    setBusy(true);
    try {
      await api("/api/muzik", { model, title: t.muzik_baslik || "", description, lyrics: t.muzik_sarkisi ? t.muzik_soz : "",
        seconds, bpm, seed, key: t.muzik_ton || "E minor", language: t.muzik_dil || "tr", meter: t.muzik_olcu || "4",
        ...(supportsReference && t.muzik_referans ? { voice: { method: "reference", reference_audio_id: t.muzik_referans } } : {}) });
      showNotification(queueStatusMessage(d, "Müzik üretimi kuyruğa eklendi."));
      refreshStatus();
    } catch (e) {
      showNotification((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Box sx={{
      display: "grid", gap: { xs: 2, lg: 3 }, alignItems: "start",
      gridTemplateColumns: { xs: "minmax(0, 1fr)", lg: "minmax(0, 1fr) minmax(280px, 32%)" },
    }}>
      <Stack gap={2}>
        <Panel sx={{ p: { xs: 2, sm: 3 } }}>
          <Typography variant="mono" color="primary.main" sx={{ fontSize: 11, letterSpacing: ".12em", mb: 1 }}>{translateUi("ui.01Track")}</Typography>
          <Typography variant="h4" sx={{ mb: 2 }}>{translateUi("ui.musicGenre")}</Typography>
          <Segmented full value={t.muzik_sarkisi ? "sarki" : "enstrumantal"}
            options={model === "stable" ? [{ v: "enstrumantal", ad: "Enstrümantal" }] : [{ v: "enstrumantal", ad: "Enstrümantal" }, { v: "sarki", ad: "Şarkı" }]}
            onChange={(v) => update((x) => { x.muzik_sarkisi = v === "sarki"; })} />
        </Panel>
        <Panel sx={{ p: { xs: 2, sm: 3 } }}>
          <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", mb: 1 }}>
            <Typography variant="mono" color="primary.main" sx={{ fontSize: 11, letterSpacing: ".12em" }}>02 / PROMPT</Typography>
            <Button size="small" variant="outlined" startIcon={<Braces size={15} />} onClick={openJson}>JSON</Button>
          </Box>
          <Typography variant="h4" sx={{ mb: 1.5 }}>{translateUi("ui.musicPrompt")}</Typography>
          <TextField fullWidth size="small" label={translateUi("ui.trackNameOptional")} placeholder={translateUi("ui.leaveBlankToGenerateATitleFromThe")}
            sx={{ mb: 1.5 }} value={t.muzik_baslik || ""}
            onChange={e => update(x => { x.muzik_baslik = e.target.value; })} />
          <PromptField fullWidth multiline minRows={4} value={t.muzik_tarif || ""}
            placeholder={translateUi("ui.styleInstrumentsMoodAndHowTheTrackDevelops")}
            onValueChange={(v) => update((x) => { x.muzik_tarif = v; })} />
          {t.muzik_sarkisi && <TextField fullWidth multiline minRows={5} label={translateUi("ui.lyrics")} sx={{ mt: 2 }}
            placeholder={"[Verse]\n...\n[Chorus]\n..."} value={t.muzik_soz || ""}
            onChange={(e) => update((x) => { x.muzik_soz = e.target.value; })} />}
        </Panel>

      </Stack>
      <Panel sx={{ p: { xs: 2, sm: 3 }, position: { lg: "sticky" }, top: 16 }}>
        <Typography variant="mono" color="primary.main" sx={{ fontSize: 11, letterSpacing: ".12em", mb: 1 }}>{translateUi("ui.03Output")}</Typography>
        <Typography variant="h4" sx={{ mb: 2 }}>{translateUi("ui.generationSettings")}</Typography>
        <Stack gap={2}>
          <TextField select size="small" label="Model" value={model}
            onChange={e => update(x => { x.muzik_model = e.target.value; if (e.target.value === "stable") { x.muzik_sarkisi = false; x.muzik_referans = ""; x.muzik_referans_ad = ""; } })}>
            {models.map(m => <MenuItem key={m.id} value={m.id} disabled={!m.available}>{m.name}{!m.available ? localizeReview("reviewedUi.2f54ac844c78") : ""}</MenuItem>)}
          </TextField>
          {supportsReference && <Stack gap={1}>
            <Typography variant="subtitle2">{translateUi("ui.vocalReferenceOptional")}</Typography>
            <TextField select size="small" label={translateUi("ui.chooseFromGallery")} value="" disabled={referenceBusy}
              onChange={e => void importReference(e.target.value)}>
              <MenuItem value="">{translateUi("ui.chooseAudio")}</MenuItem>
              {references.map(r => <MenuItem key={r.path} value={r.path}>{r.name}</MenuItem>)}
            </TextField>
            <Button component="label" variant="outlined" disabled={referenceBusy}>
              {translateUi("ui.uploadAudio")}
              <input hidden type="file" accept=".wav,.mp3,.flac,.ogg,.m4a" onChange={e => {
                const file = e.target.files?.[0]; if (file) void importReference(file); e.target.value = "";
              }} />
            </Button>
            {t.muzik_referans && <>
              <Typography variant="caption">{t.muzik_referans_ad || translateUi("ui.selectedReference")}</Typography>
              <audio controls preload="none" src={"/studio-voice/" + encodeURIComponent(t.muzik_referans)} style={{ width: "100%" }} />
              <Button size="small" onClick={() => update(x => { x.muzik_referans = ""; x.muzik_referans_ad = ""; })}>{translateUi("ui.removeReference")}</Button>
            </>}
            <Typography variant="caption" color="text.secondary">{translateUi("ui.useACleanVocalYouHavePermissionTo")}</Typography>
          </Stack>}
          <TextField size="small" type="number" label={translateUi("ui.durationS")} value={t.muzik_sure ?? "30"}
            onChange={(e) => update((x) => { x.muzik_sure = e.target.value; })}
            slotProps={{ htmlInput: { min: 1, max: 1000 } }} />
          {timing && <Box sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5 }}>
            <Typography variant="subtitle2">{translateUi("lyricTiming.title")}</Typography>
            <Typography variant="caption" color="text.secondary">{translateUi("lyricTiming.live")}</Typography>
            <Box sx={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 1, my: 1.5 }}>
              <Box sx={{ borderRadius: 1, bgcolor: "action.hover", p: 1 }}>
                <Typography variant="caption" color="text.secondary">{translateUi("lyricTiming.minLabel")}</Typography>
                <Typography variant="h5">{formatDuration(timing.minimum)}</Typography>
              </Box>
              <Box sx={{ borderRadius: 1, bgcolor: "action.selected", p: 1 }}>
                <Typography variant="caption" color="primary.main">{translateUi("lyricTiming.recommendedLabel")}</Typography>
                <Typography variant="h5" color="primary.main">{formatDuration(timing.recommended)}</Typography>
              </Box>
            </Box>
            <Typography variant="caption" color="text.secondary">{translateUi("lyricTiming.drag")}</Typography>
            <Slider min={1} max={sliderMax} step={1}
              value={Math.max(1, Math.min(sliderMax, Number.isFinite(selectedSeconds) ? selectedSeconds : 1))}
              aria-label={translateUi("lyricTiming.drag")}
              getAriaValueText={value => formatDuration(value)}
              valueLabelDisplay="auto" valueLabelFormat={formatDuration}
              onChange={(_, value) => { if (typeof value === "number") update(x => { x.muzik_sure = String(value); }); }}
              sx={{
                mt: 0.5, mb: 0.5, color: "primary.main",
                "& .MuiSlider-track": { display: "none" },
                "& .MuiSlider-rail": { opacity: 1, height: 7, background: `linear-gradient(to right,
                  #c69243 0%, #c69243 ${sliderPercent(timing.minimum)}%,
                  #e6b868 ${sliderPercent(timing.minimum)}%, #e6b868 ${sliderPercent(timing.recommended)}%,
                  #4baf79 ${sliderPercent(timing.recommended)}%, #4baf79 ${sliderPercent(timing.upper)}%,
                  #c69243 ${sliderPercent(timing.upper)}%, #c69243 100%)` },
              }} />
            <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
              {translateUi("lyricTiming.selected", { time: formatDuration(Math.max(0, Number.isFinite(selectedSeconds) ? selectedSeconds : 0)) })}
            </Typography>
            <Typography variant="body2" color={timingStatus === "ok" ? "success.main" : "warning.main"}>
              {translateUi(`lyricTiming.${timingStatus}`)}
            </Typography>
            <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
              {translateUi("lyricTiming.range", { min: formatDuration(timing.recommended), max: formatDuration(timing.upper) })}
            </Typography>
            <Button size="small" variant="outlined" sx={{ my: 1 }} disabled={timing.recommended > 1000 || selectedSeconds === timing.recommended}
              onClick={() => update(x => { x.muzik_sure = String(timing.recommended); })}>
              {translateUi("lyricTiming.apply")}
            </Button>
            <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
              {translateUi("lyricTiming.activeDelivery", { delivery: translateUi(`lyricTiming.deliveries.${timing.delivery}`) })}
            </Typography>
            <Box component="details" sx={{ typography: "caption", color: "text.secondary" }}>
              <summary>{translateUi("lyricTiming.details")}</summary>
              <TextField select fullWidth size="small" label={translateUi("lyricTiming.delivery")}
                value={delivery} sx={{ my: 1 }}
                onChange={e => update(x => { x.muzik_timing_delivery = e.target.value; })}>
                <MenuItem value="auto">{translateUi("lyricTiming.auto")}</MenuItem>
                {deliveries.map(value => <MenuItem key={value} value={value}>{translateUi(`lyricTiming.deliveries.${value}`)}</MenuItem>)}
              </TextField>
              <Typography variant="caption" sx={{ display: "block" }}>{translateUi("lyricTiming.count", {
                lines: timing.lines, units: timing.syllables, bars: timing.instrumentalBars,
              })}</Typography>
              <Typography variant="caption" sx={{ display: "block" }}>{translateUi("lyricTiming.method")}</Typography>
              <Typography variant="caption" sx={{ display: "block" }}>{translateUi("lyricTiming.rates", {
                normal: timing.normalPerBeat, fast: timing.fastPerBeat,
              })}</Typography>
              <Typography variant="caption" sx={{ display: "block" }}>{translateUi("lyricTiming.beat", {
                bpm: timing.bpm, meter: timing.meter, beat: (60 / timing.bpm).toFixed(2),
                bar: (60 * timing.meter / timing.bpm).toFixed(2),
              })}</Typography>
              <Typography variant="caption" sx={{ display: "block" }}>{translateUi("lyricTiming.arrangement")}</Typography>
            </Box>
          </Box>}
          <TextField size="small" type="number" label="BPM" value={t.muzik_bpm ?? "120"}
            onChange={(e) => update((x) => { x.muzik_bpm = e.target.value; })}
            slotProps={{ htmlInput: { min: 10, max: 300 } }} />
          <TextField select size="small" label="Ton" value={t.muzik_ton || "E minor"}
            onChange={(e) => update((x) => { x.muzik_ton = e.target.value; })}>
            {keys.map((k) => <MenuItem key={k} value={k}>{k}</MenuItem>)}
          </TextField>
          {model !== "stable" && <TextField select size="small" label={translateUi("ui.timeSignature")} value={t.muzik_olcu || "4"}
            onChange={e => update(x => { x.muzik_olcu = e.target.value; })}>
            {["2", "3", "4", "6"].map(n => <MenuItem key={n} value={n}>{n}/4</MenuItem>)}
          </TextField>}
          {t.muzik_sarkisi && <TextField select size="small" label={translateUi("ui.lyricsLanguage")} value={t.muzik_dil || "tr"}
            onChange={(e) => update((x) => { x.muzik_dil = e.target.value; })}>
            {[["tr", "Türkçe"], ["en", "İngilizce"], ["de", "Almanca"], ["es", "İspanyolca"], ["ja", "Japonca"], ["unknown", "Diğer"]].map(([v, name]) => <MenuItem key={v} value={v}>{name}</MenuItem>)}
          </TextField>}
          <TextField size="small" label="Seed" placeholder="Rastgele" value={t.muzik_seed || ""}
            onChange={(e) => update((x) => { x.muzik_seed = e.target.value; })} />
          <Button variant="contained" color="primary" fullWidth startIcon={<Play size={16} />}
            disabled={busy || referenceBusy} onClick={submit}>{translateUi("ui.addToQueue")}</Button>
          <Typography variant="caption" color="text.secondary"><Music2 size={13} style={{ verticalAlign: "middle" }} />{' '}{translateUi("ui.localGenerationMp3320Kbps")}</Typography>
        </Stack>
      </Panel>
      <Dialog open={jsonOpen} onClose={() => setJsonOpen(false)} fullWidth maxWidth="sm">
        <DialogTitle>{translateUi("ui.musicJson")}</DialogTitle>
        <DialogContent><Typography variant="caption" color="text.secondary">Model kimlikleri · ace = ACE-Step 1.5 Turbo · ace_xl = ACE-Step 1.5 XL Turbo · stable = Stable Audio 3 Medium</Typography>
          <Box sx={{ my: 1 }}>
            <Button size="small" variant="outlined" onClick={() => void copy()}>{copied ? translateUi("ui.copied") : "Gemini / Claude istemini kopyala"}</Button>
            <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>{translateUi("ui.pasteThePromptIntoTheLanguageModelAnd")}</Typography>
          </Box>
          <TextField fullWidth multiline minRows={12} label={translateUi("ui.musicSettings")} value={jsonText}
          onChange={e => { setJsonText(e.target.value); setJsonError(""); }} error={!!jsonError} helperText={jsonError} sx={{ mt: 1 }} /></DialogContent>
        <DialogActions>
          <Button sx={{ mr: "auto" }} onClick={() => {
            setJsonText(JSON.stringify({ title: "2D Velvet Studio Waltz · Vocal",
              en: "Elegant intimate gothic chamber waltz in gentle 3/4. Extremely calm, graceful female solo voice, soft breathy mezzo-soprano. Soft harpsichord, warm bowed cello and delicate pizzicato strings. No drums or electronic instruments.",
              lyrics: "[Verse 1]\nIn velvet light the evening falls,\nA candle warms the quiet walls.\nThe silver moon across the floor\nDraws one soft shadow to the door.\n\n[Chorus]\nSlowly turn, my heart, tonight,\nIn the hush of amber light.\nLet the hours drift and fall,\nSoft as silk against the wall.\n\n[Verse 2]\nA cello sighs, the roses sleep,\nThe crimson curtains fold and keep\nA little world of whispered blue,\nA waltz for me, a waltz for you.\n\n[Chorus]\nSlowly turn, my heart, tonight,\nIn the hush of amber light.\nLet the hours drift and fall,\nSoft as silk against the wall.\n\n[Outro]\nAnd as the last small candles gleam,\nWe turn softly into dream.",
              model: "ace_xl", seconds: 120, bpm: 78, key: "D minor", meter: "3", language: "en", seed: 294173 }, null, 2));
            setJsonError("");
          }}>{translateUi("ui.loadExample")}</Button>
          <Button onClick={() => setJsonOpen(false)}>{translateUi("ui.cancel")}</Button><Button onClick={applyJson}>Forma uygula</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
