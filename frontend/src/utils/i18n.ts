import i18n from "i18next";
import LanguageDetector from "i18next-browser-languagedetector";
import HttpBackend from "i18next-http-backend";
import { initReactI18next } from "react-i18next";
import turkish from "../../public/locales/tr/common.json";

export const languages = ["en", "tr"] as const;
const version = import.meta.env.VITE_APP_VERSION || Date.now();

function setDocumentLanguage() {
  document.documentElement.lang = i18n.resolvedLanguage ?? "tr";
}

i18n.on("languageChanged", setDocumentLanguage);

void i18n
  .use(HttpBackend)
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    supportedLngs: languages,
    fallbackLng: "tr",
    load: "languageOnly",
    ns: ["common"],
    defaultNS: "common",
    resources: { tr: { common: turkish } },
    partialBundledLanguages: true,
    backend: {
      loadPath: `${import.meta.env.BASE_URL}locales/{{lng}}/{{ns}}.json?v=${version}`,
    },
    detection: {
      order: ["localStorage", "navigator"],
      caches: ["localStorage"],
      lookupLocalStorage: "studio-language",
    },
    interpolation: { escapeValue: false },
    react: { useSuspense: false },
  });

export default i18n;
