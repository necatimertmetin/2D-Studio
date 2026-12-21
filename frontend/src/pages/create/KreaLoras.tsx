import { translateUi as localizeReview } from "../../utils/translate";
import { getLocale } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { fetchLoraList } from "../lora/data/loraCache";
import { LoraPicker } from "../lora/selector/LoraPicker";
import { useImageDraft } from "./inputs";
import {
  Box,
  Button,
  Chip,
  Collapse,
  IconButton,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { ChevronDown, Minus, Plus, X } from "lucide-react";
import { useState } from "react";
import { saveLoraNotes, type KreaLora } from "../../api/endpoints";
import { Stack } from "../../components/Stack";
import { addChip, getChips, getSelectedLoras, getIncompatibleChips } from "../../lib/chip";
import { showNotification } from "../../state/notifications";
import { ProductionCard } from "./components/ProductionCard";
import { LoraCatalog } from "../lora/catalog/LoraCatalog";

// olustur.js gLoraCiz: Krea LoRA'lari (taslak.g_loralar = {dosya: guc}), tetik ve hazir ekler cip olur
export function KreaLoras({
  liste: list,
  yenile: refresh,
  no,
  creative,
}: {
  liste: KreaLora[];
  yenile: () => void;
  no?: number;
  creative?: boolean;
}) {
  const { t: translateUi } = useTranslation();
  const { t, degis: update } = useImageDraft();
  const [hepsi, setHepsi] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [ara, setAra] = useState("");
  const [triggerWrite, setTriggerWrite] = useState("");
  const selected = getSelectedLoras(t, list);
  const cs = getChips(t);

  // tetik promptta yoksa cip olur (secili LoRA) ya da basa "Photo of <tetik>." (olustur.js gTetikEkle)
  const triggerAdd = (l: KreaLora, haber = false) => {
    update((x) => {
      addChip(x, list, "tetik", l, l.ad, l.tetik);
    });
    if (haber) showNotification(catalogText("additional.2955065d7a35"));
  };
  const tikla = (l: KreaLora) =>
    update((x) => {
      x.g_loralar = x.g_loralar || {};
      if (x.g_loralar[l.dosya] != null) delete x.g_loralar[l.dosya];
      else {
        x.g_loralar[l.dosya] = l.varsayilan_guc ?? 0.8;
        if (l.tetik) addChip(x, list, "tetik", l, l.ad, l.tetik);
      }
    });
  const readyAdd = (l: KreaLora, h: any) => {
    let cikan: { ad: string }[] = [];
    update((x) => {
      cikan = addChip(
        x,
        list,
        "hazir",
        l,
        `${h.emoji || ""} ${h.ad}`.trim(),
        h.metin,
        h,
      );
    });
    showNotification(
      cikan.length
        ? `${h.ad} seçildi; uyumsuz olduğu için çıkarıldı: ${cikan.map((c) => c.ad).join(", ")}`
        : localizeReview("reviewedUi.904e4da3983e"),
    );
  };
  const strengthWrite = (file: string, strength: number) => {
    update((x) => {
      if (x.g_loralar?.[file] != null)
        x.g_loralar[file] = Math.min(3, Math.max(-3, strength));
    });
  };
  const selectionPanel = (
    <Stack gap={1}>
      {selected.map((l) => {
        const ac = open === l.dosya,
          hz = (l.hazirlar || [])
            .map((h, i) => ({ h: h as any, i }))
            .filter((x) => !x.h.gizli);
        const q = ara.trim().toLocaleLowerCase("tr");
        return (
          <Box
            key={l.dosya}
            sx={{
              borderRadius: "8px",
              bgcolor: "surface.s1",
              border: 1,
              borderColor: "divider",
            }}
          >
            <Stack
              direction="row"
              alignItems="center"
              gap={1}
              sx={{ px: 1.5, py: 1 }}
            >
              <Box
                component="button"
                aria-expanded={ac}
                onClick={() => {
                  setOpen(ac ? null : l.dosya);
                  setAra("");
                  setTriggerWrite("");
                }}
                sx={{
                  all: "unset",
                  cursor: "pointer",
                  flex: 1,
                  minWidth: 0,
                  display: "flex",
                  alignItems: "center",
                  gap: 1,
                }}
              >
                <Typography noWrap sx={{ fontWeight: 600, fontSize: 13 }}>
                  {l.ad}
                </Typography>
                {l.tetik && (
                  <Typography
                    variant="mono"
                    noWrap
                    sx={{ fontSize: 11, color: "text.secondary" }}
                  >
                    {l.tetik}
                  </Typography>
                )}
                <ChevronDown
                  size={14}
                  style={{
                    opacity: 0.5,
                    transform: ac ? "rotate(180deg)" : undefined,
                    flexShrink: 0,
                  }}
                />
              </Box>
              <IconButton
                size="small"
                aria-label="Azalt"
                disabled={l.guc <= -3}
                onClick={() => strengthWrite(l.dosya, +(l.guc - 0.1).toFixed(2))}
              >
                <Minus size={14} />
              </IconButton>
              <TextField
                key={l.guc}
                size="small"
                defaultValue={l.guc.toLocaleString(getLocale())}
                slotProps={{
                  htmlInput: {
                    "aria-label": `${l.ad} gücü`,
                    inputMode: "decimal",
                    style: { textAlign: "center", paddingInline: 3 },
                  },
                }}
                sx={{ width: 54, flexShrink: 0 }}
                onBlur={(e) => {
                  const text = e.target.value.trim();
                  const strength = Number(text.replace(",", "."));
                  const value =
                    text && Number.isFinite(strength)
                      ? Math.min(3, Math.max(-3, strength))
                      : l.guc;
                  strengthWrite(l.dosya, value);
                  e.target.value = value.toLocaleString(getLocale());
                }}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    e.target instanceof HTMLInputElement
                  ) {
                    e.preventDefault();
                    e.target.blur();
                  }
                }}
              />
              <IconButton
                size="small"
                aria-label={translateUi("ui.increase")}
                disabled={l.guc >= 3}
                onClick={() => strengthWrite(l.dosya, +(l.guc + 0.1).toFixed(2))}
              >
                <Plus size={14} />
              </IconButton>
              <IconButton
                size="small"
                aria-label={translateUi("ui.remove")}
                onClick={() => tikla(l)}
              >
                <X size={14} />
              </IconButton>
            </Stack>
            <Collapse in={ac} unmountOnExit>
              <Box sx={{ px: 1.5, pb: 1.5 }}>
                <Typography sx={{ fontSize: 12.5, color: "text.secondary" }}>
                  {l.not || translateUi("ui.noDescription")}
                </Typography>
                {l.tetik ? (
                  <Button
                    size="small"
                    variant="ghost"
                    sx={{ mt: 0.5 }}
                    onClick={() => triggerAdd(l, true)}
                  >
                    {translateUi("ui.addTriggerWordToPrompt")}
                  </Button>
                ) : (
                  <Stack direction="row" gap={1} sx={{ mt: 1 }}>
                    <TextField
                      size="small"
                      placeholder={translateUi("ui.triggerWordEgMrtk1Woman")}
                      value={triggerWrite}
                      onChange={(e) => setTriggerWrite(e.target.value)}
                      slotProps={{ htmlInput: { maxLength: 100 } }}
                      sx={{ flex: 1 }}
                    />
                    <Button
                      size="small"
                      variant="subtle"
                      disabled={!triggerWrite.trim()}
                      onClick={async () => {
                        const tk = triggerWrite.trim();
                        try {
                          await saveLoraNotes(l.ad, l.not || "", tk);
                          void fetchLoraList(true).catch(() => {});
                          l.tetik = tk;
                          triggerAdd(l);
                          setTriggerWrite("");
                        } catch (e) {
                          showNotification((e as Error).message, true);
                        }
                      }}
                    >
                      Kaydet
                    </Button>
                  </Stack>
                )}
                {hz.length > 0 && (
                  <Box sx={{ mt: 1.5 }}>
                    {hz.length > 8 && (
                      <TextField
                        size="small"
                        fullWidth
                        placeholder={translateUi("ui.searchExpressionsEgSurprisedLaughingEmbarrassed")}
                        value={ara}
                        onChange={(e) => setAra(e.target.value)}
                        sx={{ mb: 1 }}
                      />
                    )}
                    <Stack direction="row" gap={0.5} flexWrap="wrap">
                      {hz
                        .filter(
                          ({ h }) =>
                            !q ||
                            `${h.ad} ${h.ara || ""}`
                              .toLocaleLowerCase("tr")
                              .includes(q),
                        )
                        .map(({ h, i }, j, a) => {
                          const u = getIncompatibleChips(t, list, l.dosya, h),
                            choose = getChips(t).some(
                              (c) => c.dosya === l.dosya && c.metin === h.metin,
                            );
                          return (
                            <Box key={i} sx={{ display: "contents" }}>
                              {h.grup && h.grup !== a[j - 1]?.h.grup && (
                                <Typography
                                  variant="label"
                                  sx={{ width: "100%", mt: 1, fontSize: 10 }}
                                >
                                  {h.grup}
                                </Typography>
                              )}
                              <Tooltip
                                title={`${h.ad}: ${h.metin}${u.length ? `\n⚠ Uyumsuz: ${u.map((c) => c.ad).join(", ")} (seçersen çıkar)` : ""}`}
                              >
                                <Chip
                                  size="small"
                                  label={`${h.emoji ? h.emoji + " " : ""}${h.ad}`}
                                  onClick={() => readyAdd(l, h)}
                                  variant={choose ? "filled" : "outlined"}
                                  color={choose ? "primary" : "default"}
                                  sx={{ opacity: u.length ? 0.45 : 1 }}
                                />
                              </Tooltip>
                            </Box>
                          );
                        })}
                    </Stack>
                  </Box>
                )}
              </Box>
            </Collapse>
          </Box>
        );
      })}
    </Stack>
  );

  const add = <Button size="small" variant={creative ? "ghost" : "outlined"} startIcon={<Plus size={14} />} onClick={() => setHepsi(true)}>LoRA ekle</Button>;
  const icerik = (<>
      <LoraCatalog
        acik={hepsi}
        kapat={() => setHepsi(false)}
        liste={list}
        secili={(l) => t.g_loralar?.[l.dosya] != null}
        tikla={tikla}
        yenile={refresh}
        secimPaneli={selectionPanel}
      />
      {!!selected.length && (
        <LoraPicker liste={selected} secili={() => true}
          guc={(l) => t.g_loralar?.[l.dosya]}
          tikla={(l) => { setOpen(l.dosya); setAra(""); setTriggerWrite(""); setHepsi(true); }}
          kaldir={tikla} />
      )}
    </>);
  return creative ? (
    <Box sx={{ border: 1, borderColor: "divider", bgcolor: "surface.s1", borderRadius: 1, p: 2, mt: 1 }}>
      <Stack gap={1.5}>
        <Stack direction="row" alignItems="center" gap={1} sx={{ pb: 1.25, borderBottom: 1, borderColor: "divider" }}>
          <Box><Typography sx={{ fontFamily: "Georgia, serif", fontWeight: 600, fontSize: 19, lineHeight: 1.1 }}>LoRA</Typography></Box>
          <Box sx={{ flex: 1 }} /><Typography variant="caption" color="text.secondary">{selected.length} aktif</Typography>{add}
        </Stack>
        {icerik}
        {!selected.length && <Typography variant="body2" color="text.secondary">{translateUi("ui.noAdditionalLoraSelected")}</Typography>}
        {cs.length > 0 && <Box sx={{ pt: 1.25, borderTop: 1, borderColor: "divider" }}><Typography sx={{ fontSize: 11, color: "text.secondary", mb: 1 }}>Prompt ekleri</Typography>
          {cs.length > 0 && (
              <Stack
                direction="row"
                gap={0.75}
                flexWrap="wrap"
                sx={{ mb: 1.5 }}
              >
                {cs.map((c, i) => (
                  <Chip
                    key={i}
                    size="small"
                    label={c.ad}
                    title={c.metin}
                    color={c.tur === "tetik" ? "primary" : "default"}
                    variant="outlined"
                    onClick={() => {
                      const y = window.prompt(
                        `${c.ad} — prompta giden metin:`,
                        c.metin,
                      );
                      if (y == null) return;
                      update((x) => {
                        const k = x.g_cipler!.findIndex(
                          (z) =>
                            z.dosya === c.dosya &&
                            z.metin === c.metin &&
                            z.tur === c.tur,
                        );
                        if (k < 0) return;
                        if (!y.trim()) x.g_cipler!.splice(k, 1);
                        else x.g_cipler![k].metin = y.trim();
                      });
                    }}
                    onDelete={() =>
                      update((x) => {
                        x.g_cipler = (x.g_cipler || []).filter(
                          (z) =>
                            !(
                              z.dosya === c.dosya &&
                              z.metin === c.metin &&
                              z.tur === c.tur
                            ),
                        );
                      })
                    }
                    deleteIcon={<X size={12} />}
                  />
                ))}
              </Stack>
            )}
        </Box>}
      </Stack>
    </Box>
  ) : <ProductionCard no={no} ust="LoRA" baslik="Ek LoRA'lar" sag={add}>{icerik}</ProductionCard>;
}
