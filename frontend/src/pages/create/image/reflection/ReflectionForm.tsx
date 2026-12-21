import { translateUi as localizeReview } from "../../../../utils/translate";
import { translateUi as catalogText } from "../../../../utils/translate";
import { translateUi as translateCatalog } from "../../../../utils/translate";
import { useTranslation } from "react-i18next";
import { LoraPicker } from "../../../lora/selector/LoraPicker";
import { fetchLoraList } from "../../../lora/data/loraCache";
import { Box, Button, MenuItem, TextField, Typography } from "@mui/material";
import { PenLine, Zap } from "lucide-react";
import { useEffect, useState } from "react";
import { type KreaLora } from "../../../../api/endpoints";
import { ChoiceChip } from "../../../../components/ChoiceChip";
import { Label, Segmented } from "../../../../components/ui";
import { TwoColumnLayout, ProductionCard } from "../../components/ProductionCard";
import { Stack } from "../../../../components/Stack";
import { LlmPrompt } from "../../LlmPrompt";
import { useDraft } from "../../../../state/draft";
import { useUi } from "../../../../state/ui";
import { getLlmSettings } from "../../../twoD/api";
import type { LlmSettings } from "../../../twoD/types";
import { ReferenceLoras } from "./ReferenceLoras";
import { ReferenceGrid } from "./ReferenceGrid";
import { ReferencePrompts } from "./ReferencePrompts";
import { ReferenceMediaPicker } from "./ReferenceMediaPicker";
import {
  REFERENCE_LIMITS,
  PHOTO_HAIR_OPTIONS,
  NO_LORA,
  getLoraName,
  getReferenceMode,
  getHairMode,
  usePhotoReferences,
  useReferenceResults,
} from "./model";
import { useReferenceInputs } from "./useReferenceInputs";
import { useReferenceJobs } from "./useReferenceJobs";

