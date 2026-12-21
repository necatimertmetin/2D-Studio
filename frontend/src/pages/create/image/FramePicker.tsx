import { useTranslation } from "react-i18next";
import { Box, Button, IconButton, Slider, Typography } from "@mui/material";
import { ChevronLeft, ChevronRight, Pause, Play } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Stack } from "../../../components/Stack";
import { useUi } from "../../../state/ui";
import { IS_TOUCH_DEVICE, formatVideoTime, captureLocalFrame } from "./videoTools";

// foto-prompt.js fotoVideoAc sahnesi: video oynar/kaydirilir, ince ayar ±1 sn, tek kare ileri-geri; telefonda duran video icin kare yedegi.
// url: yerel object URL ya da sunucudaki video; uzakKare: sunucudaki karenin adresi (yerelde null)
export function FramePicker({
  url,
  sure: duration,
  fps = 30,
  uzakKare: uzakFrame,
  eylem,
}: {
  url: string;
  sure?: number;
  fps?: number;
  uzakKare?: (t: number) => string | null;
  eylem: (v: HTMLVideoElement) => ReactNode;
}) {
  const { t: translateUi } = useTranslation();
  const v = useRef<HTMLVideoElement>(null),
    [an, setAn] = useState(0),
    [ust, setUst] = useState(duration ?? 0),
    [oynuyor, setOynuyor] = useState(false);
  const [ince, setInce] = useState(0),
    merkez = useRef(0),
    [frame, setFrame] = useState<string | null>(null),
    request = useRef(0),
    time = useRef(0);
  const open = useUi((s) => s.showMediaPreviews),
    step = 1 / fps;
  useEffect(() => {
    if (duration) setUst(duration);
  }, [duration]);
  const git = (t: number) => {
    const x = v.current;
    if (!x) return;
    x.pause();
    x.currentTime = Math.max(0, Math.min(ust - step / 2, t));
  };
  const frameShow = () => {
    if (!IS_TOUCH_DEVICE) return;
    clearTimeout(time.current);
    time.current = window.setTimeout(async () => {
      const x = v.current;
      if (!x || !x.paused) return;
      const no = ++request.current;
      let u = uzakFrame?.(x.currentTime) ?? null;
      if (!u) {
        const b = await captureLocalFrame(x);
        if (!b) return;
        u = URL.createObjectURL(b);
      }
      const im = new Image();
      im.onload = () => {
        if (no === request.current && x.paused)
          setFrame((o) => {
            if (o?.startsWith("blob:")) URL.revokeObjectURL(o);
            return u;
          });
      };
      im.src = u;
    }, 150);
  };
  return (
    <Box>
      <Box
        sx={{
          position: "relative",
          bgcolor: "var(--legacy-hex-000)",
          borderRadius: 1,
          overflow: "hidden",
          lineHeight: 0,
        }}
      >
        <Box
          component="video"
          ref={v}
          src={url}
          muted
          playsInline
          preload="auto"
          sx={{
            width: "100%",
            maxHeight: "55vh",
            objectFit: "contain",
            display: "block",
            filter: open ? "none" : "blur(18px)",
          }}
          onLoadedMetadata={(e) => {
            if (!duration && isFinite(e.currentTarget.duration))
              setUst(e.currentTarget.duration);
          }}
          onLoadedData={(e) => {
            if (e.currentTarget.paused && e.currentTarget.currentTime === 0)
              e.currentTarget.currentTime = 0.001;
            frameShow();
          }}
          onTimeUpdate={(e) => setAn(e.currentTarget.currentTime)}
          onSeeked={(e) => {
            setAn(e.currentTarget.currentTime);
            frameShow();
          }}
          onPlay={() => {
            setOynuyor(true);
            request.current++;
            setFrame(null);
          }}
          onPause={() => {
            setOynuyor(false);
            frameShow();
          }}
        />
        {frame && (
          <Box
            component="img"
            src={frame}
            alt=""
            sx={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "contain",
              filter: open ? "none" : "blur(18px)",
            }}
          />
        )}
      </Box>
      <Stack direction="row" gap={1.5} alignItems="center" sx={{ mt: 1 }}>
        <IconButton
          size="small"
          aria-label="Oynat/durdur"
          onClick={() => {
            const x = v.current;
            if (x) x.paused ? x.play() : x.pause();
          }}
        >
          {oynuyor ? <Pause size={16} /> : <Play size={16} />}
        </IconButton>
        <Slider
          size="small"
          min={0}
          max={ust || 1}
          step={step}
          value={Math.min(an, ust || 1)}
          onChange={(_, x) => git(x as number)}
          aria-label="Videoda zaman"
          sx={{ flex: 1, mx: 1 }}
        />
        <Typography variant="mono" color="text.secondary">
          {formatVideoTime(an)}
        </Typography>
      </Stack>
      <Stack direction="row" gap={1} alignItems="center">
        <IconButton
          size="small"
          title="Bir kare geri"
          onClick={() => git((v.current?.currentTime ?? 0) - step)}
        >
          <ChevronLeft size={16} />
        </IconButton>
        <Slider
          size="small"
          min={-1}
          max={1}
          step={step}
          value={ince}
          aria-label={translateUi("ui.finetuneTimeBy1S")}
          sx={{ flex: 1, mx: 1 }}
          onMouseDown={() => {
            merkez.current = v.current?.currentTime ?? 0;
          }}
          onTouchStart={() => {
            merkez.current = v.current?.currentTime ?? 0;
          }}
          onChange={(_, x) => {
            setInce(x as number);
            git(merkez.current + (x as number));
          }}
          onChangeCommitted={() => {
            setInce(0);
            merkez.current = v.current?.currentTime ?? 0;
          }}
        />
        <IconButton
          size="small"
          title="Bir kare ileri"
          onClick={() => git((v.current?.currentTime ?? 0) + step)}
        >
          <ChevronRight size={16} />
        </IconButton>
        <Typography variant="caption">ince ±1 sn</Typography>
      </Stack>
      <Stack direction="row" gap={1} flexWrap="wrap" sx={{ mt: 1.5 }}>
        {v.current ? (
          eylem(v.current)
        ) : (
          <Button size="small" disabled>
            …
          </Button>
        )}
      </Stack>
    </Box>
  );
}
