import { useState } from "react";
import { ErrorNote } from "../components/common";
import { api } from "../lib/api";
import { type StringKey, UI_LANGUAGES, useText } from "../lib/i18n";
import { errorKey } from "../lib/load";
import type { UiLanguage, User } from "../lib/types";

export function Wordmark() {
  return (
    <span className="wordmark" dir="ltr">
      <svg width="30" height="22" viewBox="0 0 30 22" aria-hidden="true">
        <g fill="none" strokeWidth="3" strokeLinecap="round">
          <path className="mark-voice" d="M2 8v6M8 3v16" />
          <path className="mark-record" d="M15 4h13M15 11h13M15 18h8" />
        </g>
      </svg>
      PflegeVoice
    </span>
  );
}

export function LanguagePicker({ value, onChange }: { value: UiLanguage; onChange: (language: UiLanguage) => void }) {
  const { t } = useText();
  return (
    <select className="language-picker" aria-label={t("language")} value={value} onChange={(e) => onChange(e.target.value as UiLanguage)}>
      {UI_LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
    </select>
  );
}

export function Login({ onSignedIn, onLanguage }: { onSignedIn: (user: User) => void; onLanguage: (language: UiLanguage) => void }) {
  const { t, language } = useText();
  const [error, setError] = useState<StringKey | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <main className="login">
      <div className="login-head">
        <Wordmark />
        <LanguagePicker value={language} onChange={onLanguage} />
      </div>
      <h1>{t("tagline")}</h1>
      <form onSubmit={(e) => {
        e.preventDefault();
        const values = new FormData(e.currentTarget);
        setBusy(true);
        api.login(String(values.get("username")), String(values.get("password"))).then(onSignedIn, (reason: unknown) => {
          setError(errorKey(reason));
          setBusy(false);
        });
      }}>
        <label className="stacked">{t("username")}<input name="username" autoComplete="username" autoCapitalize="none" required /></label>
        <label className="stacked">{t("password")}<input name="password" type="password" autoComplete="current-password" required /></label>
        {error && <ErrorNote error={error} />}
        <button type="submit" className="button primary big" disabled={busy}>{t("signIn")}</button>
      </form>
    </main>
  );
}
