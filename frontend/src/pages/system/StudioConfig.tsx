import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { useEffect, useState } from "react";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Dialog,
  DialogActions, DialogContent, DialogTitle, Divider, IconButton, InputAdornment, MenuItem, Stack,
  TextField, Typography, useMediaQuery, useTheme,
} from "@mui/material";
import { ChevronDown, FileSearch, FolderOpen, X } from "lucide-react";
import { api } from "../../api/client";

type Config = { schema_version: number; comfyui: Record<string, string | string[] | Record<string, string>>; llm: Record<string, string | Record<string, string>>; storage: Record<string, string> };
type Settings = { config: Config; path: string };
type Check = { name: string; ok: boolean; required: boolean };
type Notice = { text: string; severity: "success" | "error" | "info" };

const basicFields = [
  ["comfyui", "root"], ["comfyui", "python"],
  ["comfyui", "profile"],
  ["storage", "output_directory"],
] as const;
const advancedFields = [
  ["comfyui", "launch_args"],
  ["comfyui", "model_files"],
] as const;
const llmFields = [
  ["llm", "server_executable"], ["llm", "models_directory"],
  ["llm", "mmproj"], ["llm", "omni_mmproj"], ["llm", "gpu_device"],
  ["llm", "model_paths"], ["llm", "projection_paths"],
] as const;

const fields = [...basicFields, ...advancedFields, ...llmFields];
type Field = (typeof fields)[number];
type FieldKey = Field[1];
const jsonExamples: Partial<Record<FieldKey, string>> = {
  launch_args: '["--lowvram"]',
  model_files: '{"vae/default.safetensors": "vae/alternate.safetensors"}',
  model_paths: '{"qwen": "/models/qwen.gguf"}',
  projection_paths: '{"qwen": "/models/mmproj.gguf"}',
};
const profiles = [
  ["auto", "Otomatik"], ["amd", "AMD"],
  ["nvidia", "NVIDIA"], ["cpu", "Yalnızca işlemci"],
] as const;
const pathKinds: Partial<Record<FieldKey, "directory" | "file">> = {
  root: "directory", python: "file", output_directory: "directory",
  server_executable: "file", models_directory: "directory", mmproj: "file", omni_mmproj: "file",
};

function makeConfig(values: Record<string, string>): Config {
  const config: Config = { schema_version: 1, comfyui: {}, llm: {}, storage: {} };
  for (const [section, key] of fields) {
    const label = catalogText("configUi.fields." + key);
    const value = (values[`${section}.${key}`] || "").trim();
    if (!value) continue;
    if (key === "launch_args" || key === "model_paths" || key === "projection_paths" || key === "model_files") {
      let parsed: unknown;
      try { parsed = JSON.parse(value); }
      catch { throw new Error(catalogText("configUi.invalidJson", { label })); }
      if (key === "launch_args") {
        if (!Array.isArray(parsed) || !parsed.every((arg) => typeof arg === "string" && arg)) {
          throw new Error(catalogText("configUi.textList", { label }));
        }
        config.comfyui[key] = parsed;
      } else {
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed) || !Object.values(parsed).every((path) => typeof path === "string")) {
          throw new Error(catalogText("configUi.pathObject", { label }));
        }
        if (section === "comfyui") config.comfyui[key] = parsed as Record<string, string>;
        else config.llm[key] = parsed as Record<string, string>;
      }
    } else if (section === "comfyui") config.comfyui[key] = value;
    else if (section === "llm") config.llm[key] = value;
    else config.storage[key] = value;
  }
  return config;
}

