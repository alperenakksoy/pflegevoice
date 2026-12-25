import type { FieldSpec, FieldValue, Person, RecordFields, SectionSpec, UiLanguage } from "./types";

const LOCALE: Record<UiLanguage, string> = { de: "de-DE", en: "en-GB", tr: "tr-TR", ar: "ar", tl: "fil-PH" };

/** Dates in the reader's language, but always with the digits 0-9 that records use. */
export function formatDate(iso: string, language: UiLanguage, options: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat(LOCALE[language], { numberingSystem: "latn", calendar: "gregory", ...options }).format(new Date(iso));
}

export function formatTime(iso: string, language: UiLanguage): string {
  return formatDate(iso, language, { hour: "2-digit", minute: "2-digit", hour12: false });
}

export function dayOffset(iso: string, now = new Date()): number {
  const start = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  return Math.round((start(now) - start(new Date(iso))) / 86_400_000);
}

export type Shift = "early" | "late" | "night";

/** Early 6-14, late 14-22, night 22-6: the usual three shifts. */
export function shiftOf(iso: string): Shift {
  const hour = new Date(iso).getHours();
  if (hour >= 6 && hour < 14) return "early";
  return hour >= 14 && hour < 22 ? "late" : "night";
}

export function personName(person: Pick<Person, "salutation" | "last_name" | "first_name">): string {
  return `${person.salutation} ${person.last_name}`;
}

/** Decimal comma, as in every German record. */
export function formatNumber(value: number, decimals = 2): string {
  return new Intl.NumberFormat("de-DE", { maximumFractionDigits: decimals }).format(value);
}

/** Accepts "38,2" and "38.2"; returns null for anything that is not a number. */
export function parseNumber(text: string): number | null {
  const normalised = text.trim().replace(",", ".");
  return /^\d+(\.\d+)?$/.test(normalised) ? Number(normalised) : null;
}

export function formatValue(spec: FieldSpec, value: FieldValue): string {
  const text = typeof value === "number" ? formatNumber(value) : value;
  return spec.unit ? `${text} ${spec.unit}` : text;
}

export function findField(catalogue: SectionSpec[], path: string): { section: SectionSpec; field: FieldSpec } | null {
  const [sectionKey, fieldKey] = path.split(".");
  const section = catalogue.find((s) => s.key === sectionKey);
  const field = section?.fields.find((f) => f.key === fieldKey);
  return section && field ? { section, field } : null;
}

/** A copy with one value set, or removed if `value` is null. Empty sections disappear. */
export function withField(fields: RecordFields, path: string, value: FieldValue | null): RecordFields {
  const [section = "", key = ""] = path.split(".");
  const others = Object.entries(fields[section] ?? {}).filter(([k]) => k !== key);
  const values = Object.fromEntries(value === null ? others : [...others, [key, value]]);
  const rest = Object.entries(fields).filter(([k]) => k !== section);
  return Object.fromEntries(Object.keys(values).length ? [...rest, [section, values]] : rest);
}

/** For <input type="datetime-local">, in the device's time zone. */
export function toLocalInput(date: Date): string {
  const shifted = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return shifted.toISOString().slice(0, 16);
}
