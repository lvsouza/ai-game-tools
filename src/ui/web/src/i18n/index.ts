import { PT_BR } from "./pt-BR";

export type Locale = "en" | "pt-BR";

export const DEFAULT_LOCALE: Locale = "en";

export const LOCALE_STORAGE_KEY = "aigametools.locale";

export const LOCALES: { id: Locale; label: string }[] = [
  { id: "en", label: "English" },
  { id: "pt-BR", label: "Português (Brasil)" },
];

export function normalizeLocale(value: unknown): Locale | null {
  if (value === "en" || value === "pt-BR") return value;
  if (typeof value !== "string") return null;
  const raw = value.trim().toLowerCase().replace("_", "-");
  if (!raw) return null;
  if (raw === "pt" || raw.startsWith("pt-")) return "pt-BR";
  if (raw === "en" || raw.startsWith("en-")) return "en";
  return null;
}

export function detectBrowserLocale(): Locale | null {
  if (typeof navigator === "undefined") return null;
  const languages = navigator.languages?.length
    ? navigator.languages
    : navigator.language
      ? [navigator.language]
      : [];
  for (const language of languages) {
    const locale = normalizeLocale(language);
    if (locale) return locale;
  }
  return null;
}

export type LocaleParams = Record<string, string | number>;

export function translate(locale: Locale, key: string, params?: LocaleParams): string {
  const template = locale === "pt-BR" ? PT_BR[key] ?? key : key;
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in params ? String(params[name]) : match
  );
}

export function readStoredLocale(): Locale | null {
  try {
    return normalizeLocale(localStorage.getItem(LOCALE_STORAGE_KEY));
  } catch {
    return null;
  }
}

export function storeLocale(locale: Locale): void {
  try {
    localStorage.setItem(LOCALE_STORAGE_KEY, locale);
  } catch {
    /* ignore */
  }
}
