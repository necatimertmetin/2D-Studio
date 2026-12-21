import { useTranslation } from "react-i18next";
// Mesaj yazma kutusu. Görseller mesaja ek olarak konur ve mesajla birlikte gider:
// "+" ile medyadan veya cihazdan seçilir, ya da kutuya yapıştırılır / sürüklenir.
// Enter gönderir, Shift+Enter yeni satır. TwoD yazarken Durdur görünür.
import {
  Box,
  Button,
  CircularProgress,
  IconButton,
  Menu,
  MenuItem,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Globe, Plus, Send, Square, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { uploadTwoDImages } from "../../../api/endpoints";
import { ImagePicker, type PickedImage } from "../../../components/ImagePicker";
import { Stack } from "../../../components/Stack";
import { showNotification } from "../../../state/notifications";
import { useUi } from "../../../state/ui";
import {
  setAttachments,
  setComposerText,
  toggleSearchOnline,
  useTwoDStore,
} from "../store/useTwoDStore";
import { chatColumn } from "../utils/layout";
interface Props {
  onSend: (clip?: File) => void | Promise<boolean>;
  onStop: () => void;
  writing: boolean;
  // Telefonda Enter yeni satır olsun (klavyede Shift yok)
  enterSends: boolean;
  mode?: "chat" | "agent" | "twod";
}

const roundButton = {
  width: 36,
  height: 36,
  bgcolor: "var(--legacy-hex-ed164c)",
  borderRadius: "8px 2px 8px 2px",
  color: "var(--legacy-hex-fff)",
  "&:hover": { bgcolor: "primary.dark", color: "primary.contrastText" },
};

function addAttachments(ids: string[]) {
  const current = useTwoDStore.getState().attachments;
  const added = ids.filter((id) => !current.includes(id));
  setAttachments([...current, ...added]);
}

function useUpload() {
  const [uploading, setUploading] = useState(false);

  const upload = async (files: File[]) => {
    const images = files.filter((file) => file.type.startsWith("image/"));
    if (images.length === 0) return;

    setUploading(true);
    try {
      const result = await uploadTwoDImages(images);
      addAttachments(result.idler);
    } catch (error) {
      showNotification((error as Error).message, true);
    }
    setUploading(false);
  };

  const attachSelection = async (images: PickedImage[]) => {
    if (!images.length) return true;
    setUploading(true);
    try {
      const files = await Promise.all(images.map(async (image) => {
        const response = await fetch(image.url);
        if (!response.ok) throw new Error("Çıktı okunamadı.");
        const blob = await response.blob();
        return new File([blob], image.name, { type: blob.type });
      }));
      const result = await uploadTwoDImages(files);
      addAttachments(result.idler);
      return true;
    } catch (error) {
      showNotification((error as Error).message, true);
      return false;
    } finally {
      setUploading(false);
    }
  };

  return { uploading, upload, attachSelection };
}

function AttachmentList({ uploading }: Readonly<{ uploading: boolean }>) {
  const { t: translateUi } = useTranslation();
  const attachments = useTwoDStore((s) => s.attachments);
  // Studio'nun medya gizliliği ayarına uyar (varsayılan bulanık)
  const blurred = !useUi((s) => s.showMediaPreviews);
  if (attachments.length === 0 && !uploading) return null;

  const remove = (id: string) => {
    setAttachments(attachments.filter((x) => x !== id));
  };

  return (
    <Stack direction="row" gap={1} flexWrap="wrap" sx={{ mb: 1 }}>
      {attachments.map((id) => (
        <Box key={id} sx={{ position: "relative" }}>
          <Box
            component="img"
            src={`/kutuphane_kucuk/${id}`}
            alt=""
            sx={{
              width: 48,
              height: 64,
              objectFit: "cover",
              borderRadius: "6px",
              display: "block",
              filter: blurred ? "blur(6px)" : undefined,
            }}
          />
          <IconButton
            size="small"
            aria-label={translateUi("ui.removeAttachment")}
            onClick={() => remove(id)}
            sx={{
              position: "absolute",
              top: -6,
              right: -6,
              width: 18,
              height: 18,
              bgcolor: "surface.s4",
              "&:hover": { bgcolor: "error.main", color: "var(--legacy-hex-fff)" },
            }}
          >
            <X size={10} />
          </IconButton>
        </Box>
      ))}

      {uploading && (
        <Box
          sx={{
            width: 48,
            height: 64,
            borderRadius: "6px",
            bgcolor: "surface.s3",
            display: "grid",
            placeItems: "center",
          }}
        >
          <CircularProgress size={16} />
        </Box>
      )}
    </Stack>
  );
}

// "Düzenle" gibi düğmeler kutuyu doldurunca imleç metnin sonuna gelir
function useFocusRequest() {
  const focusRequest = useTwoDStore((s) => s.focusRequest);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const input = inputRef.current;
    if (!focusRequest || !input) return;
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  }, [focusRequest]);

  return inputRef;
}

