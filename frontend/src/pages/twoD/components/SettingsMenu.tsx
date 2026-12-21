import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
// Başlıktaki "⋯" menüsü: model seçimi, görsel çözünürlüğü ve seyrek işlemler
import {
  Divider,
  IconButton,
  ListItemIcon,
  ListItemText,
  Menu,
  MenuItem,
  TextField,
  Tooltip,
} from "@mui/material";
import { Brain, ExternalLink, MoreHorizontal, PowerOff, Trash2, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { Stack } from "../../../components/Stack";
import { showNotification, confirmAction } from "../../../state/notifications";
import { closeComfy, getLlmSettings, saveLlmSettings } from "../api";
import type { LlmSettings } from "../types";
import { pollTwoD } from "../store/useTwoDStore";
import { MemoryDialog } from "./MemoryDialog";
import { getStageIdentity, StageIdentityDialog, type StageIdentity } from "./StageIdentityDialog";

// Sunucu eski sürümse de aynı adlar görünsün
const MODEL_NAMES: Record<string, string> = { gemma: "Zeki", qwen: "Tembel" };

function useLlmSettings(menuOpen: boolean) {
  const [settings, setSettings] = useState<LlmSettings | null>(null);

  const reload = () =>
    getLlmSettings()
      .then(setSettings)
      .catch(() => {});

  useEffect(() => {
    if (menuOpen) reload();
  }, [menuOpen]);

  return { settings, reload };
}

interface Props {
  onSeparateWindow?: () => void;
  onClear: () => void;
}

// Model değişince gösterilecek not.
// Açık model hemen değişmez; TwoD kapatılıp açılınca yeni model gelir.
function modelChangeMessage(settings: LlmSettings | null, model: string) {
  const name = MODEL_NAMES[model] ?? model;
  if (settings?.acik && settings.acik !== model) {
    return `${name} seçildi; açık model kapanıp yeniden açılınca geçer (2D'yi kapat düğmesi).`;
  }
  return `${name} seçildi; sohbet GPU'da bununla açılır.`;
}

async function askAndCloseComfy() {
  const ok = await confirmAction(
    catalogText("additional.d150c8afe9c3"),
    "Kapat",
    true,
  );
  if (!ok) return;

  try {
    await closeComfy();
    showNotification(catalogText("additional.99cd8db3eebb"));
    pollTwoD();
  } catch (error) {
    showNotification((error as Error).message, true);
  }
}

export function SettingsMenu({ onSeparateWindow, onClear }: Readonly<Props>) {
  const { t: translateUi } = useTranslation();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [identity, setIdentity] = useState<StageIdentity | null>(null);
  useEffect(() => {
    let active = true;
    getStageIdentity().then(data => { if (active && data.address_name == null) setIdentity(data); }).catch(() => {});
    return () => { active = false; };
  }, []);
  const openIdentity = () => {
    setAnchor(null);
    getStageIdentity().then(setIdentity).catch((error: Error) => showNotification(error.message, true));
  };
  const { settings, reload } = useLlmSettings(!!anchor);

  const close = () => setAnchor(null);

  const changeSetting = async (
    change: Parameters<typeof saveLlmSettings>[0],
    message: string,
  ) => {
    try {
      await saveLlmSettings(change);
      showNotification(message);
    } catch (error) {
      showNotification((error as Error).message, true);
    }
    reload();
  };

  const changeModel = (model: string) => {
    changeSetting({ model }, modelChangeMessage(settings, model));
  };

  const shutDownComfy = () => {
    close();
    askAndCloseComfy();
  };

  const models = (settings?.secenekler ?? []).filter((option) => option.var);

  return (
    <>
      <Tooltip title={translateUi("ui.settingsAndOtherActions")}>
        <IconButton
          size="small"
          aria-label={translateUi("ui.moreActions")}
          onClick={(e) => setAnchor(e.currentTarget)}
        >
          <MoreHorizontal size={18} />
        </IconButton>
      </Tooltip>

      <Menu
        anchorEl={anchor}
        open={!!anchor}
        onClose={close}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
        transformOrigin={{ vertical: "top", horizontal: "right" }}
        slotProps={{ paper: { sx: { width: 290 } } }}
      >
        <Stack direction="row" gap={1.5} sx={{ px: 2, pt: 1, pb: 1.5 }}>
          <TextField
            select
            size="small"
            label="Model"
            value={settings?.model ?? ""}
            onChange={(e) => changeModel(e.target.value)}
            sx={{ flex: 1 }}
          >
            {models.map((option) => (
              <MenuItem key={option.id} value={option.id}>
                {MODEL_NAMES[option.id] ?? option.ad}
              </MenuItem>
            ))}
          </TextField>


        </Stack>

        <Divider />

        <MenuItem dense onClick={openIdentity}>
          <ListItemIcon><UserRound size={16} /></ListItemIcon>
          <ListItemText primary={catalogText("additional.d72de03719d1")} />
        </MenuItem>
        <MenuItem dense onClick={() => { close(); setMemoryOpen(true); }}>
          <ListItemIcon><Brain size={16} /></ListItemIcon>
          <ListItemText primary={catalogText("additional.7ad33ef0f9a9")} />
        </MenuItem>
        {onSeparateWindow && (
          <MenuItem
            dense
            onClick={() => {
              close();
              onSeparateWindow();
            }}
          >
            <ListItemIcon>
              <ExternalLink size={16} />
            </ListItemIcon>
            <ListItemText primary={catalogText("additional.1599f6b27f8d")} />
          </MenuItem>
        )}
        <MenuItem dense onClick={shutDownComfy}>
          <ListItemIcon>
            <PowerOff size={16} />
          </ListItemIcon>
          <ListItemText
            primary={catalogText("additional.b4c7d6d335cd")}
            secondary={catalogText("additional.4e90a61abf42")}
          />
        </MenuItem>
        <MenuItem
          dense
          onClick={() => {
            close();
            onClear();
          }}
          sx={{ color: "error.main" }}
        >
          <ListItemIcon sx={{ color: "inherit" }}>
            <Trash2 size={16} />
          </ListItemIcon>
          <ListItemText primary="Sohbeti temizle" />
        </MenuItem>
      </Menu>
      {identity && <StageIdentityDialog initial={identity} onClose={() => setIdentity(null)} />}
      {memoryOpen && <MemoryDialog onClose={() => setMemoryOpen(false)} />}
    </>
  );
}
