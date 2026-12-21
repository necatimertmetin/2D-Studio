import { translateUi as catalogText } from "../../../../utils/translate";
import { useTranslation } from "react-i18next";
// TwoD cevabının parçaları: adımlar, yazdığı prompt taslakları, web sonuçları
import { Box, Button, Typography } from "@mui/material";
import { Film, Image as ImageIcon, Pencil, Copy, Check, Code2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Stack } from "../../../../components/Stack";
import { font } from "../../../../theme/fonts";
import type { Draft, WebResult } from "../../types";
import { stepKind } from "../../utils/text";
import { keyByContent } from "../../../../lib/keys";
import { useCopy } from "../../../../lib/useCopy";
import { fillComposer, pollTwoD } from "../../store/useTwoDStore";
import { queueDraft } from "../../api";
import { showNotification } from "../../../../state/notifications";
import { hostName, isWebUrl } from "../../utils/web";
import { ImageGallery, useOpenImage } from "./ImageResults";

const TWO_D_PHOTO = "/images/2D-chat-avatar-v2.webp";

// TwoD'nın fotoğrafı; yüklenemezse "2D" yazisi
export function TwoDAvatar({ size = 26 }: Readonly<{ size?: number }>) {
  const [failed, setFailed] = useState(false);
  if (!failed) {
    return (
      <Box
        component="img"
        src={TWO_D_PHOTO}
        alt="2D"
        onError={() => setFailed(true)}
        sx={{ width: size * 1.5, height: size * 1.5, flexShrink: 0, objectFit: "contain" }}
      />
    );
  }

  return (
    <Box
      sx={{
        width: size,
        height: size,
        flexShrink: 0,
        borderRadius: "50%",
        bgcolor: "accentSoft",
        color: "primary.main",
        display: "grid",
        placeItems: "center",
        fontFamily: font.display,
        fontWeight: 700,
        fontSize: size * 0.5,
      }}
    >
      2D
    </Box>
  );
}

// TwoD'nın cevap satırı: solda fotoğrafı, sağda içerik
export function TwoDReply({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <Stack direction="row" gap={1.25} alignItems="flex-start">
      <TwoDAvatar size={34} />
      <Box sx={{ flex: 1, minWidth: 0 }}>{children}</Box>
    </Stack>
  );
}

const STEP_COLORS = {
  thought: "text.secondary",
  error: "error.main",
  job: "success.main",
  normal: "text.primary",
};

export const stepListStyle = {
  m: 0,
  pl: 2.5,
  display: "flex",
  flexDirection: "column",
  gap: 0.5,
} as const;

export function StepItem({ step }: Readonly<{ step: string }>) {
  const kind = stepKind(step);

  return (
    <Box
      component="li"
      sx={{
        fontSize: 12.5,
        lineHeight: 1.5,
        color: STEP_COLORS[kind],
        fontStyle: kind === "thought" ? "italic" : undefined,
      }}
    >
      {step.replace(/^💭\s*/, "")}
    </Box>
  );
}

// Düşünceler katlı durur; yapılan işler (sıraya eklenenler) her zaman görünür
export function StepSummary({ steps }: Readonly<{ steps?: string[] }>) {
  if (!steps?.length) return null;

  const jobs = steps.filter((step) => stepKind(step) === "job");
  let title = `${steps.length} adım`;
  if (jobs.length > 0) title += ` · ${jobs.length} işlem`;

  return (
    <Stack gap={0.75} sx={{ mb: 1 }}>
      <details>
        <summary>{title}</summary>
        <Box component="ol" sx={stepListStyle}>
          {keyByContent(steps, (step) => step).map(({ item, key }) => (
            <StepItem key={key} step={item} />
          ))}
        </Box>
      </details>

      {jobs.length > 0 && (
        <Box component="ol" sx={stepListStyle}>
          {keyByContent(jobs, (step) => step).map(({ item, key }) => (
            <StepItem key={key} step={item} />
          ))}
        </Box>
      )}
    </Stack>
  );
}

