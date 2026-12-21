import { translateUi as localizeReview } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Typography } from "@mui/material";
import { useEffect, useState } from "react";
import { api } from "../../api/client";
import { formatDuration } from "../../lib/time";

export function GenerationEstimate({ ayar: settings, prompt }: { ayar: Record<string, string>; prompt?: string }) {
  const { t: translateUi } = useTranslation();
  const sorgu = new URLSearchParams(settings);
  if (prompt !== undefined) {
    const karakterler = Array.from(prompt.trim());
    sorgu.set("prompt_karakter", String(karakterler.length));
    sorgu.set("prompt_ascii_disi", String(karakterler.filter((c) => c.codePointAt(0)! > 127).length));
  }
  const key = sorgu.toString();
  const [result, setResult] = useState<{ sorgu: string; sn: number | null; token?: number | null }>();
  useEffect(() => {
    let current = true;
    const timer = setTimeout(async () => {
      const { sn, prompt_token_tahmini } = await api<{ sn: number | null; prompt_token_tahmini?: number | null }>(
        `/api/uretim_tahmini?${key}`
      ).catch(() => ({ sn: null, prompt_token_tahmini: null }));
      if (current) setResult({ sorgu: key, sn, token: prompt_token_tahmini });
    }, 400);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [key]);

  const current = result?.sorgu === key ? result : undefined;
  return (
    <div>
      <Typography variant="body2" color="text.secondary" title={translateUi("ui.excludesTimeInQueue")}>
        {!current ? translateUi("ui.estimatingGenerationTime") : current.sn == null
          ? translateUi("ui.noGenerationTimeEstimate") : `Tahmini üretim süresi · ${formatDuration(current.sn)}`}
      </Typography>
      {prompt !== undefined && current?.token != null && (
        <Typography variant="caption" color={current.token > 512 ? "warning.main" : "text.secondary"} component="div">
          ~{current.token}{' '}{translateUi("ui.promptTokensAbout")}
          {current.token > 512 ? localizeReview("reviewedUi.bae47fe17c4b") : ""}
        </Typography>
      )}
    </div>
  );
}
