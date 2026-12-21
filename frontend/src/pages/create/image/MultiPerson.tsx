import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { LoraMiniCard } from "../../lora/components/LoraMiniCard";
import { fetchLoraList } from "../../lora/data/loraCache";
import {
  Alert,
  Box,
  Button,
  Chip,
  IconButton,
  MenuItem,
  Slider,
  TextField,
  Typography,
} from "@mui/material";
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Copy,
  Plus,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../../api/client";
import { type KreaLora } from "../../../api/endpoints";
import { TwoColumnLayout, ProductionCard } from "../components/ProductionCard";
import { Stack } from "../../../components/Stack";
import { showNotification } from "../../../state/notifications";
import { refreshStatus } from "../../../state/status";
import { getImageOutputSettings, normalizeStoredRatio, useDraft, type Draft } from "../../../state/draft";
import { ImageBatch } from "./ImageBatch";

const IK_BOYUTLAR = ["4:3", "3:2", "16:9", "21:9", "1:1", "3:4", "9:16", "16:3"];
const IK_KISI_GUC = 1.3;
const IK_LORA_GRUP: Record<string, string> = {
  character: "Karakter",
  clothing: "Kıyafet",
  style: "Stil",
  nsfw: "Yetişkin",
};
const IK_RENK = ["var(--legacy-hex-4f8ff0)", "var(--legacy-hex-e0609a)", "var(--legacy-hex-45b87a)", "var(--legacy-hex-e0a040)"];
const IK_SAYI = ["", "", "Two", "Three", "Four"];
const IK_KONUM: Record<number, [string, string][]> = {
  2: [
    ["on the left side", "Sol"],
    ["on the right side", "Sağ"],
  ],
  3: [
    ["on the left side", "Sol"],
    ["in the center", "Orta"],
    ["on the right side", "Sağ"],
  ],
  4: [
    ["on the far left", "En sol"],
    ["left of center", "Orta sol"],
    ["right of center", "Orta sağ"],
    ["on the far right", "En sağ"],
  ],
};
type IkYon = "yatay" | "dikey";
const IK_DIKEY: Record<number, [string, string][]> = {
  2: [
    ["at the top", "Üst"],
    ["at the bottom", "Alt"],
  ],
  3: [
    ["at the top", "Üst"],
    ["in the center", "Orta"],
    ["at the bottom", "Alt"],
  ],
  4: [
    ["at the very top", "En üst"],
    ["above center", "Orta üst"],
    ["below center", "Orta alt"],
    ["at the very bottom", "En alt"],
  ],
};
const ikSahne = (n: number, yon: IkYon = "yatay") =>
  `${IK_SAYI[n]} adult women ${yon === "yatay" ? "standing side by side" : "arranged from top to bottom"} in a bright living room, candid amateur smartphone photo, upper body, all looking at the camera.`;
type IkLora = { dosya: string; guc: number };
type IkKisi = { prompt: string; loralar: IkLora[] };
type IkForm = {
  boyut: string;
  adet: number;
  kisiler: IkKisi[];
  sahne: string;
  yon: IkYon;
  sinirlar?: number[];
  maske_modu?: "sabit" | "adaptif";
};