// TwoD'ya yazmadan taslağı sıraya koyar; aynı kartta ikinci kez basılmasın diye "Sırada" olur
function QueueButton({ draft, queued, stale, onQueued }: Readonly<{ draft: Draft; queued: boolean; stale: boolean; onQueued: () => void }>) {
  const { t: translateUi } = useTranslation();
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");

  const queue = async () => {
    setState("busy");
    try {
      await queueDraft(draft.id, draft.version);
      setState("done");
      onQueued();
      pollTwoD();
    } catch (error) {
      setState("idle");
      showNotification((error as Error).message, true);
    }
  };

  return (
    <Button
      size="small"
      variant="ghost"
      disabled={queued || stale || state !== "idle"}
      onClick={queue}
    >
      {queued || state === "done" ? catalogText("additional.f315a22cb602") : stale ? translateUi("ui.previousVersion") : state === "busy" ? translateUi("ui.transferring") : catalogText("additional.2f9e9906b5ad")}
    </Button>
  );
}

function draftLabel(draft: Draft) {
  const aspect = draft.aspect;
  return [
    draft.model,
    draft.title || `v ${draft.version}`,
    draft.person_lora,
    ...(draft.extra_loras?.map(lora => lora.strength == null ? lora.name : `${lora.name} (${lora.strength})`) ?? []),
    draft.regional && (draft.regional.direction === "vertical" ? "Üst üste" : "Yan yana"),
    draft.regional?.boundaries?.map((n) => `%${n}`).join(" / "),
    aspect,
  ]
    .filter(Boolean)
    .join(" · ");
}

// Tam prompt yalnızca taslak detay penceresinde gösterilir.
export function DraftCard({ draft, queued, stale, onQueued, onEdit }: { draft: Draft; queued: boolean; stale: boolean; onQueued: () => void; onEdit: () => void }) {
  const { t: translateUi } = useTranslation();
  const prompt = [draft.prompt, ...(draft.regional?.regions.map(region => `${region.person_lora}\n${region.prompt}`) ?? [])].join("\n\n");
  const [raw, setRaw] = useState(false);
  const { copied, copy } = useCopy(prompt);
  const video = draft.model === "h3";
  const fields = /^(integrated_multimodal_description|overall_soundscape|non_diegetic_music):\s*/gm;
  const parts = prompt.split(/(?=── Parça \d+ ──)/).filter(p => p.trim());
  const labels: Record<string, string> = {
    integrated_multimodal_description: "Visual direction",
    overall_soundscape: "Soundscape",
    non_diegetic_music: "Music",
  };
  return (
    <Box className="cl-draft">
      <Stack direction="row" alignItems="center" gap={1.25} className="cl-draft-heading">
        {video ? <Film size={20} /> : draft.audio_kind ? <span>♫</span> : <ImageIcon size={20} />}
        <Stack gap={0.25} sx={{ minWidth: 0 }}>
          <Typography className="cl-draft-title">{video ? "Motion Draft" : draft.audio_kind === "sound" ? translateUi("ui.audioDraft") : draft.audio_kind === "song" ? translateUi("ui.songDraft") : draft.audio_kind === "instrumental" ? translateUi("ui.instrumentalDraft") : "Image Draft"}</Typography>
          <Typography sx={{ fontSize: 13, color: "text.secondary" }}>{draftLabel(draft)}</Typography>
        </Stack>
      </Stack>
      <Stack gap={2} className="cl-draft-body">
        {video && !raw ? parts.map((part, i) => {
          const matches = [...part.matchAll(fields)];
          if (!matches.length) return <Typography key={i} className="cl-draft-text">{part}</Typography>;
          return <Stack key={i} gap={1.5}>
            {matches.map((match, j) => {
              const value = part.slice(match.index! + match[0].length, matches[j + 1]?.index ?? part.length).trim().replace(/^\[Shot 1\]\s*/, "");
              if (match[1] === "non_diegetic_music" && /^N\/A$/i.test(value)) return null;
              return <Stack key={j} gap={0.75}>
                <Typography className="cl-draft-label">{match[1] === "integrated_multimodal_description" ? `Scene ${String(i + 1).padStart(2, "0")} · ` : ""}{labels[match[1]]}</Typography>
                <Typography className="cl-draft-text">{value}</Typography>
              </Stack>;
            })}
          </Stack>;
        }) : <Typography className="cl-draft-text">{prompt}</Typography>}
        {draft.lyrics && <Typography className="cl-draft-text" sx={{ whiteSpace: "pre-wrap" }}>{draft.lyrics}</Typography>}
      </Stack>
      <Stack direction="row" alignItems="center" gap={0.5} className="cl-draft-footer">
        <Button variant="ghost" title={translateUi("ui.edit")} aria-label={translateUi("ui.edit")} disabled={stale} onClick={() => { onEdit(); fillComposer(`${draft.id} taslağında şunu değiştir: `); }}><Pencil size={17} /></Button>
        <Button variant="ghost" title="Kopyala" aria-label="Kopyala" onClick={copy}>{copied ? <Check size={17} /> : <Copy size={17} />}</Button>
        {video && <Button variant="ghost" title={raw ? translateUi("ui.readingView") : "Ham prompt"} aria-label="Ham prompt" aria-pressed={raw} onClick={() => setRaw(!raw)}><Code2 size={18} /></Button>}
        <Box sx={{ flex: 1 }} />
        {draft.audio_kind !== "sound" && <QueueButton draft={draft} queued={queued} stale={stale} onQueued={onQueued} />}
      </Stack>
    </Box>
  );
}

