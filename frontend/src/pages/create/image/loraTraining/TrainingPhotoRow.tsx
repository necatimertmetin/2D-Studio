import { translateUi as catalogText } from "../../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, TextField, Typography } from "@mui/material";
import { Stack } from "../../../../components/Stack";
import { getGroupColor, type Photo, type PhotoReview, type PhotoIssues } from "./model";

// Listede tek foto: kucuk resim, kontrol/Qwen bulgulari, benzer grubu ve aciklama
export function TrainingPhotoRow({
  f,
  k,
  q,
  ele,
  parla,
  acik: open,
  tetik: trigger,
  aciklama,
  kucuk,
  onAciklama,
  onCikar,
  onGit,
}: {
  f: Photo;
  k?: PhotoReview;
  q?: PhotoIssues;
  ele: boolean;
  parla: boolean;
  acik: boolean;
  tetik: string;
  aciklama: string;
  kucuk: (dosya: string) => string;
  onAciklama: (v: string) => void;
  onCikar: () => void;
  onGit: (dosya: string) => void;
}) {
  const { t: translateUi } = useTranslation();
  const mini = (d: string) => (
    <Box
      key={d}
      component="button"
      type="button"
      title={catalogText("additional.t01bcc0b411e4", { v0: (d) })}
      onClick={() => onGit(d)}
      sx={{
        p: 0,
        border: 0,
        bgcolor: "transparent",
        cursor: "pointer",
        verticalAlign: "middle",
        mx: 0.25,
      }}
    >
      <Box
        component="img"
        src={kucuk(d)}
        alt=""
        sx={{
          width: 28,
          height: 28,
          objectFit: "cover",
          borderRadius: 0.5,
          filter: open ? "none" : "blur(4px)",
        }}
      />
    </Box>
  );

  return (
    <Stack
      id={`le-${f.dosya}`}
      direction="row"
      gap={1.5}
      sx={{
        p: 1,
        borderRadius: 1,
        border: 2,
        transition: "background .3s",
        borderColor: ele
          ? "warning.main"
          : k?.grup
            ? getGroupColor(k.grup)
            : "transparent",
        bgcolor: parla ? "action.selected" : "transparent",
      }}
    >
      <Box
        component="img"
        loading="lazy"
        src={kucuk(f.dosya)}
        alt=""
        sx={{
          width: 96,
          height: 96,
          objectFit: "cover",
          borderRadius: 1,
          flexShrink: 0,
          filter: open ? "none" : "blur(10px)",
        }}
      />
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Stack direction="row" alignItems="center">
          <Typography
            variant="mono"
            color="text.secondary"
            noWrap
            sx={{ flex: 1 }}
          >
            {f.dosya}
          </Typography>
          <Button
            size="small"
            color="error"
            variant="ghost"
            title={translateUi("ui.excludeThisPhotoFromTraining")}
            onClick={onCikar}
          >
            {translateUi("ui.remove2")}
          </Button>
        </Stack>
        <Stack
          direction="row"
          gap={1}
          flexWrap="wrap"
          sx={{ my: 0.5, "& > span": { fontSize: 12 } }}
        >
          {q?.sorunlar.map((s) => (
            <Typography key={s} component="span" color="warning.main">
              Qwen: {s}
            </Typography>
          ))}
          {q?.not && (
            <Typography
              component="span"
              color="text.secondary"
              title={translateUi("ui.qwensNoteItDoesNotAffectSelection")}
            >
              Qwen notu: {q.not}
            </Typography>
          )}
          {q && !q.sorunlar.length && !q.not && (
            <Typography component="span" color="text.secondary">
              Qwen: sorun yok
            </Typography>
          )}
          {k?.etiketler.map((e) => (
            <Typography key={e} component="span" color="warning.main">
              {e}
            </Typography>
          ))}
          {k?.grup && (
            <Typography component="span" color="text.secondary">
              <b style={{ color: getGroupColor(k.grup) }}>Grup {k.grup}</b>
              {" · "}
              {f.dosya === k.tut ? (
                <>
                  grubun en iyisi, bunu tut. Benzerleri: {k.benzerler.map(mini)}
                </>
              ) : (
                <>
                  elenebilir. Tutulacak: {k.tut && mini(k.tut)}
                  {k.benzerler.length > 1 && (
                    <>
                      {" "}
                      {translateUi("ui.otherSimilarImages")}{" "}
                      {k.benzerler.filter((d) => d !== k.tut).map(mini)}
                    </>
                  )}
                </>
              )}
            </Typography>
          )}
        </Stack>
        <TextField
          multiline
          minRows={2}
          fullWidth
          size="small"
          placeholder={trigger}
          value={aciklama}
          onChange={(e) => onAciklama(e.target.value)}
        />
      </Box>
    </Stack>
  );
}