function SendButton({
  writing,
  canSend,
  onSend,
  onStop,
}: Readonly<{
  writing: boolean;
  canSend: boolean;
  onSend: () => void;
  onStop: () => void;
}>) {
  if (writing && !canSend) {
    return (
      <Tooltip title="Durdur">
        <IconButton aria-label="Durdur" onClick={onStop} sx={roundButton}>
          <Square size={14} />
        </IconButton>
      </Tooltip>
    );
  }

  const label = writing ? "Yanıtı kes ve gönder" : "Gönder";
  return (
    <Tooltip title={label}>
      <span>
        <IconButton aria-label={label} onClick={onSend} disabled={!canSend} sx={roundButton}>
          <Send size={16} />
        </IconButton>
      </span>
    </Tooltip>
  );
}

// "Nete bak": açıkken TwoD bu mesajda internette aramadan cevap yazamaz
function SearchToggle() {
  const { t: translateUi } = useTranslation();
  const on = useTwoDStore((s) => s.searchOnline);

  return (
    <Tooltip
      title={
        on
          ? translateUi("ui.webSearchIsOnForTheNextMessage")
          : translateUi("ui.searchTheWebAndLookAtImagesFor")
      }
    >
      <IconButton
        aria-label="Nete bak"
        aria-pressed={on}
        onClick={toggleSearchOnline}
        sx={{
          width: 36,
          height: 36,
          color: on ? "primary.main" : undefined,
          bgcolor: on ? "accentSoft" : undefined,
        }}
      >
        <Globe size={18} />
      </IconButton>
    </Tooltip>
  );
}

function placeholderFor(searchOnline: boolean, hasAttachments: boolean) {
  if (searchOnline) return "Nette neye bakalım?";
  if (hasAttachments) return "Bu görsellerle ne yapalım?";
  return "2D'ye yaz…";
}

// Altta bağlam; sohbet boşken klavye ipucu
function ComposerFooter({ showHint }: Readonly<{ showHint: boolean }>) {
  const { t: translateUi } = useTranslation();
  const chatEmpty = useTwoDStore((s) => s.messages.length === 0);
  if (!showHint || !chatEmpty) return null;

  return (
    <Stack direction="row" gap={1} sx={{ mt: 0.75, px: 0.5 }}>
      <Typography variant="caption" noWrap sx={{ ml: "auto" }}>
        {translateUi("ui.enterToSendShiftenterForANewLine")}
      </Typography>
    </Stack>
  );
}

