import { useTranslation } from "react-i18next";
import { Box, Button, Typography } from "@mui/material";
import { FolderOpen, ImageIcon, Library } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ImagePicker, type PickedImage } from "../../components/ImagePicker";
import { Stack } from "../../components/Stack";
import { showNotification as notify } from "../../state/notifications";

// Download a gallery image so it can be used as a local file.
async function imageToFile(image: PickedImage) {
  const response = await fetch(image.url);
  if (!response.ok) throw new Error("Could not download the image");
  const blob = await response.blob();
  const fileName = image.name.endsWith(".png")
    ? image.name
    : `${image.name}.png`;
  return new File([blob], fileName, { type: blob.type || "image/png" });
}

export function ImageSlot({
  title,
  compact,
  toolbar,
  extraAction,
  description,
  file,
  fileName,
  onChange,
}: {
  title: string;
  compact?: boolean;
  toolbar?: boolean;
  extraAction?: ReactNode;
  description?: string;
  file: File | null;
  fileName?: string;
  onChange: (selectedFile: File | null, fileName?: string) => void;
}) {
  const { t: translateUi } = useTranslation();
  const [pickerOpen, setPickerOpen] = useState(false);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const url = useMemo(
    () => (file ? URL.createObjectURL(file) : null),
    [file],
  );
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );
  const selectFile = (selectedFile?: File) => {
    if (!selectedFile) return;
    if (!selectedFile.type.startsWith("image/"))
      return notify(translateUi("imageSlot.invalidFile"), true);
    onChange(selectedFile, selectedFile.name);
  };
  const compactEmpty = compact && !file;
  return (
    <Box>
      {!compactEmpty && (
        <Typography variant="label" component="div" sx={{ mb: 1 }}>
          {title}
        </Typography>
      )}
      <Stack
        direction="row"
        gap={2}
        alignItems="center"
        onDragOver={(event) => {
          if (event.dataTransfer.types.includes("Files")) {
            event.preventDefault();
            setDragging(true);
          }
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          selectFile(event.dataTransfer.files[0]);
        }}
        sx={{
          p: toolbar && compactEmpty ? 0.25 : 2,
          minHeight: compactEmpty ? (toolbar ? 32 : 84) : undefined,
          borderRadius: "2px 12px 2px 2px",
          border: toolbar && compactEmpty && !dragging ? 0 : 1,
          borderStyle: file ? "solid" : "dashed",
          borderColor: dragging ? "primary.main" : "divider",
          bgcolor: toolbar && compactEmpty ? "transparent" : "surface.s1",
        }}
      >
        {!compactEmpty && (
          <Box
            sx={{
              width: 84,
              aspectRatio: "3/4",
              borderRadius: "2px",
              flexShrink: 0,
              bgcolor: "surface.s3",
              display: "grid",
              placeItems: "center",
              color: "text.disabled",
              overflow: "hidden",
            }}
          >
            {url ? (
              <Box
                component="img"
                src={url}
                alt=""
                sx={{ width: "100%", height: "100%", objectFit: "cover" }}
              />
            ) : (
              <ImageIcon size={22} />
            )}
          </Box>
        )}
        <Box sx={{ flex: 1, minWidth: 0 }}>
          {!compactEmpty && (
            <Typography
              noWrap
              sx={{
                fontSize: 13,
                color: file ? "text.primary" : "text.secondary",
              }}
            >
              {file
                ? fileName || file.name || translateUi("output.image")
                : translateUi("imageSlot.empty")}
            </Typography>
          )}
          <Stack
            direction="row"
            gap={0.5}
            flexWrap="wrap"
            sx={{ mt: compactEmpty ? 0 : 1 }}
          >
            <Button
              size="small"
              variant="subtle"
              startIcon={<Library size={14} />}
              onClick={() => setPickerOpen(true)}
            >
              {compactEmpty ? translateUi("imageSlot.add") : translateUi("ui.select")}
            </Button>
            <Button
              size="small"
              variant="ghost"
              startIcon={<FolderOpen size={14} />}
              onClick={() => input.current?.click()}
            >
              {translateUi("imageSlot.file")}
            </Button>
            {extraAction}
            {file && (
              <Button
                size="small"
                variant="ghost"
                color="error"
                onClick={() => onChange(null)}
              >
                {translateUi("ui.remove")}
              </Button>
            )}
          </Stack>
        </Box>
        <input
          ref={input}
          type="file"
          accept="image/*"
          hidden
          onChange={(event) => {
            selectFile(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
      </Stack>
      {description && (
        <Typography variant="caption" component="div" sx={{ mt: 1 }}>
          {description}
        </Typography>
      )}
      <ImagePicker
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        onPick={async (image) => {
          try {
            onChange(await imageToFile(image), image.name);
            setPickerOpen(false);
          } catch {
            notify(translateUi("imageSlot.readError"), true);
          }
        }}
      />
    </Box>
  );
}
