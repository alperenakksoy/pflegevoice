export type UiLanguage = "de" | "en" | "tr" | "ar" | "tl";
export type Labels = Record<UiLanguage, string>;
export type FieldValue = string | number;
/** {"wunde": {"seite": "links"}}: only documented fields appear. */
export type RecordFields = Record<string, Record<string, FieldValue>>;

export interface User {
  id: string;
  name: string;
  role: "nurse" | "manager";
  language: UiLanguage;
  ward: string;
  facility: string;
  is_demo: boolean;
  risk_module_enabled: boolean;
}

export interface FieldSpec {
  key: string;
  kind: "number" | "text" | "choice";
  labels: Labels;
  unit: string | null;
  decimals: number;
  choices: { value: string; labels: Labels }[];
}

export interface SectionSpec {
  key: string;
  labels: Labels;
  fields: FieldSpec[];
}

export interface Person {
  id: string;
  room: string;
  salutation: string;
  first_name: string;
  last_name: string;
  birth_date: string;
}

export interface Resident extends Person {
  last_entry_at: string | null;
  alert_severity: number;
}

export interface CareRecord {
  id: string;
  resident_id: string;
  root_id: string;
  version: number;
  is_current: boolean;
  occurred_at: string;
  confirmed_at: string;
  author: string;
  language: string;
  note: string;
  narrative: string;
  fields: RecordFields;
  amendment_reason: string | null;
}

export interface Hint {
  code: "number_not_dictated" | "number_missing" | "side_mismatch" | "site_mismatch" | "title_mismatch" | "implausible" | "not_mentioned";
  field: string | null;
  value: string | null;
}

export interface Draft {
  token: string;
  narrative: string;
  fields: RecordFields;
  hints: Hint[];
  other_resident: string | null;
  standards: string[];
}

export interface Dictation {
  note: string;
  language: string;
  mentioned: string[];
}

export interface Alert {
  id: string;
  resident: Person;
  kind: "fall" | "wound" | "vital" | "nutrition";
  severity: 1 | 2 | 3;
  title: string;
  reasons: string[];
  still_present: boolean;
  created_at: string;
  updated_at: string;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  response: string | null;
}

export interface TrendPoint {
  at: string;
  value: number;
  record_id: string;
}

export interface PilotReport {
  days: number;
  entries: number;
  nurses: number;
  shifts: number;
  median_seconds: number | null;
  median_waiting_seconds: number | null;
  baseline_seconds: number | null;
  baseline_entries: number;
  saved_minutes_per_shift: number | null;
  audio_minutes: number;
  tokens: number;
  cost_per_nurse_month: number | null;
  languages: { language: string; entries: number }[];
  corrections: { field: string; total: number; changed: number; removed: number; added: number; rate: number }[];
}