// ikForm: eski sol/sag taslagi da donusur (taslak yazilirken cagrilir)
function ikForm(t: Draft): IkForm {
  const f = ((t.iki as Record<string, unknown>) ||= {}) as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  f.boyut = normalizeStoredRatio(f.boyut) ?? "4:3";
  f.adet ??= 1;
  if (!f.kisiler) {
    f.kisiler = ["sol", "sag"].map((k) => {
      const x = f[k] || {};
      return {
        prompt: x.prompt || "",
        loralar:
          x.loralar ||
          (x.lora ? [{ dosya: x.lora, guc: f.guc || IK_KISI_GUC }] : []),
      };
    });
    delete f.sol;
    delete f.sag;
    delete f.guc;
  }
  f.yon ??= "yatay";
  f.sahne ??= ikSahne(f.kisiler.length, f.yon);
  return f as IkForm;
}
// okuma icin (taslagi degistirmeden)
function ikOku(t: Draft): IkForm {
  const f = (t.iki || {}) as Partial<IkForm>;
  const kisiler = f.kisiler ?? [
    { prompt: "", loralar: [] },
    { prompt: "", loralar: [] },
  ];
  return {
    boyut: normalizeStoredRatio(f.boyut) ?? "4:3",
    adet: f.adet ?? 1,
    kisiler,
    sahne: f.sahne ?? ikSahne(kisiler.length, f.yon),
    yon: f.yon ?? "yatay",
    sinirlar: f.sinirlar,
    maske_modu: f.maske_modu,
  };
}
const konum = (n: number, i: number, yon: IkYon) =>
  (yon === "dikey" ? IK_DIKEY : IK_KONUM)[n][i];
// kisi sayisi degisince sahnedeki sayi kelimesi ve tariflerdeki konum kelimesi yeni duzene uyar
function ikDuzenle(f: IkForm, oldN: number, oldYon: IkYon) {
  const n = f.kisiler.length;
  if (n !== oldN) delete f.sinirlar;
  if (f.sahne === ikSahne(oldN, oldYon)) f.sahne = ikSahne(n, f.yon);
  else if (f.sahne.startsWith(IK_SAYI[oldN] + " "))
    f.sahne = IK_SAYI[n] + f.sahne.slice(IK_SAYI[oldN].length);
  const eskiler = (oldYon === "dikey" ? IK_DIKEY : IK_KONUM)[oldN].map(
    (k) => k[0],
  );
  f.kisiler.forEach((k, i) => {
    const m = k.prompt.match(/The woman ([a-z ]+) of the image\./);
    if (m && eskiler.includes(m[1]))
      k.prompt = k.prompt.replace(
        m[0],
        `The woman ${konum(n, i, f.yon)[0]} of the image.`,
      );
  });
}

