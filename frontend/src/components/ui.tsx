import {
  Box,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
  Typography,
  type BoxProps,
} from "@mui/material";
import type { ReactNode } from "react";
import { Stack } from "./Stack";
import { useUi } from "../state/ui";

// Bolum basligi: kucuk buyuk harf etiket + sagda istege bagli islem
export function Label({
  children,
  action,
  sx,
}: {
  children: ReactNode;
  action?: ReactNode;
  sx?: BoxProps["sx"];
}) {
  return (
    <Stack
      direction="row"
      alignItems="center"
      justifyContent="space-between"
      gap={2}
      sx={{ minHeight: 24, mb: 2, ...(sx as object) }}
    >
      <Typography variant="label">{children}</Typography>
      {action}
    </Stack>
  );
}

// Duz panel: kenar + zemin katmani, golge yok
export function Panel({ children, sx, ...p }: BoxProps) {
  return (
    <Box
      {...p}
      sx={{
        bgcolor: "surface.s2",
        border: 1,
        borderColor: "divider",
        borderRadius: "10px",
        ...(sx as object),
      }}
    >
      {children}
    </Box>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  full,
  size,
}: {
  value: T;
  options: { v: T; ad: ReactNode; ipucu?: string; kapali?: boolean }[];
  onChange: (v: T) => void;
  full?: boolean;
  size?: "small";
}) {
  return (
    <ToggleButtonGroup
      exclusive
      value={value}
      onChange={(_, v) => v != null && onChange(v)}
      sx={{ width: full ? "100%" : undefined, flexWrap: "wrap" }}
    >
      {options.map((o) => (
        <Tooltip
          key={o.v}
          title={o.ipucu ?? ""}
          disableHoverListener={!o.ipucu}
        >
          <ToggleButton
            value={o.v}
            disabled={o.kapali}
            sx={{
              flex: full ? 1 : undefined,
              minHeight: size === "small" ? 26 : undefined,
            }}
          >
            {o.ad}
          </ToggleButton>
        </Tooltip>
      ))}
    </ToggleButtonGroup>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <Box
      component="kbd"
      sx={{
        typography: "mono",
        fontSize: 10.5,
        px: 0.75,
        border: 1,
        borderColor: "surface.lineStrong",
        borderBottomWidth: 2,
        borderRadius: "4px",
        color: "text.secondary",
        bgcolor: "surface.s3",
      }}
    >
      {children}
    </Box>
  );
}

export function Empty({
  ikon,
  baslik: title,
  metin: text,
  eylem,
}: {
  ikon?: ReactNode;
  baslik: string;
  metin?: ReactNode;
  eylem?: ReactNode;
}) {
  return (
    <Stack
      alignItems="center"
      justifyContent="center"
      gap={2}
      sx={{ py: 8, px: 4, textAlign: "center", color: "text.secondary" }}
    >
      {ikon && <Box sx={{ color: "text.disabled" }}>{ikon}</Box>}
      <Typography variant="h4" color="text.primary">
        {title}
      </Typography>
      {text && (
        <Typography variant="body2" sx={{ maxWidth: 400 }}>
          {text}
        </Typography>
      )}
      {eylem}
    </Stack>
  );
}

// Durum noktasi: iyi (yesil), calisiyor (amber, nabiz), uyari, kotu, bos
export function Dot({
  ton,
  nabiz,
}: {
  ton: "iyi" | "is" | "uyari" | "kotu" | "bos";
  nabiz?: boolean;
}) {
  const renk = {
    iyi: "success.main",
    is: "primary.main",
    uyari: "warning.main",
    kotu: "error.main",
    bos: "text.disabled",
  }[ton];
  return (
    <Box
      component="span"
      sx={{
        display: "inline-block",
        width: 8,
        height: 8,
        borderRadius: 9,
        flexShrink: 0,
        bgcolor: renk,
        animation: nabiz ? "zNabiz 1.6s ease-in-out infinite" : undefined,
        "@keyframes zNabiz": { "50%": { opacity: 0.35 } },
      }}
    />
  );
}

// Kucuk resim: gercek kapak; yoksa notr zemin
export function Cover({
  src,
  oran: ratio = 1,
  sx,
  children,
  onClick,
  alt = "",
  gizli,
}: {
  src?: string | null;
  oran?: number;
  sx?: BoxProps["sx"];
  children?: ReactNode;
  onClick?: (e: React.MouseEvent) => void;
  alt?: string;
  gizli?: boolean;
}) {
  const settings = useUi((s) => !s.showMediaPreviews);
  gizli = gizli ?? settings; // hassas icerik varsayilan gizli
  return (
    <Box
      onClick={onClick}
      sx={{
        position: "relative",
        aspectRatio: String(ratio),
        borderRadius: "6px",
        overflow: "hidden",
        bgcolor: "surface.s3",
        flexShrink: 0,
        cursor: onClick ? "pointer" : undefined,
        ...(sx as object),
      }}
    >
      {src && (
        <Box
          component="img"
          src={src}
          alt={alt}
          loading="lazy"
          decoding="async"
          sx={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            display: "block",
            ...(gizli
              ? { filter: "blur(14px) saturate(.6)", transform: "scale(1.15)" }
              : {}),
          }}
        />
      )}
      {children}
    </Box>
  );
}
