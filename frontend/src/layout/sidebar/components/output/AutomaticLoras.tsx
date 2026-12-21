import { translateUi as catalogText } from "../../../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Alert,
  Autocomplete,
  Button,
  IconButton,
  Switch,
  TextField,
  Typography,
} from "@mui/material";
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import {
  fetchKreaLoras,
  fetchAutomaticKreaLoras,
  saveAutomaticKreaLoras,
  type KreaLora,
  type AutomaticKreaLora,
} from "../../../../api/endpoints";
import { Stack } from "../../../../components/Stack";
import { Label } from "../../../../components/ui";

export function AutomaticLoras() {
  const { t: translateUi } = useTranslation();
  const [katalog, setKatalog] = useState<KreaLora[]>([]);
  const [record, setRecord] = useState<AutomaticKreaLora[] | null>(null);
  const [list, setList] = useState<AutomaticKreaLora[]>([]);
  const [allGruplar, setAllGruplar] = useState(false);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let iptal = false;
    Promise.all([fetchKreaLoras(), fetchAutomaticKreaLoras()])
      .then(([loras, settings]) => {
        if (iptal) return;
        setKatalog(loras);
        setRecord(settings);
        setList(settings);
      })
      .catch((err: Error) => {
        if (!iptal) setError(err.message);
      });
    return () => {
      iptal = true;
    };
  }, []);

  const options = katalog.filter(
    (l) =>
      (allGruplar || l.grup === "style") &&
      !list.some((selected) => selected.dosya === l.dosya),
  );
  const degisti = JSON.stringify(list) !== JSON.stringify(record);

  const save = async () => {
    setKaydediliyor(true);
    setError("");
    try {
      const result = await saveAutomaticKreaLoras(list);
      setRecord(result);
      setList(result);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setKaydediliyor(false);
    }
  };

  return (
    <Stack gap={1.25}>
      <Label>Krea · Otomatik LoRA’lar</Label>
      {error && <Alert severity="error">{error}</Alert>}
      {record ? (
        <>
          {list.map((l) => {
            const bulunan = katalog.find((item) => item.dosya === l.dosya);
            const name = bulunan?.ad ?? l.dosya.replace(/\.safetensors$/, "");
            const change = (value: Partial<AutomaticKreaLora>) =>
              setList((previous) =>
                previous.map((item) =>
                  item.dosya === l.dosya ? { ...item, ...value } : item,
                ),
              );
            return (
              <Stack key={l.dosya} direction="row" alignItems="center" gap={1}>
                <Switch
                  size="small"
                  checked={l.aktif}
                  disabled={kaydediliyor}
                  slotProps={{
                    input: { "aria-label": `${name} otomatik uygulansın` },
                  }}
                  onChange={(_, active) => change({ aktif: active })}
                />
                <Typography
                  variant="body2"
                  sx={{ flex: 1, overflowWrap: "anywhere" }}
                >
                  {name}
                  {!bulunan && (
                    <Typography
                      component="span"
                      variant="caption"
                      sx={{ display: "block" }}
                    >
                      {translateUi("ui.fileNotFound")}
                    </Typography>
                  )}
                </Typography>
                <TextField
                  size="small"
                  type="number"
                  label={translateUi("ui.strength")}
                  value={Number.isFinite(l.guc) ? l.guc : ""}
                  disabled={kaydediliyor}
                  slotProps={{
                    htmlInput: { step: 0.05, "aria-label": `${name} gücü` },
                  }}
                  sx={{ width: 88 }}
                  onChange={(e) =>
                    change({
                      guc: e.target.value === "" ? NaN : Number(e.target.value),
                    })
                  }
                />
                <IconButton
                  size="small"
                  aria-label={catalogText("additional.t4d0bc387d10d", { v0: (name) })}
                  disabled={kaydediliyor}
                  onClick={() =>
                    setList((previous) =>
                      previous.filter((item) => item.dosya !== l.dosya),
                    )
                  }
                >
                  <Trash2 size={16} />
                </IconButton>
              </Stack>
            );
          })}
          <Stack direction="row" alignItems="center" gap={1}>
            <Autocomplete
              options={options}
              getOptionLabel={(l) => l.ad}
              value={null}
              blurOnSelect
              disabled={kaydediliyor}
              size="small"
              sx={{ flex: 1 }}
              noOptionsText="Eklenebilecek LoRA yok"
              renderInput={(params) => (
                <TextField
                  {...params}
                  label={allGruplar ? "LoRA ekle" : translateUi("ui.addAStyleLora")}
                />
              )}
              onChange={(_, l) => {
                if (l)
                  setList((previous) => [
                    ...previous,
                    {
                      dosya: l.dosya,
                      guc: l.varsayilan_guc ?? 0.6,
                      aktif: true,
                    },
                  ]);
              }}
            />
            <Button
              aria-pressed={allGruplar}
              size="small"
              onClick={() => setAllGruplar(!allGruplar)}
            >
              {allGruplar ? translateUi("ui.styleOnly") : translateUi("ui.allGroups")}
            </Button>
          </Stack>
          <Button
            variant="contained"
            size="small"
            sx={{ alignSelf: "flex-end" }}
            disabled={
              !degisti ||
              kaydediliyor ||
              list.some((l) => !Number.isFinite(l.guc))
            }
            onClick={save}
          >
            {kaydediliyor ? "Kaydediliyor…" : translateUi("ui.saveAutomaticLoras")}
          </Button>
        </>
      ) : (
        !error && <Typography variant="caption">{translateUi("loading")}</Typography>
      )}
    </Stack>
  );
}
