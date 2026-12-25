import type { Alert, CareRecord, Dictation, Draft, Hint, Person, PilotReport, RecordFields, Resident, SectionSpec, TrendPoint, User } from "./types";

/** `code` is the server's machine-readable reason, or "offline". */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
  ) {
    super(code);
  }
}

let onSignedOut: () => void = () => undefined;
export function setSignedOutHandler(handler: () => void) {
  onSignedOut = handler;
}

async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const isForm = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      signal,
      headers: body === undefined || isForm ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "offline");
  }
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data && typeof data === "object" && "detail" in data ? String(data.detail) : "unknown";
    if (response.status === 401 && detail === "not_signed_in" && path !== "/auth/me") onSignedOut();
    throw new ApiError(response.status, detail);
  }
  return data as T;
}

const get = <T>(path: string) => call<T>("GET", path);
const post = <T>(path: string, body?: unknown, signal?: AbortSignal) => call<T>("POST", path, body, signal);

export const api = {
  me: () => get<User>("/auth/me"),
  login: (username: string, password: string) => post<User>("/auth/login", { username, password }),
  logout: () => post<undefined>("/auth/logout"),
  setLanguage: (language: string) => call<User>("PATCH", "/auth/me", { language }),

  catalogue: () => get<SectionSpec[]>("/catalogue"),
  residents: () => get<Resident[]>("/residents"),
  records: (residentId: string, before?: string) =>
    get<CareRecord[]>(`/residents/${residentId}/records${before ? `?before=${encodeURIComponent(before)}` : ""}`),
  trends: (residentId: string) => get<Record<string, TrendPoint[]>>(`/residents/${residentId}/trends`),

  transcribe: (audio: Blob, language: string, signal: AbortSignal) => {
    const form = new FormData();
    form.append("audio", audio, "dictation");
    form.append("language", language);
    return post<Dictation>("/dictations", form, signal);
  },
  draft: (body: { resident_id: string; note: string; language: string; spoken: boolean }, signal: AbortSignal) =>
    post<Draft>("/drafts", body, signal),
  backTranslate: (narrative: string, language: string, signal: AbortSignal) =>
    post<{ text: string }>("/back-translations", { narrative, language }, signal),
  reviseReport: (body: { narrative: string; before: RecordFields; after: RecordFields; changed: string[] }) =>
    post<{ narrative: string }>("/report-revisions", body),
  check: (fields: RecordFields) => post<Hint[]>("/checks", fields),
  confirm: (body: {
    token: string;
    narrative: string;
    fields: RecordFields;
    occurred_at: string;
    dictation_seconds: number;
    waiting_seconds: number;
    review_seconds: number;
  }) => post<CareRecord>("/records", body),
  amend: (id: string, body: { narrative: string; fields: RecordFields; occurred_at: string; reason: string }) =>
    post<CareRecord>(`/records/${id}/amendments`, body),
  versions: (id: string) => get<CareRecord[]>(`/records/${id}/versions`),
  search: (query: string) => post<(CareRecord & { similarity: number; resident: Person })[]>("/search", { query }),

  alerts: (handled: boolean) => get<Alert[]>(`/alerts?handled=${handled}`),
  alertRecords: (id: string) => get<CareRecord[]>(`/alerts/${id}/records`),
  respond: (id: string, response: string) => post<unknown>(`/alerts/${id}/response`, { response }),
  pilot: (days: number) => get<PilotReport>(`/reports/pilot?days=${days}`),
  addBaseline: (body: { observed_on: string; entries: number; minutes: number }) => post<unknown>("/baselines", body),
  standards: () => get<{ title: string; text: string }[]>("/standards"),
  saveStandard: (title: string, text: string) => call<unknown>("PUT", "/standards", { title, text }),
  deleteStandard: (title: string) => call<undefined>("DELETE", `/standards?title=${encodeURIComponent(title)}`),
};
