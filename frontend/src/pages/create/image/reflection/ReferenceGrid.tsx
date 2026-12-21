import { useTranslation } from "react-i18next";
import {
  Box,
  Button,
  IconButton,
  MenuItem,
  TextField,
  Typography,
} from "@mui/material";
import { Plus, X } from "lucide-react";
import { useRef } from "react";
import { PHOTO_ROLES, setPhotoReferences, usePhotoReferences } from "./model";

// Referans fotolar: kucuk resimler, birlestir modunda rol secimi, ekle kutusu (tikla/surukle)
export function ReferenceGrid({
  birlestir,
  enCok,
  acik: open,
  kullanilan,
  ekle: add,
}: {
  birlestir: boolean;
  enCok: number;
  acik: boolean;
  kullanilan: Set<string | null>;
  ekle: (dosyalar: File[]) => void;
}) {
  const { t: translateUi } = useTranslation();
  const photos = usePhotoReferences((s) => s.fotolar);
  const inp = useRef<HTMLInputElement>(null);
  const fazla = photos.length > enCok;

  return (
    <>
      <Box
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          add([...e.dataTransfer.files]);
        }}
        sx={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(110px, 1fr))",
          gap: 1,
        }}
      >
        {photos.map((f, i) => (
          <Box
            key={f.url}
            sx={{
              position: "relative",
              opacity: fazla && i >= enCok ? 0.4 : 1,
            }}
          >
            <Box
              component="img"
              src={f.url}
              alt={`Referans ${i + 1}`}
              sx={{
                width: "100%",
                aspectRatio: "3/4",
                objectFit: "cover",
                borderRadius: 1,
                display: "block",
                filter: open ? "none" : "blur(14px)",
              }}
            />
            <IconButton
              size="small"
              aria-label={translateUi("ui.remove")}
              sx={{
                position: "absolute",
                top: 4,
                right: 4,
                bgcolor: "var(--legacy-rgb-rgba-0-0-0-p6)",
              }}
              onClick={() => {
                if (!kullanilan.has(f.url)) URL.revokeObjectURL(f.url);
                setPhotoReferences((s) => ({ fotolar: s.fotolar.filter((x) => x !== f) }));
              }}
            >
              <X size={12} />
            </IconButton>
            {birlestir ? (
              <TextField
                select
                size="small"
                fullWidth
                value={f.rol}
                sx={{ mt: 0.5 }}
                slotProps={{
                  htmlInput: { "aria-label": "Bu fotoğraftan ne alınsın" },
                }}
                onChange={(e) =>
                  setPhotoReferences((s) => ({
                    fotolar: s.fotolar.map((x) =>
                      x === f ? { ...x, rol: e.target.value } : x,
                    ),
                  }))
                }
              >
                {PHOTO_ROLES.map(([k, name]) => (
                  <MenuItem key={k} value={k}>
                    {name}
                  </MenuItem>
                ))}
              </TextField>
            ) : (
              <Typography
                variant="mono"
                sx={{
                  position: "absolute",
                  top: 4,
                  left: 6,
                  bgcolor: "var(--legacy-rgb-rgba-0-0-0-p6)",
                  px: 0.5,
                  borderRadius: 0.5,
                }}
              >
                {i + 1}
              </Typography>
            )}
          </Box>
        ))}
        {photos.length < enCok && (
          <Box
            component="button"
            type="button"
            onClick={() => inp.current?.click()}
            title={translateUi("ui.chooseOrDropAPhotoVideoOrGif")}
            sx={{
              aspectRatio: "3/4",
              border: 1,
              borderStyle: "dashed",
              borderColor: "divider",
              borderRadius: 1,
              bgcolor: "transparent",
              color: "text.secondary",
              cursor: "pointer",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 0.5,
              font: "inherit",
            }}
          >
            <Plus size={20} />
            <span style={{ fontSize: 12 }}>{translateUi("ui.photoVideo")}</span>
          </Box>
        )}
      </Box>
      {photos.length >= 2 && (
        <Box>
          <Button
            size="small"
            variant="ghost"
            onClick={() => {
              photos.forEach((f) => {
                if (!kullanilan.has(f.url)) URL.revokeObjectURL(f.url);
              });
              setPhotoReferences({ fotolar: [] });
            }}
          >
            {translateUi("ui.removeAll2")}{photos.length})
          </Button>
        </Box>
      )}
      <input
        ref={inp}
        type="file"
        accept="image/*,video/*"
        multiple
        hidden
        onChange={(e) => {
          add([...(e.target.files ?? [])]);
          e.target.value = "";
        }}
      />
    </>
  );
}
