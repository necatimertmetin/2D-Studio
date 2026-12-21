import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { useUi } from "../../../../state/ui";

// lora-egitim.js LE_REHBER ve LE_ORNEKLER (zincir_ornek\lora, kurgusal karakter)
const LE_ORNEKLER: [string, string, string][] = [
  [
    "yakin_on",
    "Yakın · önden",
    "Close-up portrait from the front, calm neutral expression, simple white t-shirt, plain background.",
  ],
  [
    "yakin_34",
    "Yakın · 3/4",
    "Close-up portrait in right three-quarter view, soft smile, burgundy ribbed top, golden hour.",
  ],
  [
    "yakin_profil",
    "Yakın · profil",
    "Close-up of her face in full right side profile, black turtleneck, dark studio, side light.",
  ],
  [
    "bel_mutfak",
    "Bel üstü",
    "Medium shot from the waist up, stands in a modern kitchen holding a coffee mug, grey long-sleeve top, morning light.",
  ],
  [
    "bel_ofis",
    "Bel üstü · oturan",
    "Medium shot from the waist up, sits at a desk with a laptop, white button-up shirt, office.",
  ],
  [
    "boy_sokak",
    "Tam boy · üstten",
    "Full body shot from slightly above, city sidewalk, black mini skirt and white t-shirt, daytime.",
  ],
  [
    "boy_park",
    "Tam boy · alttan",
    "Full body low angle shot, green park, sleeveless summer dress, sunny day.",
  ],
];

export function TrainingGuide() {
  const { t: translateUi } = useTranslation();
  const open = useUi((s) => s.showMediaPreviews);
  return (
    <Box
      component="details"
      sx={{
        "& summary": { cursor: "pointer", fontWeight: 600 },
        "& li": { mb: 1 },
        fontSize: 14,
        color: "text.secondary",
      }}
    >
      <summary>{translateUi("ui.tipsForTrainingAGoodLora")}</summary>
      <ol>
        <li>
          <b>{translateUi("ui.startWithGoodPhotos")}</b>{' '}{translateUi("ui.aimForAbout40SharpImagesIdeallyAbove")}
        </li>
        <li>
          <b>{translateUi("ui.captions")}</b>{' '}{translateUi("ui.leaveOutTheFaceHairAndBodyThe")}
        </li>
        <li>
          <b>Ayarlar sabit:</b>{' '}{translateUi("ui.settings768PxRank321000StepsKrea2")}
        </li>
        <li>
          <b>{translateUi("ui.whenUsingTheLora")}</b>{' '}{translateUi("ui.useUncensoredKrea2AndLoraStrength10Start")}
        </li>
      </ol>
      <Typography variant="label" component="div" sx={{ mb: 1 }}>
        {translateUi("ui.sampleSetWithCaptionsFictionalCharacter")}
      </Typography>
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(130px, 1fr))",
          gap: 1,
        }}
      >
        {LE_ORNEKLER.map(([d, kind, a]) => (
          <Box key={d} component="figure" sx={{ m: 0 }}>
            <Box
              component="img"
              src={`/ornek/lora/${d}.jpg`}
              alt={kind}
              loading="lazy"
              sx={{
                width: "100%",
                borderRadius: 1,
                filter: open ? "none" : "blur(12px)",
              }}
            />
            <Typography variant="caption" component="figcaption">
              <b>{kind}</b> {a}
            </Typography>
          </Box>
        ))}
      </Box>
      <Typography variant="caption" component="div" sx={{ mt: 1 }}>
        {translateUi("ui.useTheSamePersonWithVariedFramingAngles")}
      </Typography>
    </Box>
  );
}