// Fotograftan kisi promptu (ayrintilar model.ts'te)
export function ReflectionForm() {
  useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const open = useUi((s) => s.showMediaPreviews);
  const photos = usePhotoReferences((s) => s.fotolar);
  const sonuclar = useReferenceResults();
  const [list, setList] = useState<KreaLora[]>([]);
  const [llm, setLlm] = useState<LlmSettings | null>(null);
  useEffect(() => {
    getLlmSettings().then(setLlm).catch(() => setLlm(null));
    fetchLoraList()
      .then(setList)
      .catch(() => setList([]));
  }, []);
  const m = getReferenceMode(t),
    birlestir = m === "birlestir",
    enCok = REFERENCE_LIMITS[m];
  const loras = list.filter((l) => l.grup === "character" && l.tetik),
    selectLora = loras.find((l) => l.ad === getLoraName(t)),
    kisiName = selectLora?.ad ?? NO_LORA,
    kisiEtiketi = selectLora?.ad ?? "",
    kisisiz = !selectLora;
  const fizikler = (selectLora?.hazirlar || []).filter(
    (h) => h.grup === "Fizik" && !h.gizli,
  );
  const fizikMetni = fizikler.find((h) => h.ad === t.foto_fizik)?.metin || "";
  const selectedFizik = fizikler.some((x) => x.ad === t.foto_fizik)
    ? t.foto_fizik
    : "";

  const g = useReferenceInputs();
  const fotoModels = llm?.foto_secenekler ?? llm?.secenekler;
  const storedLlm = typeof t.foto_llm === "string" ? t.foto_llm : "";
  const fotoLlm = fotoModels && !fotoModels.some((model) => model.id === storedLlm)
    ? ""
    : storedLlm;
  const is = useReferenceJobs({ secLora: selectLora, fizikMetni, sonuclar, fotoLlm });

  const fazla = photos.length > enCok;
  const writeBtn = is.yaziyor
    ? "Yazıyor…"
    : (birlestir ? ((t.foto_en as string) || "").trim() : sonuclar.length)
      ? "Yeniden yaz"
      : birlestir || photos.length <= 1
        ? "Prompt yaz"
        : "Promptları yaz";
  const kullanilan = new Set(sonuclar.map((s) => s.url));

  return (
    <TwoColumnLayout
      sol={
        <>
          <ProductionCard
            no={1}
            ust={catalogText("additional.4e45e032a044")}
            baslik={catalogText("additional.a32b5d6b7aca")}
            sag={
              <Typography variant="caption">
                {kisisiz ? translateCatalog("ui.appearanceFromPhoto") : translateCatalog("ui.faceFromLora")}
              </Typography>
            }
          >
            <Stack gap={2}>
              <Stack direction="row" gap={0.75} flexWrap="wrap">
                <ChoiceChip
                  label={translateCatalog("ui.noLora")}
                  secili={kisisiz}
                  title={translateCatalog("ui.describesThePersonsAppearanceFromThePhotoWithout")}
                  onClick={() =>
                    update((x) => {
                      x.foto_lora = NO_LORA;
                      x.foto_fizik = "";
                    })
                  }
                />
                {loras.length ? (
                  <LoraPicker liste={loras} secili={(l) => l.ad === kisiName}
                    tikla={(l) => { if (l.ad !== kisiName) update((x) => { x.foto_lora = l.ad; x.foto_fizik = ""; }); }} />
                ) : (
                  <Typography variant="caption">
                    {list.length
                      ? localizeReview("reviewedUi.02078ff0523f")
                      : translateCatalog("loading")}
                  </Typography>
                )}
              </Stack>
            </Stack>
          </ProductionCard>
          <ProductionCard
            no={2}
            ust="Referans"
            baslik={catalogText("additional.ec35831ee149")}
            sag={
              <Segmented
                size="small"
                value={m}
                onChange={(k) =>
                  update((x) => {
                    x.foto_mod = k;
                  })
                }
                options={[
                  {
                    v: "ayri",
                    ad: "Ayrı ayrı",
                    ipucu: "Her fotoğraf ayrı görsel olur",
                  },
                  {
                    v: "birlestir",
                    ad: "Birleştir",
                    ipucu: "Fotoğraflar tek görselde birleşir",
                  },
                ]}
              />
            }
          >
            <Stack gap={2}>
              <Typography variant="body2" color="text.secondary">
                {birlestir
                  ? `Fotoğraflar tek görselde birleşir: her fotoğrafa ne alınacağını seç (en çok ${REFERENCE_LIMITS.birlestir}). Yüz hep seçili LoRA'dan gelir.`
                  : localizeReview("reviewedUi.0c19e22ad249")}
                {fazla &&
                  ` Fazla olan ${photos.length - enCok} fotoğraf kullanılmaz.`}
              </Typography>
              <ReferenceGrid
                birlestir={birlestir}
                enCok={enCok}
                acik={open}
                kullanilan={kullanilan}
                ekle={g.ekle}
              />
              {g.secYazi && (
                <Typography variant="caption">{g.secYazi}</Typography>
              )}
              <ReferenceMediaPicker kareEkle={g.kareEkle} videoAc={g.videoAc} />
              <Stack direction="row" gap={1}>
                <TextField
                  size="small"
                  fullWidth
                  type="url"
                  value={g.link}
                  placeholder={translateCatalog("ui.orPasteAnImageOrVideoLink")}
                  onChange={(e) => g.setLink(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      g.linkEkle(g.link);
                    }
                  }}
                  slotProps={{
                    htmlInput: { "aria-label": "Görsel ya da video linki" },
                  }}
                />
                <Button
                  size="small"
                  variant="outlined"
                  disabled={g.indiriyor}
                  onClick={() => g.linkEkle(g.link)}
                >
                  {g.indiriyor ? translateCatalog("ui.downloading") : "Ekle"}
                </Button>
              </Stack>
            </Stack>
          </ProductionCard>
          {!kisisiz && (
            <ProductionCard no={3} ust={catalogText("additional.d266c297b3af")} baslik={catalogText("additional.d8d76ef189fb")}>
              <Stack gap={2}>
                <Box>
                  <Label>
                    {translateCatalog("ui.appearanceUseTheseBodyAndHairDetailsIn")}
                  </Label>
                  <Stack direction="row" gap={0.75} flexWrap="wrap">
                    {[
                      {
                        ad: "",
                        metin: "Vücudu yalnız LoRA belirler",
                        emoji: "",
                      },
                      ...fizikler,
                    ].map((h) => (
                      <ChoiceChip
                        key={h.ad || "_"}
                        label={`${h.emoji ? h.emoji + " " : ""}${h.ad || catalogText("additional.04df23736392")}`}
                        secili={selectedFizik === h.ad}
                        title={h.metin}
                        onClick={() =>
                          update((x) => {
                            x.foto_fizik = h.ad;
                          })
                        }
                      />
                    ))}
                  </Stack>
                </Box>
                <Box>
                  <Label>{translateCatalog("ui.hair")}</Label>
                  <Stack direction="row" gap={0.75} flexWrap="wrap">
                    {PHOTO_HAIR_OPTIONS.map(([k, name, ip]) => (
                      <ChoiceChip
                        key={k}
                        label={name}
                        secili={k === getHairMode(t)}
                        title={ip}
                        onClick={() =>
                          update((x) => {
                            x.foto_sac = k;
                          })
                        }
                      />
                    ))}
                  </Stack>
                </Box>
              </Stack>
            </ProductionCard>
          )}
          <ReferenceLoras
            no={kisisiz ? 3 : 4}
            liste={list}
            kisiDosya={selectLora?.dosya}
          />
          <ReferencePrompts
            birlestir={birlestir}
            sonuclar={sonuclar}
            acik={open}
            loraAdi={kisisiz ? "" : kisiEtiketi}
            uretiyor={is.uretiyor}
            listeKaydet={is.listeKaydet}
            uret={is.uret}
            formaKoy={is.formaKoy}
          />
        </>
      }
      sag={
        <>
          <ProductionCard ust={catalogText("additional.b4ca250eb7e1")} baslik="Ek not">
            <LlmPrompt instructions={`${translateCatalog("llmPrompt.reflection")}\n\n${translateCatalog("llmPrompt.includeReference")}`} initialRequest={(t.foto_not as string) || ""} title={translateCatalog("llmPrompt.reflectionTitle")}
              onApply={p => update(x => { x.foto_mod = "birlestir"; x.foto_en = p; })} />
            <TextField
              multiline
              minRows={2}
              fullWidth
              value={(t.foto_not as string) || ""}
              onChange={(e) =>
                update((x) => {
                  x.foto_not = e.target.value;
                })
              }
              placeholder={translateCatalog("ui.optionalChangesEgMakeTheOutfitPinkOr")}
            />
            <Typography variant="caption" component="div" sx={{ mt: 1 }}>
              {translateCatalog("ui.framingPoseOutfitAndSettingComeFromThe")}
            </Typography>
          </ProductionCard>
          <Stack gap={1}>
            {fotoModels && (
              <TextField
                select
                size="small"
                label={translateCatalog("ui.modelForAnalyzingTheReference")}
                value={fotoLlm}
                disabled={is.yaziyor || is.direkt}
                onChange={(e) => update((x) => { x.foto_llm = e.target.value; })}
              >
                <MenuItem value="">{translateCatalog("ui.2dSetting")}</MenuItem>
                {fotoModels.map((model) => (
                  <MenuItem key={model.id} value={model.id} disabled={!model.var || !model.gorur}>
                    {model.id === "qwen" ? "Tembel · Qwen 9B" :
                      model.id === "qwen38h" ? "Bilge · Qwen 27B IQ2_M" : model.ad}
                  </MenuItem>
                ))}
              </TextField>
            )}
            <Button
              variant="contained"
              size="large"
              startIcon={<Zap size={16} />}
              disabled={is.direkt}
              onClick={is.direktUret}
              title={translateCatalog("ui.queuesTheJobImmediatelyWhenItRunsQwen")}
            >
              {translateCatalog("ui.generateNow")}
            </Button>
            <Button
              variant="outlined"
              size="large"
              startIcon={<PenLine size={16} />}
              disabled={is.yaziyor}
              onClick={is.promptYaz}
              title={translateCatalog("ui.previewAndEditThePromptFirst")}
            >
              {writeBtn}
            </Button>
            <Typography
              variant="mono"
              sx={{
                fontSize: 11.5,
                color: "text.secondary",
                textAlign: "center",
              }}
            >
              {is.durum ||
                [
                  "Krea2",
                  kisisiz ? "LoRA'sız" : kisiEtiketi,
                  photos.length
                    ? `${Math.min(photos.length, enCok)} foto`
                    : "foto yok",
                  birlestir ? "birleştir" : "ayrı ayrı",
                ].join(" · ")}
            </Typography>
          </Stack>
        </>
      }
    />
  );
}
