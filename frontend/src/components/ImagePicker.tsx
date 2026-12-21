import { useTranslation } from "react-i18next";
// Ortak görsel seçme penceresi: Medya çıktıları.
// Tek seçimde tıklanan görsel hemen döner (Oluştur'daki görsel yuvaları).
// Çoklu seçimde işaretlenir, "Tamam" ile hepsi döner (TwoD'ya görsel verme).
import {
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  Typography,
} from "@mui/material";
import { Check, X } from "lucide-react";
import { useMemo, useState } from "react";
import { toVisibleMedia } from "../pages/media/media";
import { useStudioStatus } from "../state/status";
import { useUi } from "../state/ui";
import { Stack } from "./Stack";
export interface PickedImage {
  key: string;
  url: string;
  thumbnail: string;
  name: string;
}

interface CommonProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  showAll?: boolean;
}

interface SingleProps extends CommonProps {
  multiple?: false;
  onPick: (image: PickedImage) => void;
}

interface MultipleProps extends CommonProps {
  multiple: true;
  onDone: (images: PickedImage[]) => void;
}

function useOutputs() {
  const gallery = useStudioStatus((s) => s.galeri);

  return useMemo(
    () =>
      gallery
        .filter((item) => !item.video && (item.yol || item.is_))
        .map(toVisibleMedia)
        .map((item): PickedImage => ({
          key: item.url,
          url: item.url,
          thumbnail: item.kapak ?? item.url,
          name: item.ad,
        })),
    [gallery],
  );
}

function Thumbnail({
  image,
  selected,
  blurred,
  onClick,
}: Readonly<{
  image: PickedImage;
  selected: boolean;
  blurred: boolean;
  onClick: () => void;
}>) {
  return (
    <Box
      component="button"
      title={image.name}
      aria-pressed={selected}
      onClick={onClick}
      sx={{
        all: "unset",
        cursor: "pointer",
        position: "relative",
        aspectRatio: "3/4",
        borderRadius: "6px",
        overflow: "hidden",
        bgcolor: "surface.s3",
        outline: selected ? 2 : 0,
        outlineStyle: "solid",
        outlineColor: "primary.main",
        "&:hover": {
          outline: 2,
          outlineStyle: "solid",
          outlineColor: "primary.main",
        },
      }}
    >
      <Box
        component="img"
        src={image.thumbnail}
        alt=""
        loading="lazy"
        sx={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          filter: blurred ? "blur(14px)" : undefined,
        }}
      />

      {selected && (
        <Box
          sx={{
            position: "absolute",
            top: 6,
            right: 6,
            width: 20,
            height: 20,
            borderRadius: 9,
            display: "grid",
            placeItems: "center",
            bgcolor: "primary.main",
            color: "primary.contrastText",
          }}
        >
          <Check size={13} />
        </Box>
      )}
    </Box>
  );
}

export function ImagePicker(props: Readonly<SingleProps | MultipleProps>) {
  const { t: translateUi } = useTranslation();
  const { open, onClose, title = "Görsel seç" } = props;
  const blurred = !useUi((s) => s.showMediaPreviews);
  const images = useOutputs();
  const [selected, setSelected] = useState<PickedImage[]>([]);

  const handleClick = (image: PickedImage) => {
    if (!props.multiple) return props.onPick(image);
    setSelected((current) =>
      current.some((item) => item.key === image.key)
        ? current.filter((item) => item.key !== image.key)
        : [...current, image],
    );
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle
        component={Stack}
        direction="row"
        alignItems="center"
        gap={2}
      >
        <Box sx={{ flex: 1 }}>{title}</Box>
        <IconButton onClick={onClose} aria-label="Kapat">
          <X size={18} />
        </IconButton>
      </DialogTitle>

      <DialogContent>
        {images.length === 0 && <Typography variant="body2">{translateUi("ui.noMediaYet")}</Typography>}
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(110px, 1fr))",
            gap: 1,
          }}
        >
          {(props.showAll ? images : images.slice(0, 300)).map((image) => (
            <Thumbnail
              key={image.key}
              image={image}
              selected={selected.some((item) => item.key === image.key)}
              blurred={blurred}
              onClick={() => handleClick(image)}
            />
          ))}
        </Box>
      </DialogContent>

      {props.multiple && (
        <DialogActions sx={{ px: 3, pb: 2.5 }}>
          <Typography variant="caption" sx={{ flex: 1 }}>
            {selected.length}{' '}{translateUi("ui.imagesSelected")}
          </Typography>
          <Button variant="ghost" onClick={onClose}>
            {translateUi("ui.cancel")}
          </Button>
          <Button variant="contained" onClick={() => props.onDone(selected)}>
            Tamam
          </Button>
        </DialogActions>
      )}
    </Dialog>
  );
}
