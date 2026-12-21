import { useTranslation } from "react-i18next";
// Mesajın altındaki küçük düğmeler.
// TwoD'nın cevabı: kopyala; son cevapta "Tekrar dene". Son kullanıcı mesajı: "Düzenle".
import { IconButton, Tooltip } from "@mui/material";
import { Check, Copy, Pencil, RotateCcw } from "lucide-react";
import { type ReactNode } from "react";
import { Stack } from "../../../../components/Stack";
import { useCopy } from "../../../../lib/useCopy";
import type { Message } from "../../types";
import { retryLast } from "../../store/send";
import { fillComposer } from "../../store/useTwoDStore";

function ActionButton({
  title,
  onClick,
  children,
}: Readonly<{ title: string; onClick: () => void; children: ReactNode }>) {
  return (
    <Tooltip title={title}>
      <IconButton
        size="small"
        aria-label={title}
        onClick={onClick}
        sx={{ width: 26, height: 26, color: "text.secondary" }}
      >
        {children}
      </IconButton>
    </Tooltip>
  );
}

function CopyAction({ text }: Readonly<{ text: string }>) {
  const { t: translateUi } = useTranslation();
  const { copied, copy } = useCopy(text);

  return (
    <ActionButton title={copied ? translateUi("ui.copied") : "Kopyala"} onClick={copy}>
      {copied ? <Check size={14} /> : <Copy size={14} />}
    </ActionButton>
  );
}

// Fareyle mesajın üstüne gelince belirginleşir (telefonda hep görünür)
export const actionsRevealStyle = {
  "& .twod-actions": {
    opacity: { xs: 1, md: 0.35 },
    transition: "opacity .15s",
  },
  "&:hover .twod-actions": { opacity: 1 },
} as const;

export function AssistantActions({
  message,
  isLast,
  disabled,
}: Readonly<{ message: Message; isLast: boolean; disabled: boolean }>) {
  // Düğmeyle sıraya koyma kaydı gibi metinsiz satırlarda düğme yok
  if (!message.text) return null;

  return (
    <Stack direction="row" gap={0.25} className="twod-actions" sx={{ mt: 0.5 }}>
      <CopyAction text={message.text} />
      {isLast && !disabled && (
        <ActionButton title="Tekrar dene" onClick={retryLast}>
          <RotateCcw size={14} />
        </ActionButton>
      )}
    </Stack>
  );
}

export function UserActions({
  message,
  disabled,
}: Readonly<{ message: Message; disabled: boolean }>) {
  const { t: translateUi } = useTranslation();
  return (
    <Stack direction="row" gap={0.25} className="twod-actions">
      <CopyAction text={message.text} />
      {!disabled && (
        <ActionButton
          title={translateUi("ui.editAndResend")}
          onClick={() => fillComposer(message.text, message.images)}
        >
          <Pencil size={14} />
        </ActionButton>
      )}
    </Stack>
  );
}
