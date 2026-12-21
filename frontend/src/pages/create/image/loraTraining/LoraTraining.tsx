import { translateUi as localizeReview } from "../../../../utils/translate";
import { translateUi as catalogText } from "../../../../utils/translate";
import { translateUi as translateCatalog } from "../../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Alert, Button, TextField, Typography } from "@mui/material";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../../../api/client";
import { ChoiceChip } from "../../../../components/ChoiceChip";
import { TwoColumnLayout, ProductionCard } from "../../components/ProductionCard";
import { Stack } from "../../../../components/Stack";
import { showNotification, confirmAction } from "../../../../state/notifications";
import { useStudioStatus } from "../../../../state/status";
import { useDraft } from "../../../../state/draft";
import { useUi } from "../../../../state/ui";
import { TrainingStatus } from "./TrainingStatus";
import { TrainingPhotoRow } from "./TrainingPhotoRow";
import { TrainingIdentity } from "./TrainingIdentity";
import { TrainingFolder } from "./TrainingFolder";
import { TrainingGuide } from "./TrainingGuide";
import { TrainingSelection } from "./TrainingSelection";
import {
  TRAINING_STEPS,
  trainingDescription,
  getTrainingThumbnailUrl,
  getTrainingEstimate,
  setTraining,
  formatClock,
  formatDuration,
  normalizeFolderPath,
  useTraining,
  type TrainingProgress,
  type Photo,
  type PhotoReview,
  type PhotoIssues,
  type Dictionary,
} from "./model";
import { useQwenMode } from "./useQwenMode";