export function Composer({
  onSend,
  onStop,
  writing,
  enterSends,
  mode = "chat",
}: Readonly<Props>) {
  const { t: translateUi } = useTranslation();
  const text = useTwoDStore((s) => s.composerText);
  const attachments = useTwoDStore((s) => s.attachments);
  const searchOnline = useTwoDStore((s) => s.searchOnline);
  const inputRef = useFocusRequest();
  const { uploading, upload, attachSelection } = useUpload();
  const fileInput = useRef<HTMLInputElement>(null);
  const [attachmentMenu, setAttachmentMenu] = useState<HTMLElement | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [clip, setClip] = useState<File | null>(null);
  const [sending, setSending] = useState(false);
  useEffect(() => {
    if (mode !== "chat") return;
    const hash = window.location.hash;
    if (hash.startsWith("#zincir-link=")) {
      try {
        const url = new URL(decodeURIComponent(hash.slice("#zincir-link=".length)));
        if (["http:", "https:"].includes(url.protocol)) setComposerText(url.href);
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      } catch { /* Invalid external link. */ }
    }
    const receive = (event: MessageEvent) => {
      if (event.source !== window || event.origin !== window.location.origin || event.data?.type !== "2d-extension-media") return;
      const { data, name, mime } = event.data;
      if (typeof data !== "string" || data.length > 28000000 || typeof name !== "string" || !/\.(mp4|mp3|wav|ogg|opus|m4a|flac|aac|webm)$/i.test(name) || typeof mime !== "string" || !/^(audio|video)\//.test(mime)) return;
      try {
        const bytes = Uint8Array.from(atob(data), char => char.charCodeAt(0));
        setClip(new File([bytes], name, { type: mime }));
      } catch { /* Invalid media payload. */ }
    };
    window.addEventListener("message", receive);
    const composer = document.querySelector(".cl-composer");
    composer?.setAttribute("data-media-ready", "");
    return () => { window.removeEventListener("message", receive); composer?.removeAttribute("data-media-ready"); };
  }, [mode]);
  const addFiles = (files: File[]) => {
    const media = mode === "chat" ? files.find((file) => /\.(mp4|mp3|wav|ogg|opus|m4a|flac|aac|webm)$/i.test(file.name)) : undefined;
    if (media) setClip(media);
    void upload(files);
  };
  const send = async () => {
    setSending(true);
    try {
      if (await onSend(clip ?? undefined)) setClip(null);
    } finally {
      setSending(false);
    }
  };

  const canSend = (Boolean(text.trim()) || clip !== null || mode === "twod") && !uploading && !sending;

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "Enter" && !event.shiftKey && enterSends) {
      event.preventDefault();
      if (canSend) void send();
    }
  };

  const handlePaste = (event: React.ClipboardEvent) => {
    const files = [...event.clipboardData.files];
    if (files.some((file) => file.type.startsWith("image/"))) {
      event.preventDefault();
      upload(files);
    }
  };

  const handleDrop = (event: React.DragEvent) => {
    event.preventDefault();
    setDragging(false);
    addFiles([...event.dataTransfer.files]);
  };

  const handleDragOver = (event: React.DragEvent) => {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    setDragging(true);
  };

  return (
    <Box
      className="cl-composer"
      onDragOver={handleDragOver}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
      sx={{
        px: 2,
        pt: 1.5,
        pb: 1,
        borderTop: "1px solid var(--legacy-hex-75645d)",
        flexShrink: 0,
        outline: dragging ? 2 : 0,
        outlineStyle: "dashed",
        outlineColor: "primary.main",
        outlineOffset: -6,
      }}
    >
      <Box sx={chatColumn}>
        <AttachmentList uploading={uploading} />
        {clip && (
          <Stack direction="row" alignItems="center" gap={1} sx={{ mb: 1 }}>
            <Typography variant="caption" noWrap>{clip.name}</Typography>
            {!/\.mp4$/i.test(clip.name) && <Typography variant="caption">{translateUi("ui.first60S")}</Typography>}
            <IconButton size="small" aria-label={translateUi("ui.removeFile")} onClick={() => setClip(null)}>
              <X size={14} />
            </IconButton>
          </Stack>
        )}
        <Stack direction="row" gap={1} alignItems="flex-end">
          <Tooltip title={translateUi("ui.attachAFileImageVideoOrAudio")}>
            <IconButton
              aria-label="Dosya ekle"
              aria-haspopup="menu"
              aria-expanded={Boolean(attachmentMenu)}
              disabled={uploading}
              onClick={(event) => setAttachmentMenu(event.currentTarget)}
              sx={{ width: 36, height: 36 }}
            >
              <Plus size={18} />
            </IconButton>
          </Tooltip>
          <Menu
            anchorEl={attachmentMenu}
            open={Boolean(attachmentMenu)}
            onClose={() => setAttachmentMenu(null)}
          >
            <MenuItem onClick={() => {
              setAttachmentMenu(null);
              setPickerOpen(true);
            }}>
              {translateUi("ui.chooseFromStudioMedia")}
            </MenuItem>
            <MenuItem onClick={() => {
              setAttachmentMenu(null);
              fileInput.current?.click();
            }}>
              {mode === "chat" ? translateUi("ui.uploadAnImageVideoOrAudioFile") : translateUi("ui.uploadFromDevice")}
            </MenuItem>
          </Menu>
          <input
            ref={fileInput}
            type="file"
            accept={mode === "chat" ? "image/*,video/mp4,audio/*,.mp4,.mp3,.wav,.ogg,.opus,.m4a,.flac,.aac,.webm" : "image/*"}
            multiple
            hidden
            onChange={(event) => {
              const files = Array.from(event.currentTarget.files ?? []);
              event.currentTarget.value = "";
              addFiles(files);
            }}
          />
          {mode === "chat" && <SearchToggle />}
          <TextField
            inputRef={inputRef}
            multiline
            maxRows={6}
            fullWidth
            size="small"
            sx={{ "& .MuiOutlinedInput-root": { borderRadius: "3px", bgcolor: "var(--legacy-hex-111)", "& fieldset": { borderColor: "var(--legacy-hex-504541)" } } }}
            placeholder={mode === "chat"
              ? placeholderFor(searchOnline, attachments.length > 0)
              : mode === "agent" ? translateUi("ui.whatWouldYouLike2dToAccomplish") : translateUi("ui.give2dADirectionOrLeaveTheScene")}
            value={text}
            onChange={(e) => setComposerText(e.target.value)}
            onKeyDown={handleKeyDown}
            onPaste={handlePaste}
          />

          {mode === "chat" ? (
            <SendButton writing={writing} canSend={canSend} onSend={send} onStop={onStop} />
          ) : (
            <Button size="small" variant="contained" disabled={!canSend} onClick={send} sx={{ flexShrink: 0 }}>
              {translateUi("ui.startTask")}
            </Button>
          )}
        </Stack>

        <ComposerFooter showHint={enterSends} />
      </Box>

      {pickerOpen && <ImagePicker
        multiple
        open={pickerOpen}
        title={translateUi("ui.attachImageToMessage")}
        showAll
        onClose={() => setPickerOpen(false)}
        onDone={async (images) => {
          if (uploading) return;
          if (await attachSelection(images)) setPickerOpen(false);
        }}
      />}
    </Box>
  );
}