export function MultiPerson() {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const [list, setList] = useState<KreaLora[]>(),
    [timeout, setWait] = useState(false);
  const [active, setActive] = useState(0);
  useEffect(() => {
    fetchLoraList()
      .then((loras) =>
        setList(loras.filter((l) => l.grup === "character")),
      )
      .catch(() => showNotification(catalogText("additional.6c2f80adb1ce"), true));
  }, []);
  const f = ikOku(t),
    n = f.kisiler.length;
  const activeBolge = Math.min(active, n - 1);
  const dikey = f.yon === "dikey";
  const maskeModu = f.maske_modu ?? (f.sinirlar ? "sabit" : "adaptif");
  const sinirlar =
    f.sinirlar ??
    Array.from({ length: n - 1 }, (_, i) => Math.round(((i + 1) * 100) / n));
  const kenarlar = [0, ...sinirlar, 100];
  const izler = kenarlar
    .slice(1)
    .map((last, i) => `minmax(0, ${last - kenarlar[i]}fr)`)
    .join(" ");
  const kuruluMu = (l: IkLora) => list?.some((b) => b.dosya === l.dosya);
  const info = (file: string) =>
    list?.find((l) => l.dosya === file) ||
    ({
      dosya: file,
      ad: file.replace(/\.safetensors$/, ""),
      tetik: "",
      not: "",
      varsayilan_guc: null,
    } as KreaLora);
  const name = (k: IkKisi) => {
    const lora = k.loralar.find((l) => info(l.dosya).grup === "character");
    return lora
      ? info(lora.dosya).ad.replace(/^krea2_/, "")
      : "Karakter seçilmedi";
  };
  const write = (fn: (f: IkForm) => void, oldN?: number) =>
    update((x) => {
      const g = ikForm(x);
      fn(g);
      if (oldN !== undefined) ikDuzenle(g, oldN, f.yon);
    });
  const [en, boy] = f.boyut.split("_")[0].split(":").map(Number);
  const ratio = en / boy;

  // uyarilar (2026-12-06 testleri)
  const say: Record<string, number> = {},
    warning: string[] = [];
  f.kisiler.forEach((k) =>
    k.loralar.forEach((l) => {
      if (info(l.dosya).grup === "character") say[l.dosya] = (say[l.dosya] || 0) + 1;
    }),
  );
  for (const [d, c] of Object.entries(say))
    if (c > 1)
      warning.push(
        `${info(d).ad} ${c} bölgede kullanılıyor. Görsel bozulursa LoRA gücünü düşür.`,
      );

  const isAyarlari = {
    sahne: f.sahne.trim(),
    boyut: f.boyut,
    adet: f.adet,
    mp: getImageOutputSettings(t).mp,
    yon: f.yon,
    sinirlar: f.sinirlar,
    maske_modu: maskeModu,
    bolgeler: f.kisiler.map((k) => ({
      prompt: k.prompt.trim(),
      loralar: k.loralar.filter(kuruluMu),
    })),
  };

  const send = async () => {
    const eksik = f.kisiler.findIndex((k) => !k.prompt.trim());
    if (eksik >= 0) {
      setActive(eksik);
      return showNotification(
        catalogText("additional.tc43d508add5b", { v0: (konum(n, eksik, f.yon)[1]) }),
        true,
      );
    }
    if (!f.sahne.trim()) return showNotification(catalogText("additional.11d752b5af67"), true);
    setWait(true);
    try {
      const r = await api<{ adet: number }>("/api/bolgesel", isAyarlari);
      showNotification(catalogText("additional.t47263a541a79", { v0: (r.adet) }));
      refreshStatus();
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setWait(false);
  };

  return (
    <TwoColumnLayout
      sol={
        <>
          <ProductionCard
            no={1}
            ust={catalogText("additional.7099168c0f4e")}
            baslik={catalogText("additional.9762342c1cb7")}
            sag={
              n < 4 && (
                <Button
                  size="small"
                  variant="outlined"
                  startIcon={<Plus size={14} />}
                  onClick={() => {
                    write((g) => {
                      g.kisiler.push({ prompt: "", loralar: [] });
                    }, n);
                    setActive(n);
                  }}
                >
                  {translateUi("ui.addRegion")}
                </Button>
              )
            }
          >
            <Stack direction="row" gap={0.75} flexWrap="wrap" sx={{ mb: 1.5 }}>
              {f.kisiler.map((k, i) => (
                <Chip
                  key={i}
                  label={`${konum(n, i, f.yon)[1]} · ${name(k)}`}
                  variant={i === activeBolge ? "filled" : "outlined"}
                  aria-pressed={i === activeBolge}
                  sx={{
                    borderColor: IK_RENK[i],
                    ...(i === activeBolge && { bgcolor: `${IK_RENK[i]}40` }),
                  }}
                  onClick={() => setActive(i)}
                />
              ))}
            </Stack>
            {warning.length > 0 && (
              <Alert severity="warning" sx={{ mb: 2 }}>
                {warning.map((u, i) => (
                  <div key={i}>{u}</div>
                ))}
              </Alert>
            )}
            <Box>
              {f.kisiler.map((k, i) => {
                if (i !== activeBolge) return null;
                const selected = new Set(k.loralar.map((l) => l.dosya));
                return (
                  <Box
                    key={i}
                    sx={{
                      border: 1,
                      borderColor: "divider",
                      borderLeft: `3px solid ${IK_RENK[i]}`,
                      borderRadius: 1,
                      p: 1.5,
                    }}
                  >
                    <Stack direction="row" alignItems="center" sx={{ mb: 1 }}>
                      <Typography variant="body2" sx={{ flex: 1 }}>
                        {konum(n, i, f.yon)[1]} · <b>{name(k)}</b>
                      </Typography>
                      {i > 0 && (
                        <IconButton
                          size="small"
                          aria-label={dikey ? translateUi("ui.moveUp") : "Sola al"}
                          title={dikey ? translateUi("ui.moveUp") : "Sola al"}
                          onClick={() => {
                            write((g) => {
                              [g.kisiler[i], g.kisiler[i - 1]] = [
                                g.kisiler[i - 1],
                                g.kisiler[i],
                              ];
                            }, n);
                            setActive(i - 1);
                          }}
                        >
                          {dikey ? (
                            <ChevronUp size={14} />
                          ) : (
                            <ChevronLeft size={14} />
                          )}
                        </IconButton>
                      )}
                      {i < n - 1 && (
                        <IconButton
                          size="small"
                          aria-label={dikey ? translateUi("ui.moveDown") : translateUi("ui.moveRight")}
                          title={dikey ? translateUi("ui.moveDown") : translateUi("ui.moveRight")}
                          onClick={() => {
                            write((g) => {
                              [g.kisiler[i], g.kisiler[i + 1]] = [
                                g.kisiler[i + 1],
                                g.kisiler[i],
                              ];
                            }, n);
                            setActive(i + 1);
                          }}
                        >
                          {dikey ? (
                            <ChevronDown size={14} />
                          ) : (
                            <ChevronRight size={14} />
                          )}
                        </IconButton>
                      )}
                      {n < 4 && (
                        <IconButton
                          size="small"
                          title={translateUi("ui.duplicateThisPerson")}
                          onClick={() => {
                            write((g) => {
                              g.kisiler.splice(
                                i + 1,
                                0,
                                structuredClone(g.kisiler[i]),
                              );
                            }, n);
                            setActive(i + 1);
                          }}
                        >
                          <Copy size={14} />
                        </IconButton>
                      )}
                      {n > 2 && (
                        <IconButton
                          size="small"
                          title={translateUi("ui.removePerson")}
                          onClick={() => {
                            write((g) => {
                              g.kisiler.splice(i, 1);
                            }, n);
                            setActive(Math.min(i, n - 2));
                          }}
                        >
                          <X size={14} />
                        </IconButton>
                      )}
                    </Stack>
                    <Stack gap={0.75} sx={{ mb: 1 }}>
                      {k.loralar.map((l, j) => {
                        if (!kuruluMu(l)) return null;
                        const b = info(l.dosya);
                        return (
                          <Stack
                            key={j}
                            direction="row"
                            gap={1}
                            alignItems="center"
                            title={b.not || ""}
                          >
                            <Box sx={{ flex: 1, minWidth: 0 }}>
                              <LoraMiniCard l={b} secili guc={l.guc} onClick={() => setActive(i)} />
                            </Box>
                            <TextField
                              size="small"
                              type="number"
                              value={l.guc}
                              slotProps={{
                                htmlInput: {
                                  step: 0.1,
                                  min: -3,
                                  max: 3,
                                  "aria-label": "güç",
                                },
                              }}
                              sx={{ width: 80 }}
                              onChange={(e) =>
                                write((g) => {
                                  g.kisiler[i].loralar[j].guc =
                                    Number(e.target.value) || 0;
                                })
                              }
                            />
                            <IconButton
                              size="small"
                              aria-label={translateUi("ui.removeLora")}
                              onClick={() =>
                                write((g) => {
                                  g.kisiler[i].loralar.splice(j, 1);
                                })
                              }
                            >
                              <X size={14} />
                            </IconButton>
                          </Stack>
                        );
                      })}
                    </Stack>
                    {(list?.length ?? 0) > 0 &&
                      k.loralar.filter(kuruluMu).length < 6 && (
                        <TextField
                          select
                          size="small"
                          fullWidth
                          value=""
                          label={translateUi("ui.addACharacterLora")}
                          sx={{ mb: 1 }}
                          onChange={(e) => {
                            const b = info(e.target.value);
                            write((g) => {
                              const K = g.kisiler[i];
                              K.loralar = K.loralar.filter(kuruluMu);
                              K.loralar.push({
                                dosya: b.dosya,
                                guc: b.grup === "character" && b.tetik
                                  ? IK_KISI_GUC
                                  : (b.varsayilan_guc ?? 1),
                              });
                              if (b.grup === "character" && b.tetik && !K.prompt.trim())
                                K.prompt = `Photo of ${b.tetik}. The woman ${konum(g.kisiler.length, i, g.yon)[0]} of the image.`;
                            });
                          }}
                        >
                          {list
                            ?.filter((l) => !selected.has(l.dosya))
                            .map((l) => (
                              <MenuItem key={l.dosya} value={l.dosya}>
                                {l.ad} · {IK_LORA_GRUP[l.grup] ?? l.grup}
                                {l.tetik ? ` · ${l.tetik}` : ""}
                              </MenuItem>
                            ))}
                        </TextField>
                      )}
                    <TextField
                      multiline
                      minRows={3}
                      fullWidth
                      size="small"
                      value={k.prompt}
                      placeholder={translateUi("ui.describeThisPersonInEnglishHairOutfitAnd")}
                      onChange={(e) =>
                        write((g) => {
                          g.kisiler[i].prompt = e.target.value;
                        })
                      }
                    />
                  </Box>
                );
              })}
            </Box>
          </ProductionCard>
          <ProductionCard no={2} ust="Sahne" baslik="Ortak sahne">
            <TextField
              multiline
              minRows={2}
              fullWidth
              value={f.sahne}
              onChange={(e) =>
                write((g) => {
                  g.sahne = e.target.value;
                })
              }
            />
            <Typography variant="caption" component="div" sx={{ mt: 1 }}>
              {translateUi("ui.describeTheSettingLightingFramingAndNumberOf")}
            </Typography>
          </ProductionCard>
        </>
      }
      sag={
        <>
          <ProductionCard no={3} ust={catalogText("additional.f97175b38381")} baslik={catalogText("additional.ebc4414f672c")}>
            <Stack direction="row" gap={0.75} flexWrap="wrap" sx={{ mb: 1.5 }}>
              {(["yatay", "dikey"] as const).map((yon) => (
                <Chip
                  key={yon}
                  size="small"
                  label={yon === "yatay" ? "Yan yana" : "Alt alta"}
                  color={f.yon === yon ? "primary" : "default"}
                  variant={f.yon === yon ? "filled" : "outlined"}
                  aria-pressed={f.yon === yon}
                  onClick={() =>
                    write((g) => {
                      g.yon = yon;
                    }, n)
                  }
                />
              ))}
            </Stack>
            <Stack direction="row" gap={0.75} flexWrap="wrap" sx={{ mb: 1.5 }}>
              {(["sabit", "adaptif"] as const).map((mod) => (
                <Chip
                  key={mod}
                  size="small"
                  label={mod === "sabit" ? "Sabit maske" : "Adaptif maske"}
                  color={maskeModu === mod ? "primary" : "default"}
                  variant={maskeModu === mod ? "filled" : "outlined"}
                  aria-pressed={maskeModu === mod}
                  onClick={() => write((g) => { g.maske_modu = mod; })}
                />
              ))}
            </Stack>
            <Box
              sx={{
                display: "grid",
                gridTemplateColumns: dikey ? "1fr" : izler,
                gridTemplateRows: dikey ? izler : "1fr",
                width: `min(100%, ${220 * ratio}px)`,
                aspectRatio: String(ratio),
                mx: "auto",
                borderRadius: 1,
                overflow: "hidden",
                maxWidth: "100%",
              }}
            >
              {f.kisiler.map((k, i) => (
                <Box
                  key={i}
                  component="button"
                  type="button"
                  aria-label={catalogText("additional.tfb5d177b0a79", { v0: (konum(n, i, f.yon)[1]) })}
                  aria-pressed={i === activeBolge}
                  onClick={() => setActive(i)}
                  sx={{
                    border: 0,
                    color: "text.primary",
                    bgcolor: `${IK_RENK[i]}33`,
                    [dikey ? "borderTop" : "borderLeft"]: i
                      ? `1px solid ${IK_RENK[i]}`
                      : "none",
                    outline:
                      i === activeBolge ? `2px solid ${IK_RENK[i]}` : undefined,
                    outlineOffset: -2,
                    cursor: "pointer",
                    minHeight: 0,
                    overflow: "hidden",
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    justifyContent: "center",
                    p: 0.5,
                    minWidth: 0,
                  }}
                >
                  <Typography
                    sx={{
                      fontWeight: 600,
                      color: IK_RENK[i],
                      fontSize: 13,
                      maxWidth: "100%",
                    }}
                    noWrap
                  >
                    {name(k)}
                  </Typography>
                </Box>
              ))}
            </Box>
            <Stack gap={0.75} sx={{ mt: 1.5 }}>
              {sinirlar.map((limit, i) => (
                <Box key={i} sx={{ px: 1 }}>
                  <Stack direction="row" justifyContent="space-between">
                    <Typography variant="caption" color="text.secondary">
                      {konum(n, i, f.yon)[1]} / {konum(n, i + 1, f.yon)[1]}
                    </Typography>
                    <Typography variant="caption">%{limit}</Typography>
                  </Stack>
                  <Slider
                    size="small"
                    aria-label={catalogText("additional.t7174f4f308b1", { v0: (i + 1) })}
                    disabled={kenarlar[i + 2] - kenarlar[i] === 10}
                    value={limit}
                    min={kenarlar[i] + 5}
                    max={kenarlar[i + 2] - 5}
                    valueLabelDisplay="auto"
                    valueLabelFormat={(v) => `%${v}`}
                    onChange={(_, value: number) =>
                      write((g) => {
                        g.sinirlar = sinirlar.map((x, j) =>
                          j === i ? value : x,
                        );
                      })
                    }
                  />
                </Box>
              ))}
              {f.sinirlar && (
                <Button
                  size="small"
                  onClick={() =>
                    write((g) => {
                      delete g.sinirlar;
                    })
                  }
                >
                  {translateUi("ui.divideEvenly")}
                </Button>
              )}
            </Stack>
          </ProductionCard>
          <ProductionCard no={4} ust={catalogText("additional.373116738f48")} baslik="Oran ve adet">
            <Stack gap={2}>
              <Stack direction="row" gap={0.5} flexWrap="wrap">
                {IK_BOYUTLAR.map((k) => (
                  <Chip
                    key={k}
                    size="small"
                    label={k}
                    color={k === f.boyut ? "primary" : "default"}
                    variant={k === f.boyut ? "filled" : "outlined"}
                    onClick={() =>
                      write((g) => {
                        g.boyut = k;
                      })
                    }
                  />
                ))}
              </Stack>
              <TextField
                size="small"
                type="number"
                label="Adet"
                value={f.adet}
                sx={{ width: 100 }}
                slotProps={{ htmlInput: { min: 1, max: 6 } }}
                onChange={(e) =>
                  write((g) => {
                    g.adet = Math.min(6, Math.max(1, +e.target.value || 1));
                  })
                }
              />
            </Stack>
          </ProductionCard>
          <ImageBatch bolgeselOrnek={isAyarlari} />
          <Button
            variant="contained"
            size="large"
            disabled={timeout || !list}
            onClick={send}
          >
            {translateUi("ui.addToQueue")}{f.adet > 1 ? ` (${f.adet})` : ""}
          </Button>
        </>
      }
    />
  );
}
