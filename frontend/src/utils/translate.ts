import i18n from "./i18n";

export const translateUi = (key: string, options?: Record<string, unknown>) =>
  i18n.t(key, options);

export const getLocale = () => i18n.resolvedLanguage === "en" ? "en-US" : "tr-TR";

export function translateServerMessage(message: string): string {
  const original = i18n.getResource("tr", "common", "serverErrors") as Record<string, string> | undefined;
  if (!original || !Object.hasOwn(original, message)) return message;
  const language = i18n.resolvedLanguage ?? "tr";
  const messages = i18n.getResource(language, "common", "serverErrors") as Record<string, string> | undefined;
  return messages?.[message] ?? original[message] ?? message;
}

export function localizedRecord<K extends string>(keys: Record<K, string>): Record<K, string> {
  return Object.defineProperties({}, Object.fromEntries(
    Object.entries(keys).map(([name, key]) => [name, {
      enumerable: true,
      get: () => translateUi(key as string),
    }]),
  )) as Record<K, string>;
}

export function localizedRows<T extends string[]>(rows: T[]): T[] {
  return rows.map((row) => {
    const result = [...row] as T;
    for (let index = 1; index < row.length; index++) {
      const key = row[index];
      if (key.startsWith("additional.")) {
        Object.defineProperty(result, index, { enumerable: true, get: () => translateUi(key) });
      }
    }
    return result;
  });
}
