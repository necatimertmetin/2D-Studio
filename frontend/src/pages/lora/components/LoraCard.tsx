import { Box, Typography } from "@mui/material";
import { Check, Plus } from "lucide-react";
import { Cover } from "../../../components/ui";
import { getInitials, type RecordEntry } from "../data/loraRegistry";

// A1111 "extra networks" karti: gorsel, altta ad + tetik, ustte kullanim sayisi
export function LoraCard({
  l,
  secili: selected,
  kucuk,
  onClick,
  katalog = false,
}: {
  l: RecordEntry;
  secili: boolean;
  kucuk: boolean;
  onClick: () => void;
  katalog?: boolean;
}) {
  if (katalog) return (
    <Box component="button" type="button" onClick={onClick} title={l.ad} aria-label={l.ad} sx={{ appearance: "none", display: "block", width: "100%", p: 0, minWidth: 0, textAlign: "left", color: "var(--legacy-hex-fff)", bgcolor: "var(--legacy-hex-171619)", border: 0, borderRadius: "3px", overflow: "hidden", cursor: "pointer", position: "relative", outline: selected ? "1px solid" : "none", outlineColor: "primary.main", "&:hover, &:focus-visible": { outline: "1px solid", outlineColor: "primary.main" } }}>
      <Cover src={l.kapak} oran={3/4} sx={{ borderRadius: 0 }}>
        {!l.kapak && <Box sx={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", fontSize: 32, color: "text.secondary" }}>{getInitials(l.ad)}</Box>}
        {l.sayi > 0 && <Typography sx={{ position: "absolute", top: 7, left: 7, bgcolor: "var(--legacy-rgb-rgba-0-0-0-p65)", color: "var(--legacy-hex-fff)", px: 0.75, py: 0.25, fontSize: 11, borderRadius: "2px" }}>{l.sayi}×</Typography>}
        <Box sx={{ position: "absolute", bottom: 0, left: 0, right: 0, px: 1.25, pb: 1.25, pt: 5, background: "linear-gradient(transparent, var(--legacy-rgb-rgba-0-0-0-p65) 45%, var(--legacy-rgb-rgba-0-0-0-p94))" }}>
          <Typography sx={{ fontSize: 13, fontWeight: 600, lineHeight: 1.3, overflowWrap: "anywhere", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{l.ad}</Typography>
          {l.tetik && <Typography noWrap sx={{ fontSize: 11, color: "var(--legacy-rgb-rgba-255-255-255-p75)", mt: 0.5 }}>{l.tetik}</Typography>}
        </Box>
      </Cover>
    </Box>
  );
  return (
    <Box
      component="button"
      onClick={onClick}
      aria-pressed={kucuk ? selected : undefined}
      aria-current={!kucuk && selected ? true : undefined}
      title={l.not || l.ad}
      sx={{
        all: "unset",
        boxSizing: "border-box",
        display: "block",
        cursor: "pointer",
        borderRadius: "8px",
        outline: selected ? 2 : 0,
        outlineStyle: "solid",
        outlineColor: "primary.main",
        outlineOffset: 2,
        transition: "transform .12s",
        "&:hover": { transform: "translateY(-2px)" },
        "&:focus-visible": { outline: 2, outlineStyle: "solid" },
      }}
    >
      <Cover src={l.kapak} oran={3 / 4} sx={{ borderRadius: "8px" }}>
        {!l.kapak && (
          <Box
            sx={{
              position: "absolute",
              inset: 0,
              display: "grid",
              placeItems: "center",
              color: "text.disabled",
              fontWeight: 700,
              fontSize: kucuk ? 28 : 40,
              letterSpacing: 1,
            }}
          >
            {getInitials(l.ad)}
          </Box>
        )}
        {kucuk && (
          <Box
            sx={{
              position: "absolute",
              top: 7,
              right: 7,
              zIndex: 1,
              width: 26,
              height: 26,
              display: "grid",
              placeItems: "center",
              borderRadius: 1,
              bgcolor: selected ? "primary.main" : "var(--legacy-rgb-rgba-0-0-0-p65)",
              color: selected ? "primary.contrastText" : "var(--legacy-hex-fff)",
            }}
          >
            {selected ? <Check size={15} /> : <Plus size={15} />}
          </Box>
        )}
        {!kucuk && (l.sayi > 0 || l.hazirlar.length > 0) && (
          <Box
            sx={{
              position: "absolute",
              top: 6,
              left: 6,
              right: 6,
              display: "flex",
              gap: 0.5,
              justifyContent: "space-between",
            }}
          >
            {[
              l.sayi > 0 && `${l.sayi}×`,
              l.hazirlar.length > 0 && `${l.hazirlar.length} hazır`,
            ].map(
              (m, i) =>
                m && (
                  <Typography
                    key={i}
                    variant="mono"
                    sx={{
                      fontSize: 10.5,
                      px: 0.75,
                      py: 0.25,
                      borderRadius: "4px",
                      bgcolor: "var(--legacy-rgb-rgba-0-0-0-p55)",
                      color: "var(--legacy-hex-fff)",
                      ml: i ? "auto" : 0,
                    }}
                  >
                    {m}
                  </Typography>
                ),
            )}
          </Box>
        )}
        <Box
          sx={{
            position: "absolute",
            left: 0,
            right: 0,
            bottom: 0,
            px: 1,
            pt: 3,
            pb: 0.75,
            background:
              "linear-gradient(transparent, var(--legacy-rgb-rgba-0-0-0-p55) 35%, var(--legacy-rgb-rgba-0-0-0-p85))",
            color: "var(--legacy-hex-fff)",
          }}
        >
          <Typography
            sx={{
              fontWeight: 600,
              fontSize: kucuk ? 11.5 : 13,
              lineHeight: 1.25,
              wordBreak: "break-word",
              display: "-webkit-box",
              WebkitLineClamp: 2,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
            }}
          >
            {l.ad}
          </Typography>
          {l.tetik && !kucuk && (
            <Typography
              variant="mono"
              noWrap
              sx={{ fontSize: 10.5, opacity: 0.75, display: "block" }}
            >
              {l.tetik}
            </Typography>
          )}
        </Box>
      </Cover>
    </Box>
  );
}
