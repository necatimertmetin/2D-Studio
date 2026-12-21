import { useTranslation } from "react-i18next";
import { Box, Button, Typography } from "@mui/material";
import { Film } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Label } from "../../../components/ui";
import { Panel } from "../components/ProductionPanel";
import { Stack } from "../../../components/Stack";
import { useUi } from "../../../state/ui";

// girdi.js videoAyarla: video secilir, onizlemesi oynatilir (onizleme ayari kapaliysa bulanik)
export function VideoSlot({
  baslik: title,
  dosya: file,
  ayarla: configure,
  onizleme: preview = true,
  kaldir: remove,
}: {
  baslik: string;
  dosya: File | null;
  ayarla: (f: File) => void;
  onizleme?: boolean;
  kaldir?: () => void;
}) {
  const { t: translateUi } = useTranslation();
  const inp = useRef<HTMLInputElement>(null),
    [url, setUrl] = useState<string>();
  const open = useUi((s) => s.showMediaPreviews);
  useEffect(() => {
    if (!file || !preview) return setUrl(undefined);
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file, preview]);
  return (
    <Panel
      sx={{ p: 2 }}
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes("Files")) e.preventDefault();
      }}
      onDrop={(e) => {
        const f = [...e.dataTransfer.files].find(
          (f) => f.type.startsWith("video/") || f.type === "image/gif",
        );
        if (f) {
          e.preventDefault();
          configure(f);
        }
      }}
    >
      <Label>{title}</Label>
      {url && (
        <Box
          component="video"
          src={url}
          controls
          muted
          playsInline
          sx={{
            width: "100%",
            maxHeight: 280,
            borderRadius: 1,
            bgcolor: "var(--legacy-hex-000)",
            mt: 1,
            filter: open ? "none" : "blur(18px)",
          }}
        />
      )}
      <Stack
        direction="row"
        gap={1}
        alignItems="center"
        flexWrap="wrap"
        sx={{ mt: 1 }}
      >
        <Button
          size="small"
          variant="outlined"
          startIcon={<Film size={14} />}
          onClick={() => inp.current?.click()}
        >
          {file ? translateUi("ui.replace") : translateUi("ui.selectVideo")}
        </Button>
        {remove && file && (
          <Button size="small" variant="ghost" color="error" onClick={remove}>
            {translateUi("ui.remove")}
          </Button>
        )}
        <Typography variant="caption" noWrap sx={{ minWidth: 0 }}>
          {file?.name ?? translateUi("ui.dragAndDropAFileHere")}
        </Typography>
      </Stack>
      <input
        ref={inp}
        type="file"
        accept="video/*,image/gif"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) configure(f);
          e.target.value = "";
        }}
      />
    </Panel>
  );
}
