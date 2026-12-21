import { translateUi } from "../utils/translate";
import { MenuItem, Select, Typography } from "@mui/material";
import { useTranslation } from "react-i18next";
import { languages } from "../utils/i18n";

export function LanguageSelect() {
  const { t, i18n } = useTranslation();

  return (
    <Select
      size="small"
      variant="outlined"
      value={i18n.resolvedLanguage ?? "tr"}
      onChange={(event) => { void i18n.changeLanguage(event.target.value); }}
      inputProps={{ "aria-label": t("language") }}
      sx={{ minWidth: 100 }}
    >
      {languages.map((language) => (
        <MenuItem key={language} value={language}>
          <Typography lang={language} color="text.secondary">
            {language === "en" ? "English" : translateUi("ui.turkish")}
          </Typography>
        </MenuItem>
      ))}
    </Select>
  );
}
