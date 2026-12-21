import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Box,
  Typography,
  Button,
  IconButton,
  TextField,
  type TextFieldProps,
} from "@mui/material";
import { ClipboardPaste, Languages, Trash2 } from "lucide-react";
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { translateImagePrompts } from "../../api/endpoints";
import { Stack } from "../../components/Stack";
import { showNotification } from "../../state/notifications";

export function PromptField({
  value,
  onValueChange,
  creative,
  altAraclar,
  ...props
}: Omit<TextFieldProps, "value" | "onChange" | "inputRef"> & {
  creative?: boolean;
  altAraclar?: ReactNode;
  value: string;
  onValueChange: (value: string) => void;
}) {
  const { t: translateUi } = useTranslation();
  const input = useRef<HTMLTextAreaElement>(null);
  const revision = useRef(0);
  const [ceviriyor, setCeviriyor] = useState(false);

  useLayoutEffect(() => {
    return () => {
      revision.current++;
    };
  }, [value]);

  const write = (text: string) => {
    revision.current++;
    onValueChange(text);
  };
  const cevir = async () => {
    const previous = revision.current;
    setCeviriyor(true);
    try {
      const { en, uyari: warning } = await translateImagePrompts([value.trim()]);
      if (warning) showNotification(warning, true);
      if (previous === revision.current && en[0]?.trim()) write(en[0]);
    } catch (e) {
      showNotification((e as Error).message, true);
    } finally {
      setCeviriyor(false);
    }
  };
  const yapistir = async () => {
    const previous = revision.current;
    const start = input.current?.selectionStart ?? value.length;
    const last = input.current?.selectionEnd ?? start;
    try {
      const text = await navigator.clipboard.readText();
      if (previous !== revision.current || !text) return;
      write(value.slice(0, start) + text + value.slice(last));
      input.current?.focus();
    } catch {
      showNotification(
        catalogText("additional.b0255f2a6457"),
        true,
      );
      input.current?.focus();
    }
  };

  return (
    <Stack gap={1} sx={{ width: "100%", minWidth: 0 }}>
      <TextField
        multiline
        fullWidth
        {...props}
        sx={
          creative
            ? {
                "& .MuiInputBase-root": {
                  bgcolor: "transparent",
                  p: 0,
                  fontFamily: "inherit",
                  fontSize: 15,
                  lineHeight: 1.75,

                  "&.Mui-focused": {
                    boxShadow: "none",
                    borderLeft: "none",
                    outline: "none",
                  },
                },
                "& fieldset": { border: "none" },
                "& .MuiInputBase-root::before, & .MuiInputBase-root::after": {
                  display: "none",
                },
              }
            : props.sx
        }
        inputRef={input}
        value={value}
        onChange={(e) => write(e.target.value)}
      />
      <Stack
        direction="row"
        gap={0.5}
        alignItems="center"
        justifyContent="flex-end"
        sx={{
          borderTop: "1px solid",
          borderColor: "divider",
          pt: 1,
          flexWrap: "wrap",
        }}
      >
        {creative && (
          <Box sx={{ flex: "1 1 240px", minWidth: 0 }}>{altAraclar}</Box>
        )}
        {creative && (
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            {value.length}
          </Typography>
        )}
        <Button
          size="small"
          startIcon={<Languages size={14} />}
          disabled={props.disabled || ceviriyor || !value.trim()}
          onClick={cevir}
          title={translateUi("ui.translatePromptIntoEnglish")}
        >
          {ceviriyor ? translateUi("ui.translating") : translateUi("ui.translate")}
        </Button>
        <IconButton
          size="small"
          aria-label={translateUi("ui.paste")}
          title={translateUi("ui.paste")}
          disabled={props.disabled}
          onClick={yapistir}
        >
          <ClipboardPaste size={15} />
        </IconButton>
        <IconButton
          size="small"
          aria-label="Promptu sil"
          title="Promptu sil"
          disabled={props.disabled || !value}
          onClick={() => {
            write("");
            input.current?.focus();
          }}
        >
          <Trash2 size={15} />
        </IconButton>
      </Stack>
    </Stack>
  );
}