// Görselli sonuçlar galeri olarak, görselsizler bağlantı kartı olarak gösterilir
const NONE_PLACED = new Set<number>();

export function WebResults({
  results = [],
  placed = NONE_PLACED,
}: Readonly<{
  results?: WebResult[];
  // Cevabın içine yerleştirilmiş görsellerin numaraları; galeride tekrar çıkmaz
  placed?: Set<number>;
}>) {
  const openImage = useOpenImage(results);
  const hasImages = results.some((r) => isWebUrl(r.image));
  const links = results
    .filter((r) => isWebUrl(r.url) && !isWebUrl(r.image))
    .slice(0, 6);

  return (
    <>
      {hasImages && (
        <ImageGallery results={results} skip={placed} onOpen={openImage} />
      )}
      <LinkResults results={links} />
    </>
  );
}

function LinkResults({ results: links }: Readonly<{ results: WebResult[] }>) {
  if (links.length === 0) return null;

  return (
    <Box
      sx={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))",
        gap: 1,
        mt: 1.5,
      }}
    >
      {keyByContent(links, (r) => r.url ?? "").map(({ item: result, key }) => (
        <Box
          key={key}
          component="a"
          href={result.url}
          target="_blank"
          rel="noopener noreferrer"
          sx={{
            display: "flex",
            flexDirection: "column",
            gap: 0.5,
            p: 1.25,
            borderRadius: "8px",
            border: 1,
            borderColor: "divider",
            bgcolor: "surface.s2",
            color: "text.primary",
            textDecoration: "none",
            "&:hover": { borderColor: "primary.main" },
          }}
        >
          <Typography sx={{ fontSize: 12, fontWeight: 600, lineHeight: 1.3 }}>
            {result.title || result.url}
          </Typography>
          <Typography
            sx={{
              fontSize: 11,
              color: "text.secondary",
              lineHeight: 1.35,
              display: "-webkit-box",
              WebkitLineClamp: 3,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
            }}
          >
            {result.snippet || hostName(result.url ?? "")}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}