export function LoraTraining() {
  useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const { fotolar: photos, yol: path, kontrol, yaziyor: writing } = useTraining();
  const open = useUi((s) => s.showMediaPreviews);
  const { qDurum: qStatus, tur: kind, durdur: stop } = useQwenMode(!!t.le_gpu);
  const [ed, setEd] = useState<TrainingProgress | null>(null),
    [parla, setParla] = useState<string | null>(null);
  const kontrolNo = useRef(0);
  const [stepMetni, setStepMetni] = useState(String(TRAINING_STEPS));
  const step = Number(stepMetni);
  const stepGecerli = Number.isSafeInteger(step) && step > 0;
  const name = ((t.le_ad as string) || "").trim().toLowerCase();
  const trigger = (
    ((t.le_tetik as string | undefined) ?? (name ? `${name} woman` : "")) ||
    ""
  ).trim();
  const aciklamalar = ((t.le_aciklama as Dictionary<string>) || {})[path] || {};
  const qSorun = ((t.le_qwen_sorun as Dictionary<PhotoIssues>) || {})[path] || {};
  const aciklamaWrite = (file: string, v: string) =>
    update((x) => {
      const a = ((x.le_aciklama as Dictionary<string>) ||= {});
      (a[path] ||= {})[file] = v;
    });
  const sorunWrite = (file: string, v: PhotoIssues) =>
    update((x) => {
      const a = ((x.le_qwen_sorun as Dictionary<PhotoIssues>) ||= {});
      (a[path] ||= {})[file] = v;
    });
  const ele = (f: Photo) =>
    !!(kontrol[f.dosya]?.ele || qSorun[f.dosya]?.sorunlar?.length);

  // bulanik / benzer / dusuk cozunurluk (sunucuda hizli, Qwen'siz); hicbir seyi kendiliginden cikarmaz
  const kontrolEt = useCallback(
    async (l = useTraining.getState().fotolar, y = useTraining.getState().yol) => {
      if (!l.length) return;
      const no = ++kontrolNo.current;
      try {
        const j = await api<{ fotolar: PhotoReview[] }>(
          "/api/lora_egitim/kontrol",
          { yol: y, dosyalar: l.map((f) => f.dosya) },
        );
        if (no === kontrolNo.current)
          setTraining({
            kontrol: Object.fromEntries(j.fotolar.map((r) => [r.dosya, r])),
          });
      } catch {
        /* eski sunucu: kontrol yok */
      }
    },
    [],
  );

  const folder = useCallback(
    async (sessiz = false, elemeSifirla = false) => {
      const y = normalizeFolderPath((useDraft.getState().draft.le_yol as string) || "");
      if (!y) {
        if (!sessiz) showNotification(catalogText("additional.5569e4a2f679"), true);
        return;
      }
      try {
        const j = await api<{ yol: string; fotolar: Photo[] }>(
          "/api/lora_egitim/klasor",
          { yol: y },
        );
        const elemeler = (useDraft.getState().draft.le_elenen as Record<string, string[]>)?.[j.yol] || [];
        const list = elemeSifirla ? j.fotolar : j.fotolar.filter((f) => !elemeler.includes(f.dosya));
        update((x) => {
          if (elemeSifirla && x.le_elenen) delete (x.le_elenen as Record<string, string[]>)[j.yol];
          x.le_yol = y;
          const a = ((x.le_aciklama as Dictionary<string>) ||= {}),
            k = (a[j.yol] ||= {});
          j.fotolar.forEach((f) => {
            if (k[f.dosya] == null && f.aciklama) k[f.dosya] = f.aciklama;
          }); // klasordeki .txt ilk kez
        });
        setTraining({ yol: j.yol, fotolar: list, kontrol: {} });
        kontrolEt(list, j.yol);
      } catch (e) {
        if (!sessiz)
          showNotification(
            e instanceof TypeError
              ? localizeReview("reviewedUi.e1c8c84b0d23")
              : (e as Error).message,
            true,
          );
      }
    },
    [update, kontrolEt],
  );

  const statusYenile = useCallback(async () => {
    try {
      setEd(await api<TrainingProgress>("/api/lora_egitim/durum"));
    } catch { /* SSE bağlantı kurunca günceller */ }
  }, []);
  useEffect(() => {
    const update = (e: Event) => setEd((e as CustomEvent<TrainingProgress>).detail);
    window.addEventListener("studio-lora-status", update);
    const fallback = window.setInterval(() => {
      if (!document.hidden && !useStudioStatus.getState().baglanti) void statusYenile();
    }, 10000);
    void statusYenile();
    if (!useTraining.getState().fotolar.length && useDraft.getState().draft.le_yol)
      folder(true);
    return () => {
      clearInterval(fallback);
      window.removeEventListener("studio-lora-status", update);
    };
  }, [statusYenile, folder]);
  const suruyor = ["hazirlaniyor", "calisiyor"].includes(ed?.durum ?? "");

  async function aciklamaQwen(hepsi: boolean) {
    if (!trigger)
      return showNotification(catalogText("additional.80a45d2a299c"), true);
    const queue = photos.filter(
      (f) => hepsi || !(aciklamalar[f.dosya] || "").trim(),
    );
    if (!queue.length) return showNotification(catalogText("additional.318fa429185e"));
    await kind(queue, "yazıyor", "Bitti; okuyup düzelt.", async (f, gpu) => {
      const j = await api<{ aciklama: string }>("/api/lora_egitim/aciklama", {
        yol: path,
        dosya: f.dosya,
        tetik: trigger,
        gpu,
        tur: t.le_tur || "kisi",
      });
      aciklamaWrite(f.dosya, j.aciklama);
    });
  }
  async function qwenKontrol() {
    let queue = photos.filter((f) => !qSorun[f.dosya]);
    if (!queue.length) {
      if (
        !(await confirmAction(
          catalogText("additional.19a50d18c580"),
          "Yeniden bak",
        ))
      )
        return;
      queue = [...photos];
    }
    await kind(
      queue,
      "kontrol ediyor",
      "Kontrol bitti; turuncu çerçeveli fotolara bak.",
      async (f, gpu) => {
        const j = await api<PhotoIssues>("/api/lora_egitim/sorun", {
          yol: path,
          dosya: f.dosya,
          gpu,
        });
        sorunWrite(f.dosya, { sorunlar: j.sorunlar, not: j.not });
      },
    );
  }
  async function start(uzerine = false): Promise<void> {
    if (!stepGecerli) return showNotification(catalogText("additional.338b8abd3e93"), true);
    if (!name) return showNotification(catalogText("additional.182dd66357c3"), true);
    if (photos.length < 3) return showNotification(catalogText("additional.dec2da5bc4a2"), true);
    const empty = photos.filter(
      (f) => !(aciklamalar[f.dosya] || "").trim(),
    ).length;
    if (!uzerine) {
      const sn = getTrainingEstimate(photos.length, step);
      const text =
        `${photos.length} fotoğrafla eğitilsin mi (${trainingDescription()} · ${step} adım)? Yaklaşık ${formatDuration(sn)} sürer, ~${formatClock(sn)}'de biter. ComfyUI kapanır, bekçi eğitim modunda RAM'i korur; bitene kadar başka iş başlamaz.` +
        (empty
          ? ` ${empty} fotoğrafın açıklaması boş, sadece "${trigger}" kullanılır.`
          : "");
      if (!(await confirmAction(text, catalogText("additional.2e5393ecd65a")))) return;
    }
    try {
      await api("/api/lora_egitim/baslat", {
        ad: name,
        tetik: trigger,
        yol: path,
        uzerine,
        adim: step,
        tur: t.le_tur || "kisi",
        fotolar: photos.map((f) => ({
          dosya: f.dosya,
          aciklama: aciklamalar[f.dosya] || "",
        })),
      });
      showNotification(catalogText("additional.aba7b6c38465"));
      statusYenile();
    } catch (e) {
      const m = (e as Error).message;
      if (
        !uzerine &&
        m.includes("zaten var") &&
        (await confirmAction(m + " Üzerine yazılsın mı?", catalogText("additional.575bb135d7b7")))
      )
        return start(true);
      showNotification(m, true);
    }
  }
  async function iptal() {
    if (
      !(await confirmAction(
        catalogText("additional.b95392d2a74c"),
        translateCatalog("ui.cancel4"),
        true,
      ))
    )
      return;
    try {
      await api("/api/lora_egitim/iptal", {});
      showNotification(catalogText("additional.18363eae43ba"));
      statusYenile();
    } catch (e) {
      showNotification((e as Error).message, true);
    }
  }
  const listSet = (l: Photo[]) => {
    const previous = useTraining.getState().fotolar;
    const remaining = new Set(l.map((f) => f.dosya));
    update((x) => {
      const elemeler = ((x.le_elenen as Record<string, string[]>) ||= {});
      const elenen = new Set(elemeler[path]);
      for (const f of previous) {
        if (!remaining.has(f.dosya)) elenen.add(f.dosya);
      }
      for (const file of remaining) elenen.delete(file);
      elemeler[path] = [...elenen];
    });
    setTraining({ fotolar: l, kontrol: {} });
    kontrolEt(l);
  };
  const git = (file: string) => {
    document
      .getElementById(`le-${file}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
    setParla(file);
    setTimeout(() => setParla(null), 1200);
  };
  const kucuk = (d: string) => getTrainingThumbnailUrl(path, d);

  // ozet ve uyarilar
  const n = photos.length;
  const warning =
    n && n < 15
      ? `${n} foto az: kişi zayıf öğrenilir ya da tek bir görünüm ezberlenir. ~40 foto önerilir.`
      : n && n < 25
        ? `${n} foto ile 1000 adım foto başına ${Math.round(step / n)} adım eder; ezber riski var (hep aynı poz/oda). ~40 foto önerilir.`
        : "";
  const result = photos.map((f) => kontrol[f.dosya]).filter(Boolean);
  const qBak = photos.filter((f) => qSorun[f.dosya]),
    qSorunlu = qBak.filter((f) => qSorun[f.dosya].sorunlar.length).length;
  const say = (s: string) =>
    result.filter((r) => r.etiketler.some((e) => e.startsWith(s))).length;
  const eleSay = photos.filter(ele).length,
    ben = result.filter((r) => r.grup).length,
    grup = new Set(result.map((r) => r.grup).filter(Boolean)).size;
  const segment = [
    say("bulanık") && `${say("bulanık")} bulanık olabilir`,
    ben && `${ben} foto ${grup} benzer grupta (aynı renkle gösterildi)`,
    say("düşük") && `${say("düşük")} düşük çözünürlük`,
  ].filter(Boolean);
  const kOzet = [
    result.length &&
      (segment.length
        ? `Foto kontrolü: ${segment.join(", ")}.`
        : "Foto kontrolü: bulanık ya da birbirinin kopyası foto yok."),
    qBak.length &&
      `Qwen ${qBak.length}/${n} fotoya baktı: ${qSorunlu ? `${qSorunlu} fotoda sorun` : "sorun yok"}.`,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <TwoColumnLayout
      sol={
        <>
          <ProductionCard
            no={1}
            ust="Kimlik"
            baslik={catalogText("additional.1e35e041cce9")}
            sag={
              <Typography
                variant="mono"
                color="text.secondary"
                sx={{ fontSize: 11.5 }}
              >
                Krea2 · musubi
              </Typography>
            }
          >
            <Stack gap={2}>
              <Typography variant="body2" color="text.secondary">
                {translateCatalog("ui.trainALoraFromSomeonesPhotosThenUse")}
              </Typography>
              <TrainingIdentity tetik={trigger} />
              <TrainingFolder getir={() => folder()} />
              {warning && <Alert severity="warning">{warning}</Alert>}
            </Stack>
          </ProductionCard>
          <ProductionCard no={2} ust="Veri" baslik={n ? `${n} fotoğraf` : catalogText("additional.7db4ad9e1bd9")}>
            <Stack gap={2}>
              <TrainingSelection acik={open} listeKoy={listSet}>
                {n > 0 && (
                  <Button
                    size="small"
                    color="error"
                    variant="ghost"
                    onClick={() => listSet([])}
                  >
                    {translateCatalog("ui.removeAll")}
                  </Button>
                )}
                {!!(t.le_elenen as Record<string, string[]>)?.[path]?.length && (
                  <Button size="small" variant="ghost" onClick={() => folder(false, true)}>
                    Elenenleri geri al
                  </Button>
                )}
              </TrainingSelection>
              {kOzet && (
                <Stack direction="row" gap={1} alignItems="center">
                  <Typography variant="body2" sx={{ flex: 1 }}>
                    {kOzet}
                  </Typography>
                  {eleSay > 0 && (
                    <Button
                      size="small"
                      color="error"
                      variant="ghost"
                      onClick={async () => {
                        const e = photos.filter(ele);
                        if (
                          await confirmAction(
                            `${e.length} fotoğraf eğitimden çıkarılsın mı? (${e.map((f) => f.dosya).join(", ")}) Klasördeki dosyalar silinmez.`,
                            translateCatalog("ui.remove2"),
                          )
                        )
                          listSet(photos.filter((f) => !e.includes(f)));
                      }}
                    >
                      Elenebilecek {eleSay}{' '}{translateCatalog("ui.removePhoto")}
                    </Button>
                  )}
                </Stack>
              )}
              <Stack gap={1}>
                {photos.map((f) => (
                  <TrainingPhotoRow
                    key={f.dosya}
                    f={f}
                    k={kontrol[f.dosya]}
                    q={qSorun[f.dosya]}
                    ele={ele(f)}
                    parla={parla === f.dosya}
                    acik={open}
                    tetik={trigger}
                    aciklama={aciklamalar[f.dosya] || ""}
                    kucuk={kucuk}
                    onAciklama={(v) => aciklamaWrite(f.dosya, v)}
                    onCikar={() => listSet(photos.filter((x) => x !== f))}
                    onGit={git}
                  />
                ))}
              </Stack>
              <Typography variant="caption">
                {translateCatalog("ui.aPersonsCaptionStartsWithTheTriggerWord")}
              </Typography>
            </Stack>
          </ProductionCard>
        </>
      }
      sag={
        <>
          <TrainingGuide />
          {n > 0 && (
            <ProductionCard no={3} ust={catalogText("additional.6f80065c740d")} baslik={catalogText("additional.1eca72ccac99")}>
              <Stack gap={1.25}>
                <Stack
                  direction="row"
                  gap={0.5}
                  title={translateCatalog("ui.cpuComfyuiStaysOpenAbout2060SPer")}
                >
                  <ChoiceChip
                    label={translateCatalog("ui.cpu")}
                    secili={!t.le_gpu}
                    disabled={writing}
                    onClick={() =>
                      update((x) => {
                        x.le_gpu = false;
                      })
                    }
                  />
                  <ChoiceChip
                    label="GPU"
                    secili={!!t.le_gpu}
                    disabled={writing}
                    onClick={() =>
                      update((x) => {
                        x.le_gpu = true;
                      })
                    }
                  />
                </Stack>
                <Button
                  size="small"
                  variant="outlined"
                  disabled={writing || suruyor}
                  onClick={qwenKontrol}
                  title={translateCatalog("ui.qwenFlagsObscuredOrSmallFacesOtherPeople")}
                >
                  Qwen ile kontrol et
                </Button>
                <Button
                  size="small"
                  variant="outlined"
                  disabled={writing || suruyor}
                  onClick={() => aciklamaQwen(false)}
                  title={translateCatalog("ui.qwenCaptionsOutfitPoseSettingAndLightingSo")}
                >
                  {translateCatalog("ui.fillMissingCaptionsWithQwen")}
                </Button>
                <Button
                  size="small"
                  variant="ghost"
                  disabled={writing || suruyor}
                  onClick={async () => {
                    if (
                      await confirmAction(
                        catalogText("additional.98525209f491"),
                        "Yeniden yaz",
                      )
                    )
                      aciklamaQwen(true);
                  }}
                >
                  Hepsini yeniden yaz
                </Button>
                {writing && (
                  <Button
                    size="small"
                    color="error"
                    variant="ghost"
                    onClick={stop}
                  >
                    Durdur
                  </Button>
                )}
                <Typography variant="caption">{qStatus}</Typography>
              </Stack>
            </ProductionCard>
          )}
          <TextField
            label={translateCatalog("ui.trainingSteps")}
            type="number"
            size="small"
            value={stepMetni}
            onChange={(e) => setStepMetni(e.target.value)}
            slotProps={{ htmlInput: { min: 1, step: 1 } }}
            error={!stepGecerli}
            disabled={suruyor}
          />
          <Button
            variant="contained"
            size="large"
            disabled={suruyor || writing || !stepGecerli}
            onClick={() => start()}
          >
            {translateCatalog("ui.startTraining")}
          </Button>
          <Typography variant="caption">
            {n && stepGecerli
              ? `${n} foto · ${step} adım · toplam ~${formatDuration(getTrainingEstimate(n, step))}, şimdi başlarsa ~${formatClock(getTrainingEstimate(n, step))}'de biter`
              : ""}
          </Typography>
          {ed?.durum && <TrainingStatus ed={ed} suruyor={suruyor} onIptal={iptal} />}
        </>
      }
    />
  );
}
