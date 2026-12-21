import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Chip, Typography } from "@mui/material";
import { useEffect, useState } from "react";
import { releaseQueuedJob, fetchWorkflowDefaults } from "../../../api/endpoints";
import { Panel } from "../components/ProductionPanel";
import { Stack } from "../../../components/Stack";
import { refreshStatus } from "../../../state/status";
import { useDraft } from "../../../state/draft";
import { getSegments } from "./shared";
import { PromptCard, type CardKey } from "./PromptCard";

export function VideoSegments({ hazir: ready, sadeceDuzenleme: sadeceEdit = false }: { hazir: boolean; sadeceDuzenleme?: boolean }) {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const [open, setOpen] = useState<CardKey | null>(null);
  const [wf, setWf] = useState<string | null>(null);
  useEffect(() => {
    if (open !== "sabit" || wf !== null) return;
    fetchWorkflowDefaults()
      .then((r) => setWf(r.sabit || ""))
      .catch(() => setWf(""));
  }, [open, wf]);

  const count = t.parca_sayisi;
  const readyCount = (t.hazir as { adet?: number } | null)?.adet;
  const farkli = readyCount !== undefined && readyCount !== count;
  const kart = (k: CardKey) => (
    <PromptCard
      k={k}
      acik={open === k}
      onAc={() => setOpen(k)}
      onKapat={() => setOpen(null)}
      wf={wf ?? ""}
    />
  );
  const duzenlendi = (k: CardKey) =>
    (k === "sabit" ? t.sabitElle : getSegments(t)[k]?.elle) ? (
      <Chip size="small" label={translateUi("ui.edited")} variant="outlined" />
    ) : null;

  return (
    <Stack gap={2} sx={{ mt: 2 }}>
      {!!t.duzenlenen && (
        <Stack
          direction="row"
          alignItems="center"
          gap={1}
          sx={{
            p: 1.5,
            borderRadius: "8px",
            bgcolor: "var(--legacy-rgb-rgba-224-160-80-p1)",
            color: "warning.main",
          }}
        >
          <Typography sx={{ flex: 1, fontSize: 13 }}>
            {translateUi("ui.youAreEditingAQueuedJobSelectStart")}
          </Typography>
          <Button
            size="small"
            variant="ghost"
            onClick={async () => {
              try {
                await releaseQueuedJob(t.duzenlenen as number);
              } catch {
                /* */
              }
              update((x) => {
                x.duzenlenen = null;
              });
              refreshStatus();
            }}
          >
            {translateUi("ui.stopEditing")}
          </Button>
        </Stack>
      )}
      {!sadeceEdit && <Panel sx={{ p: 2 }}>
        <Stack direction="row" alignItems="center" gap={1} sx={{ mb: 1 }}>
          <Typography variant="label" sx={{ flex: 1 }}>
            {translateUi("ui.sharedPromptEverySegment")}
          </Typography>
          {duzenlendi("sabit")}
        </Stack>
        {kart("sabit")}
      </Panel>}
      {!sadeceEdit && ready && farkli && (
        <Typography sx={{ fontSize: 13, color: "warning.main" }}>
          {catalogText("videoSegments.changedCount", { previous: (t.hazir as { adet: number }).adet, count })}
        </Typography>
      )}
      {!sadeceEdit && ready && (
        <Stack gap={1}>
          {Array.from({ length: count }, (_, i) => (
            <Stack key={i} direction="row" gap={1.5}>
              <Stack alignItems="center" sx={{ width: 24, pt: 1.5 }}>
                <Box
                  sx={{
                    width: 22,
                    height: 22,
                    borderRadius: 9,
                    bgcolor: "surface.s4",
                    display: "grid",
                    placeItems: "center",
                    typography: "mono",
                    fontSize: 11,
                  }}
                >
                  {i + 1}
                </Box>
                {i < count - 1 && (
                  <Box
                    sx={{ flex: 1, width: 2, bgcolor: "divider", mt: 0.5 }}
                  />
                )}
              </Stack>
              <Panel
                sx={{
                  p: 2,
                  flex: 1,
                  minWidth: 0,
                  borderColor: open === i ? "primary.main" : undefined,
                }}
              >
                <Stack
                  direction="row"
                  alignItems="center"
                  gap={1}
                  sx={{ mb: 1 }}
                >
                  <Typography
                    variant="mono"
                    color="text.secondary"
                    sx={{ flex: 1 }}
                  >
                    {+(i * t.parca_sn).toFixed(1)}–
                    {+((i + 1) * t.parca_sn).toFixed(1)} sn
                  </Typography>
                  {duzenlendi(i)}
                </Stack>
                {kart(i)}
              </Panel>
            </Stack>
          ))}
        </Stack>
      )}
    </Stack>
  );
}
