import { translateUi as catalogText } from "../../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Typography } from "@mui/material";
import { useState, type ReactNode } from "react";
import { api } from "../../../../api/client";
import { Stack } from "../../../../components/Stack";
import { showNotification, confirmAction } from "../../../../state/notifications";
import { useDraft } from "../../../../state/draft";
import { normalizeFolderPath, useTraining, type Photo, type PhotoSelection } from "./model";

type SecimDurum = {
  durum: string;
  asama?: string;
  log?: string[];
  sonuc: PhotoSelection[];
  eksik?: Record<string, number>;
  hata?: string;
};

// Deneysel otomatik secim: arka planda calisir, durumu yoklar; bitince liste secilenlere iner
export function TrainingSelection({
  acik: open,
  listeKoy: listSet,
  children,
}: {
  acik: boolean;
  listeKoy: (l: Photo[]) => void;
  children?: ReactNode;
}) {
  const { t: translateUi } = useTranslation();
  const { draft: t } = useDraft();
  const [selectStatus, setSelectStatus] = useState(""),
    [selectLog, setSelectLog] = useState<string[]>([]),
    [selectResult, setSelectResult] = useState<PhotoSelection[]>([]),
    [selectCalis, setSelectCalis] = useState(false);

  async function selectionStart() {
    const y = normalizeFolderPath((t.le_yol as string) || "");
    if (!y) return setSelectStatus("Önce fotoğraf klasörünü yaz.");
    try {
      const o = await api<{ durum?: string; asama?: string }>(
        "/api/lora_egitim/secim_durum",
      );
      if (o.durum === "calisiyor")
        return setSelectStatus("Seçim zaten çalışıyor: " + (o.asama || ""));
      if (
        o.durum === "bitti" &&
        !(await confirmAction(
          catalogText("additional.a17a859afa8d"),
          "Yeniden analiz",
        ))
      )
        return;
    } catch {
      /* durum okunamadi: devam */
    }
    setSelectStatus("Başlıyor...");
    try {
      await api("/api/lora_egitim/secim", { yol: y, gpu: !!t.le_gpu });
    } catch (e) {
      return setSelectStatus("Hata: " + (e as Error).message);
    }
    const timeout = async () => {
      const d = await api<SecimDurum>("/api/lora_egitim/secim_durum");
      if (d.log?.length) setSelectLog(d.log);
      setSelectCalis(d.durum === "calisiyor");
      if (d.durum === "calisiyor") {
        setSelectStatus(d.asama || "Çalışıyor...");
        setTimeout(timeout, 4000);
      } else if (d.durum === "bitti") {
        const selectedName = new Set(
          d.sonuc.filter((x) => x.durum === "secilen").map((x) => x.dosya),
        );
        let m = `Bitti: ${selectedName.size} seçildi, eksik kota: ${d.eksik && Object.keys(d.eksik).length ? JSON.stringify(d.eksik) : "yok"}`;
        setSelectResult(d.sonuc);
        const l = useTraining.getState().fotolar;
        if (l.some((f) => selectedName.has(f.dosya))) {
          const next = l.filter((f) => selectedName.has(f.dosya));
          listSet(next);
          m += ` · Liste ${l.length} fotodan ${next.length} seçilene indirildi; açıklamaları yazdırıp eğitebilirsin.`;
        }
        setSelectStatus(m);
      } else if (d.durum === "hata") setSelectStatus("Hata: " + d.hata);
    };
    timeout();
  }

  const iptal = async () => {
    try {
      await api("/api/lora_egitim/secim_iptal", {});
      setSelectStatus("Durduruluyor (mevcut fotoğraftan sonra)...");
    } catch (e) {
      showNotification((e as Error).message, true);
    }
  };

  const add = (x: PhotoSelection) => {
    if (x.durum !== "secilmedi") return;
    const l = useTraining.getState().fotolar;
    if (l.some((f) => f.dosya === x.dosya))
      return showNotification(`${x.dosya} zaten listede.`);
    listSet([...l, { dosya: x.dosya, aciklama: "" }]);
    showNotification(`${x.dosya} listeye eklendi.`);
  };

  return (
    <>
      <Stack direction="row" gap={1} alignItems="center" flexWrap="wrap">
        <Button
          size="small"
          variant="outlined"
          onClick={selectionStart}
          title={translateUi("ui.experimentalQwenScoresFramingAndQualityRemovesDuplicates")}
        >
          {translateUi("ui.automaticSelectionExperimental")}
        </Button>
        {selectCalis && (
          <Button size="small" color="error" variant="ghost" onClick={iptal}>
            Durdur
          </Button>
        )}
        {children}
        <Typography variant="caption">{selectStatus}</Typography>
      </Stack>
      {selectLog.length > 0 && (
        <Box
          component="pre"
          sx={{
            maxHeight: 160,
            overflow: "auto",
            fontSize: 11,
            whiteSpace: "pre-wrap",
            m: 0,
            color: "text.secondary",
          }}
        >
          {selectLog.join("\n")}
        </Box>
      )}
      {selectResult.length > 0 && (
        <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1 }}>
          {selectResult.map((x) => (
            <Box
              key={x.dosya}
              component="figure"
              title={
                x.durum === "secilmedi" ? translateUi("ui.clickToAddToTheList") : ""
              }
              onClick={() => add(x)}
              sx={{
                width: 120,
                m: 0,
                border: 3,
                borderColor:
                  x.durum === "secilen"
                    ? "var(--legacy-hex-2a2)"
                    : x.durum === "secilmedi"
                      ? "var(--legacy-hex-777)"
                      : "var(--legacy-hex-a22)",
                opacity: x.durum === "secilen" ? 1 : 0.6,
                cursor: x.durum === "secilmedi" ? "pointer" : "default",
              }}
            >
              <Box
                component="img"
                src={x.thumb}
                alt=""
                sx={{
                  width: "100%",
                  display: "block",
                  filter: open ? "none" : "blur(8px)",
                }}
              />
              <Typography
                variant="caption"
                component="figcaption"
                sx={{ fontSize: 11, display: "block", p: 0.5 }}
              >
                {x.dosya}
                <br />
                {x.kadraj} {x.kalite}
                <br />
                {x.neden}
              </Typography>
            </Box>
          ))}
        </Box>
      )}
    </>
  );
}