export function StudioConfig() {
  const { t: translateUi } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down("sm"));
  const [available, setAvailable] = useState(false);
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState<Record<string, string>>({});
  const [path, setPath] = useState("");
  const [notice, setNotice] = useState<Notice | null>(null);
  const [checks, setChecks] = useState<Check[] | null>(null);
  const [busy, setBusy] = useState(false);

  function close() {
    if (busy) return;
    setOpen(false);
    setNotice(null);
  }

  useEffect(() => {
    let active = true;
    api<Settings>("/api/studio_config").then(() => { if (active) setAvailable(true); }).catch(() => {});
    return () => { active = false; };
  }, []);

  async function show() {
    setBusy(true);
    setNotice(null);
    try {
      const result = await api<Settings>("/api/studio_config");
      setValues(Object.fromEntries(fields.map(([section, key]) => {
        const value = result.config[section][key];
        return [`${section}.${key}`, value && typeof value === "object" ? JSON.stringify(value, null, 2) : value || ""];
      })));
      setPath(result.path);
      setOpen(true);
    } catch (error) {
      setNotice({ severity: "error", text: (error as Error).message });
    } finally { setBusy(false); }
  }

  async function submit(save: boolean) {
    setBusy(true);
    setNotice(null);
    try {
      const config = makeConfig(values);
      await api(save ? "/api/studio_config" : "/api/studio_config/validate", config);
      if (save) {
        setOpen(false);
        setNotice({ severity: "success", text: catalogText("configUi.saved") });
      } else setNotice({ severity: "success", text: catalogText("configUi.valid") });
    } catch (error) { setNotice({ severity: "error", text: (error as Error).message }); }
    finally { setBusy(false); }
  }

  async function check() {
    setBusy(true);
    setNotice(null);
    setChecks(null);
    try {
      const result = await api<{ checks: Check[] }>("/api/studio_config/check");
      setChecks(result.checks);
    } catch (error) { setNotice({ severity: "error", text: (error as Error).message }); }
    finally { setBusy(false); }
  }

  async function choosePath(id: string, kind: "directory" | "file", initial: string) {
    setBusy(true);
    setNotice({ severity: "info", text: catalogText("configUi.usePicker") });
    try {
      const { path: selected } = await api<{ path: string | null }>("/api/studio_config/pick_path", { kind, initial });
      if (selected) setValues((previous) => ({ ...previous, [id]: selected }));
      setNotice(null);
    } catch (error) {
      setNotice({ severity: "error", text: (error as Error).message });
    } finally {
      setBusy(false);
    }
  }

  function renderField([section, key]: Field) {
    const id = `${section}.${key}`;
    const label = catalogText("configUi.fields." + key);
    const value = values[id] || "";
    const example = jsonExamples[key];
    const profile = key === "profile";
    const kind = pathKinds[key];
    return <TextField key={id} id={`studio-config-${key}`} label={label} size="small" fullWidth
      value={profile ? value || "auto" : value} disabled={busy} select={profile} multiline={Boolean(example)}
      minRows={example ? 2 : undefined} maxRows={example ? 7 : undefined}
      placeholder={example} slotProps={{
        inputLabel: { shrink: true },
        input: kind ? {
          endAdornment: <InputAdornment position="end">
            <Button size="small" color="inherit" disabled={busy} aria-label={catalogText("additional.t222c901616f0", { v0: (label) })}
              startIcon={kind === "directory" ? <FolderOpen size={15} /> : <FileSearch size={15} />}
              onClick={() => choosePath(id, kind, value)} sx={{ minWidth: 0, px: 0.75, whiteSpace: "nowrap" }}>
              {translateUi("ui.select")}
            </Button>
          </InputAdornment>,
        } : undefined,
      }}
      helperText={key === "output_directory" ? translateUi("ui.existingFilesStayInTheirOriginalFolder") : example && `Örnek ${example}`}
      onChange={(event) => {
        const next = event.target.value;
        setValues((previous) => ({ ...previous, [id]: next }));
        setNotice(null);
      }}>
      {profile && profiles.map(([option, name]) => <MenuItem key={option} value={option}>{name}</MenuItem>)}
    </TextField>;
  }

  if (!available) return null;
  return <Stack spacing={1}>
    <Button variant="outlined" disabled={busy} onClick={show}>{translateUi("ui.openLocalSettings")}</Button>
    <Button disabled={busy} onClick={check}>Kurulumu denetle</Button>
    {notice && !open && <Alert severity={notice.severity}>{notice.text}</Alert>}
    {checks && <Stack spacing={0.5}>
      {checks.map((item) => <Alert key={item.name} severity={item.ok ? "success" : item.required ? "error" : "info"}>
        {item.name} · {item.ok ? translateUi("system.ready") : translateUi("ui.notFound")}{item.required ? " (zorunlu)" : ""}
      </Alert>)}
    </Stack>}
    <Dialog open={open} onClose={close} fullWidth fullScreen={fullScreen} maxWidth="sm"
      aria-labelledby="studio-config-title" scroll="paper">
      <DialogTitle id="studio-config-title" sx={{ pr: 7 }}>
        {translateUi("ui.studioSettings")}
        <IconButton aria-label="Kapat" disabled={busy} onClick={close} size="small"
          sx={{ position: "absolute", top: 14, right: 16 }}><X size={20} /></IconButton>
      </DialogTitle>
      <DialogContent dividers>
        <Stack spacing={2.5}>
          <Box component="section" aria-labelledby="studio-config-basic">
            <Typography id="studio-config-basic" component="h3" variant="subtitle1" sx={{ mb: 2 }}>
              {translateUi("ui.comfyuiAndOutputs")}
            </Typography>
            <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
              {basicFields.map(renderField)}
            </Box>
          </Box>
          <Box>
            <Accordion disableGutters elevation={0} variant="outlined">
              <AccordionSummary id="studio-config-advanced" aria-controls="studio-config-advanced-panel"
                expandIcon={<ChevronDown size={18} />}>{translateUi("ui.advancedComfyuiSettings")}</AccordionSummary>
              <AccordionDetails><Stack spacing={2}>{advancedFields.map(renderField)}</Stack></AccordionDetails>
            </Accordion>
            <Accordion disableGutters elevation={0} variant="outlined">
              <AccordionSummary id="studio-config-llm" aria-controls="studio-config-llm-panel"
                expandIcon={<ChevronDown size={18} />}>{translateUi("ui.languageModelOptional")}</AccordionSummary>
              <AccordionDetails><Stack spacing={2}>{llmFields.map(renderField)}</Stack></AccordionDetails>
            </Accordion>
          </Box>
          <Divider />
          <Box>
            <Typography variant="body2" color="text.secondary">
              {translateUi("ui.blankFieldsUseDefaultValuesEnvironmentVariablesTake")}
            </Typography>
            <Typography component="p" variant="caption" color="text.secondary" sx={{ mt: 0.75, overflowWrap: "anywhere" }}>
              {translateUi("ui.settingsFile")}{' '}{path}
            </Typography>
          </Box>
        </Stack>
      </DialogContent>
      {notice && <Alert severity={notice.severity} sx={{ mx: 2, mt: 1 }}>{notice.text}</Alert>}
      <DialogActions sx={{ px: 2, py: 1.5 }}>
        <Button disabled={busy} onClick={close} sx={{ mr: "auto" }}>{translateUi("ui.cancel")}</Button>
        <Button disabled={busy} onClick={() => submit(false)}>{translateUi("ui.validateSettings")}</Button>
        <Button variant="contained" disabled={busy} onClick={() => submit(true)}>Kaydet</Button>
      </DialogActions>
    </Dialog>
  </Stack>;
}
