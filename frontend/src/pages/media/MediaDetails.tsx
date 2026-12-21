import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { IMAGE_MODEL_NAMES, MODEL_NAMES } from "../../lib/constants";

// goruntuleyici.js detayHtml: ciktinin nasil yapildigi (metinler eskiyle ayni)
const MODEL_LABELS: Record<string, string> = {
  wan: "Wan 2.2 (workflow'daki)",
  acik: "Wan 2.2 + sansürsüz LightX2V LoRA",
  ltx: "LTX-2.5 distilled",
  ltx_acik: "LTX-2.5 Extreme Uncensored",
  ltx_hareket: "LTX-2.5 distilled + Motion Control (iz)",
  ltx2_thrust: "LTX-2 19b distilled + SexThrust LoRA 0.95",
  ltx2_thrust2: "LTX-2 19b distilled + SexThrust 0.7, iki aşama",
  h3: "MiniMax H3 (sesli)",
};
type B = [string, unknown, boolean?];
const lora = (l: any[] | undefined, oto = false) =>
  (l || [])
    .map((x) => `${x.ad} ${x.guc}${oto && x.oto ? " (otomatik)" : ""}`)
    .join(" · ");

function bolumler(d: any): B[] {
  const t = d.tur;
  if (t === "zincir")
    return [
      ["Model", MODEL_LABELS[d.model] || MODEL_NAMES[d.model] || d.model],
      [
        catalogText("reviewedLabels.settings"),
        `${d.parcalar.length} parça · toplam ${d.sureler.reduce((a: number, b: number) => a + b, 0)} sn · ${d.mp} MP · renk eşitleme ${d.renk}${d.netlik ? ` · netlik ${d.netlik}` : ""}${d.seed ? ` · seed ${d.seed}` : ""}`,
        true,
      ],
      [catalogText("reviewedLabels.extraLoras"), lora(d.loralar), true],
      [catalogText("reviewedLabels.yourText"), d.hikaye],
      [catalogText("reviewedLabels.fixedPrompt"), d.sabit],
      ...d.parcalar.map((p: any, i: number): B => [
        catalogText("additional.t7a118a890788", { v0: (i + 1) }),
        p.tr && p.tr !== p.en ? `${p.tr}\n\n→ ${p.en}` : p.en,
      ]),
    ];
  if (t === "duzenle")
    return [
      [
        catalogText("reviewedLabels.operation"),
        d.yuklendi
          ? `Dışarıdan yüklendi (${d.yuklendi}); metinden görsel gibi işlenir`
          : d.boyut
            ? `Metinden görsel (${d.boyut})`
            : "Görsel düzenleme",
      ],
      ["Model", IMAGE_MODEL_NAMES[d.model] || d.model],
      [
        catalogText("reviewedLabels.settings"),
        [
          d.guc != null && `güç (denoise) ${d.guc}`,
          d.seed != null && `seed ${d.seed}`,
          d.sure_sn && `${d.sure_sn} sn sürdü`,
        ]
          .filter(Boolean)
          .join(" · "),
        true,
      ],
      [catalogText("reviewedLabels.extraLoras"), lora(d.loralar, true), true],
      [catalogText("reviewedLabels.yourText"), d.tr],
      [catalogText("reviewedLabels.modelPrompt"), d.en],
    ];
  if (t === "ses")
    return [
      [
        catalogText("reviewedLabels.operation"),
        d.model === "h3"
          ? "Videoya MiniMax H3 ile ses"
          : (d.model || "").startsWith("ltx")
            ? `Videoya ${d.model === "ltx_acik" ? "LTX açık" : "LTX"} ile ses`
            : `Videoya ${d.model === "mmaudio_nsfw" ? "MMAudio NSFW" : "MMAudio"} ile ses (${d.adim} adım)`,
      ],
      [catalogText("reviewedLabels.sourceVideo"), d.kaynak, true],
      [catalogText("reviewedLabels.audioPrompt"), d.tarif || "(boş, model seçti)"],
    ];
  if (t === "ltx")
    return [
      [catalogText("reviewedLabels.operation"), `LTX-2.5 sesli video (${MODEL_NAMES[d.model] || d.model})`],
      [
        catalogText("reviewedLabels.settings"),
        [
          `${d.sn} sn`,
          d.kisa ? `kısa kenar ${d.kisa}` : `${d.mp} MP`,
          `seed ${d.seed}`,
          d.izler &&
            `${d.izler.izler.length} iz · iz gücü ${d.lora_guc} · ilk kare ${d.i2v}`,
          d.sure_sn && `${d.sure_sn} sn sürdü`,
        ]
          .filter(Boolean)
          .join(" · "),
        true,
      ],
      [catalogText("reviewedLabels.modelPromptShort"), d.en],
      [catalogText("reviewedLabels.guideVideo"), d.iz_video, true],
    ];
  if (t === "animate")
    return [
      [catalogText("reviewedLabels.operation"), "Wan Animate 2 ile hareket aktarma"],
      [catalogText("reviewedLabels.motionVideo"), d.kaynak, true],
      [catalogText("reviewedLabels.description"), d.tarif || catalogText("reviewedLabels.empty")],
    ];
  if (t === "buyut")
    return [
      [catalogText("reviewedLabels.operation"), "2× büyütme (UltraSharp V2)"],
      [catalogText("reviewedLabels.source"), d.kaynak, true],
    ];
  if (t === "sbs")
    return [
      [catalogText("reviewedLabels.operation"), "3D VR, Full SBS (iw3, Distill Any S derinlik)"],
      [catalogText("reviewedLabels.source"), d.kaynak, true],
    ];
  if (t === "gercekci")
    return [
      [catalogText("reviewedLabels.operation"), `Gerçekçileştirme (Krea, ${d.seviye})`],
      [catalogText("reviewedLabels.source"), d.kaynak, true],
      [catalogText("reviewedLabels.settings"), d.sure_sn ? `${d.sure_sn} sn sürdü` : "", true],
      [catalogText("reviewedLabels.kreaPrompt"), d.en || "(boş, sadece foto ön eki)"],
    ];
  if (t === "video_elif")
    return [
      [
        catalogText("reviewedLabels.operation"),
        `Videodan senaryo (Qwen)${d.aralik ? ` · kaynak ${d.aralik[0].toFixed(1)}–${d.aralik[1].toFixed(1)} sn` : ""}`,
      ],
      [
        catalogText("reviewedLabels.settings"),
        [
          `${d.parcalar.length} klip × ${d.parca_sn} sn`,
          d.lora?.ad && `${d.lora.ad} ${d.lora.guc}`,
          d.sure_sn && `${d.sure_sn} sn sürdü`,
        ]
          .filter(Boolean)
          .join(" · "),
        true,
      ],
      [catalogText("reviewedLabels.yourNote"), d.not],
      [catalogText("reviewedLabels.fixedPrompt"), d.sabit],
      ...d.parcalar.map((p: string, i: number): B => [`Klip ${i + 1}`, p]),
    ];
  if (t === "comfy")
    return d.dugumler.map((n: any): B => [
      n.dugum,
      [
        Object.entries(n.ayarlar)
          .map(([k, v]) => `${k}: ${v}`)
          .join(" · "),
        ...n.metin,
      ]
        .filter(Boolean)
        .join("\n\n"),
    ]);
  return [];
}

export function MediaDetails({ d }: { d: any }) {
  const { t: translateUi } = useTranslation();
  const b = bolumler(d).filter(([, v]) => v || v === 0);
  if (!b.length)
    return (
      <Typography variant="body2">
        {translateUi("ui.noGenerationDetailsWereSavedForThisFile")}
      </Typography>
    );
  return (
    <Box>
      {d.tur === "comfy" && (
        <Typography variant="body2" sx={{ mb: 2 }}>
          {translateUi("ui.madeInComfyuiDetailsFromTheEmbeddedWorkflow")}
        </Typography>
      )}
      {b.map(([title, v, kod], i) => (
        <Box key={i} sx={{ mb: 2.5 }}>
          <Typography variant="label" component="div" sx={{ mb: 0.75 }}>
            {title}
          </Typography>
          <Typography
            sx={{
              fontSize: 13,
              lineHeight: 1.55,
              whiteSpace: "pre-wrap",
              color: "text.secondary",
              ...(kod ? { typography: "mono", fontSize: 12 } : {}),
            }}
          >
            {String(v)}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
